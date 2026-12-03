
"""Point d'entree principal d'AI Code Guardian."""

import argparse
import os
import sys
from pathlib import Path

from .analyzer import AnalysisError
from .batch_review import run_batched_review
from .config import DEFAULT_MODEL, GUARDIAN_NAME, GUARDIAN_VERSION
from .gemini_client import (
    DEFAULT_GEMINI_MODEL,
    GeminiClient,
    GeminiError,
)
from .github_client import GitHubClient, GitHubError
from .ollama_client import OllamaClient, OllamaError
from .reporter import build_report, write_reports
from .security import ValidationError


class ConfigurationError(RuntimeError):
    """Configuration d'execution invalide."""


def required_env(name: str) -> str:
    """Recupere une variable d'environnement obligatoire."""

    value = os.environ.get(name, "").strip()

    if not value:
        raise ConfigurationError(
            f"Variable d'environnement manquante : {name}"
        )

    return value


def run_review(
    repository: str,
    token: str,
    number: int,
    expected_head_sha: str,
    expected_base_sha: str,
    output_dir: Path,
    provider: str = "ollama",
    model: str | None = None,
) -> tuple[Path, Path]:
    """Execute une revue complete et genere les rapports."""

    print(f"{GUARDIAN_NAME} v{GUARDIAN_VERSION}")
    print("=" * 60)

    # Etape 1 : recuperation de la pull request.
    print("[1/5] Recuperation des donnees GitHub...")

    github = GitHubClient(repository, token)
    pr = github.get_pull_request(number)

    if (
        pr.head_sha != expected_head_sha
        or pr.base_sha != expected_base_sha
    ):
        raise AnalysisError(
            "La pull request ne correspond plus aux commits attendus."
        )

    print(f"PR : #{pr.number}")
    print(f"Fichiers modifies : {len(pr.files)}")
    print(f"Lignes ajoutees : {pr.additions}")
    print(f"Lignes supprimees : {pr.deletions}")


    # Etape 2 : analyse intelligente et validation par lots.
    print("[2/5] Analyse intelligente du code par lots...")

    if provider == "gemini":
        client = GeminiClient(
            model=model or DEFAULT_GEMINI_MODEL,
            timeout=60,
        )

        max_batches = 40
        max_seconds = 300

    elif provider == "ollama":
        client = OllamaClient(
            model=model or DEFAULT_MODEL,
            timeout=240,
        )

        max_batches = 6
        max_seconds = 900

    else:
        raise ConfigurationError(
            "Fournisseur IA inconnu."
        )

    print(f"Fournisseur : {provider}")
    print(f"Modele demande : {client.model}")
    print(f"Budget maximal : {max_batches} lots")
    print(f"Budget temporel : {max_seconds} secondes")


    result, review = run_batched_review(
        pr,
        client,
        max_batches=max_batches,
        max_seconds=max_seconds,
    )

    print(f"Modele : {result.response.model}")
    print(
        f"Duree cumulee : "
        f"{result.response.duration:.2f} secondes"
    )
    print(f"Tokens generes : {result.response.tokens}")

    if result.response.tokens_per_second > 0:
        print(
            f"Vitesse moyenne de generation : "
            f"{result.response.tokens_per_second:.2f} tokens/s"
        )
    else:
        print("Vitesse moyenne de generation : non mesuree")

    # Etape 3 : presentation des resultats valides.
    print("[3/5] Consolidation des observations...")


    print(f"Observations retenues : {len(review.findings)}")
    print(f"Observations rejetees : {len(review.rejected_findings)}")
    print(f"Analyse complete : {review.complete}")

    print(
        f"Fichiers entierement analyses : "
        f"{len(result.context.analyzed_files)}/{len(pr.files)}"
    )

    print(
        f"Fichiers exclus ou partiels : "
        f"{len(result.context.skipped_files)}"
    )


    # Etape 4 : construction du rapport.
    print("[4/5] Construction du rapport structure...")

    report = build_report(pr, result, review)

    # Etape 5 : export des fichiers.
    print("[5/5] Generation des rapports...")

    markdown_path, json_path = write_reports(
        report,
        output_dir,
    )

    print("=" * 60)
    print("ANALYSE TERMINEE")
    print(f"Rapport Markdown : {markdown_path}")
    print(f"Rapport JSON : {json_path}")
    print("Une revue humaine reste obligatoire.")
    print("=" * 60)

    return markdown_path, json_path


def main(argv=None) -> int:
    """Interface de lancement en ligne de commande."""

    parser = argparse.ArgumentParser(
        description="AI Code Guardian - Revue intelligente de code"
    )

    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("ai-guardian-reports"),
        help="Repertoire de destination des rapports",
    )

    parser.add_argument(
        "--provider",
        choices=("ollama", "gemini"),
        default="ollama",
        help="Fournisseur du moteur IA",
    )

    parser.add_argument(
        "--model",
        default=None,
        help="Modele IA a utiliser",
    )
    args = parser.parse_args(argv)

    try:
        repository = required_env("GITHUB_REPOSITORY")
        token = required_env("GH_TOKEN")

        try:
            number = int(required_env("PR_NUMBER"))
        except ValueError as error:
            raise ConfigurationError(
                "Numero de pull request invalide."
            ) from error

        if number <= 0:
            raise ConfigurationError(
                "Numero de pull request invalide."
            )

        expected_head_sha = required_env("EXPECTED_HEAD_SHA")
        expected_base_sha = required_env("EXPECTED_BASE_SHA")

        run_review(
            repository=repository,
            token=token,
            number=number,
            expected_head_sha=expected_head_sha,
            expected_base_sha=expected_base_sha,
            output_dir=args.output_dir,
            provider=args.provider,
            model=args.model,
        )

    except (
        ConfigurationError,
        GitHubError,
        OllamaError,
        GeminiError,
        AnalysisError,
        ValidationError,
    ) as error:
        print(
            f"AI Code Guardian - Echec : {error}",
            file=sys.stderr,
        )
        return 1

    except (OSError, ValueError):
        print(
            "AI Code Guardian - Echec de generation des rapports.",
            file=sys.stderr,
        )
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
