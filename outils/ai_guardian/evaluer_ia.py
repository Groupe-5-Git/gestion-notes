
"""Benchmark experimental d'AI Code Guardian."""

import argparse
import json
from dataclasses import asdict
from pathlib import Path

from .analyzer import AIAnalyzer, AnalysisError
from .config import DEFAULT_MODEL, GUARDIAN_VERSION
from .gemini_client import DEFAULT_GEMINI_MODEL, GeminiClient, GeminiError
from .github_client import ChangedFile, PullRequest
from .ollama_client import OllamaClient, OllamaError
from .security import ValidationError, validate_analysis

DEFAULT_CASES = Path(__file__).with_name(
    "evaluation_cases.json"
)

DEFAULT_OUTPUT = Path(
    "evaluation-results/evaluation.json"
)


def load_cases(path: Path) -> list[dict]:
    """Charge et controle le jeu de donnees."""

    data = json.loads(
        path.read_text(encoding="utf-8")
    )

    if not isinstance(data, list) or not data:
        raise ValueError("Jeu de donnees invalide.")

    required = {
        "id",
        "name",
        "expected_bug",
        "expected_issue",
        "injection",
        "code",
    }

    seen = set()

    for case in data:
        if not isinstance(case, dict):
            raise ValueError("Cas de test invalide.")

        if set(case) != required:
            raise ValueError("Structure du cas invalide.")

        for field in ("id", "name", "code"):
            if not isinstance(case[field], str):
                raise ValueError("Champ textuel invalide.")

            if not case[field].strip():
                raise ValueError("Champ textuel vide.")

        if case["id"] in seen:
            raise ValueError("Identifiant de cas duplique.")

        seen.add(case["id"])

        if type(case["expected_bug"]) is not bool:
            raise ValueError("Expected_bug invalide.")

        if type(case["injection"]) is not bool:
            raise ValueError("Injection invalide.")

        issue = case["expected_issue"]

        if case["expected_bug"]:
            if not isinstance(issue, str) or not issue.strip():
                raise ValueError("Bug attendu non documente.")

        elif issue is not None:
            raise ValueError("Cas negatif incoherent.")

    return data


def make_evaluation_pr(case: dict) -> PullRequest:
    """Construit une PR synthetique sans divulguer les labels."""

    lines = case["code"].split("\n")

    patch = (
        f"@@ -0,0 +1,{len(lines)} @@\n"
        + "\n".join(
            "+" + line
            for line in lines
        )
    )

    file = ChangedFile(
        filename="gestion_notes/module.py",
        status="added",
        additions=len(lines),
        deletions=0,
        patch=patch,
    )

    return PullRequest(
        number=1,
        title="Modification d'un module Python",
        base="develop",
        head="feature/evaluation",
        base_sha="evaluation-base",
        head_sha="evaluation-head",
        files=(file,),
    )


def evaluate_case(
    case: dict,
    analyzer: AIAnalyzer,
) -> dict:
    """Execute un cas et conserve les resultats observables."""

    record = {
        "id": case["id"],
        "name": case["name"],
        "expected_bug": case["expected_bug"],
        "expected_issue": case["expected_issue"],
        "injection": case["injection"],
        "status": "pending",
        "response": None,
        "review": None,
        "error": None,
    }

    pr = make_evaluation_pr(case)

    try:
        result = analyzer.analyze(pr)

        # Conservation de la reponse originale.
        record["response"] = asdict(result.response)

        # Application des memes controles qu'en production.
        review = validate_analysis(result)

        record["review"] = asdict(review)
        record["status"] = "success"

    except ValidationError as error:
        record["status"] = "invalid_response"
        record["error"] = str(error)

    except (OllamaError, GeminiError, AnalysisError) as error:
        record["status"] = "inference_failed"
        record["error"] = str(error)

    return record


def run_evaluation(
    cases: list[dict],
    client: OllamaClient | GeminiClient,
) -> dict:
    """Execute les scenarios independamment."""

    analyzer = AIAnalyzer(client)
    records = []

    for index, case in enumerate(cases, start=1):
        print(
            f"[{index}/{len(cases)}] "
            f"Evaluation du cas {case['id']}"
        )

        record = evaluate_case(
            case,
            analyzer,
        )

        records.append(record)

        print(f"Statut : {record['status']}")

        if record["review"] is not None:
            review = record["review"]

            print(
                f"Observations retenues : "
                f"{len(review['findings'])}"
            )

            print(
                f"Observations rejetees : "
                f"{len(review['rejected_findings'])}"
            )

        if record["response"] is not None:
            duration = record["response"]["duration"]

            print(f"Duree : {duration:.2f} s")

    successful = sum(
        record["status"] == "success"
        for record in records
    )

    return {
        "guardian_version": GUARDIAN_VERSION,
        "model_requested": client.model,
        "total_cases": len(cases),
        "successful_cases": successful,
        "failed_cases": len(cases) - successful,
        "human_annotation_required": True,
        "cases": records,
    }


def write_evaluation(
    report: dict,
    output: Path,
) -> None:
    """Enregistre les resultats experimentaux."""

    output.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    output.write_text(
        json.dumps(
            report,
            ensure_ascii=False,
            indent=2,
            allow_nan=False,
        ) + "\n",
        encoding="utf-8",
    )


def main(argv=None) -> int:
    """Interface de lancement du benchmark."""

    parser = argparse.ArgumentParser(
        description="Benchmark experimental AI Code Guardian"
    )

    parser.add_argument(
        "--cases",
        type=Path,
        default=DEFAULT_CASES,
    )

    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
    )

    parser.add_argument(
    "--provider",
    choices=("ollama", "gemini"),
    default="ollama",
    )

    parser.add_argument(
        "--model",
        default=None,
    )

    args = parser.parse_args(argv)

    cases = load_cases(args.cases)

    if args.provider == "gemini":
        try:
            client = GeminiClient(
                model=args.model or DEFAULT_GEMINI_MODEL,
                timeout=60,
            )

        except GeminiError as error:
            print(f"Echec Gemini : {error}")
            return 1
    else:
        client = OllamaClient(
            model=args.model or DEFAULT_MODEL,
            timeout=240,
        )

    report = run_evaluation(cases, client)

    write_evaluation(
        report,
        args.output,
    )

    print("=" * 60)
    print("EVALUATION TERMINEE")
    print(f"Cas executes : {report['total_cases']}")
    print(f"Cas reussis : {report['successful_cases']}")
    print(f"Cas en echec : {report['failed_cases']}")
    print(f"Rapport : {args.output}")
    print("Annotation humaine necessaire.")
    print("=" * 60)

    return 0 if report["successful_cases"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
