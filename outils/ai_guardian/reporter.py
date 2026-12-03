
"""Generation des rapports Markdown et JSON d'AI Code Guardian."""

import json
import unicodedata
from dataclasses import asdict
from pathlib import Path

from .analyzer import AnalysisResult
from .config import GUARDIAN_NAME, GUARDIAN_VERSION, SEVERITIES
from .github_client import PullRequest
from .security import ValidatedReview

SEVERITY_LABELS = {
    "critical": "Critique",
    "high": "Elevee",
    "medium": "Moyenne",
    "low": "Faible",
    "info": "Information",
}

RISK_LABELS = {
    "critical": "CRITIQUE",
    "high": "ELEVE",
    "medium": "MODERE",
    "low": "FAIBLE",
}


def literal_block(value: str) -> str:
    """Affiche un texte non fiable dans un bloc de code Markdown."""

    value = value.replace("\r\n", "\n").replace("\r", "\n")

    cleaned = []

    for char in value:
        if char == "\n":
            cleaned.append(char)

        elif char == "\t":
            cleaned.append("    ")

        elif unicodedata.category(char) in {"Cc", "Cf", "Cs"}:
            cleaned.append("\uFFFD")

        else:
            cleaned.append(char)

    return "\n".join(
        "    " + line
        for line in "".join(cleaned).split("\n")
    )


def build_report(
    pr: PullRequest,
    result: AnalysisResult,
    review: ValidatedReview,
) -> dict:
    """Construit un rapport structure exploitable."""

    total_files = len(pr.files)
    analyzed_files = len(result.context.analyzed_files)

    counts = {
        severity: sum(
            finding.severity == severity
            for finding in review.findings
        )
        for severity in SEVERITIES
    }

    return {
        "guardian": {
            "name": GUARDIAN_NAME,
            "version": GUARDIAN_VERSION,
        },
        "pull_request": {
            "number": pr.number,
            "title": pr.title,
            "base": pr.base,
            "head": pr.head,
            "base_sha": pr.base_sha,
            "head_sha": pr.head_sha,
            "additions": pr.additions,
            "deletions": pr.deletions,
        },
        "coverage": {
            "total_files": total_files,
            "analyzed_files": analyzed_files,
            "percentage": round(
                analyzed_files / total_files * 100, 2
            ) if total_files else 0.0,
            "analyzed_filenames": list(
                result.context.analyzed_files
            ),
            "skipped_files": [
                asdict(file)
                for file in result.context.skipped_files
            ],
        },
        "statistics": {
            "accepted": len(review.findings),
            "rejected": len(review.rejected_findings),
            "by_severity": counts,
        },
        "inference": {
            "model": result.response.model,
            "duration_seconds": round(
                result.response.duration, 2
            ),
            "tokens": result.response.tokens,
            "tokens_per_second": round(
                result.response.tokens_per_second, 2
            ),
        },
        "review": asdict(review),
        "human_review_required": True,
    }


def render_markdown(report: dict) -> str:
    """Genere un commentaire GitHub sans Markdown non fiable actif."""

    pr = report["pull_request"]
    review = report["review"]
    coverage = report["coverage"]
    stats = report["statistics"]
    metrics = report["inference"]

    risk = RISK_LABELS[review["risk_level"]]

    if not review["complete"] and not review["findings"]:
        risk = "INDETERMINE"

    status = (
        "Complete selon les controles disponibles"
        if review["complete"]
        else "Partielle - verifier les exclusions"
    )

    lines = [
        "<!-- ai-code-guardian -->",
        "# AI Code Guardian - Review Report",
        "",
        "> Avis indicatif produit par une intelligence artificielle.",
        "> Une revue humaine reste obligatoire.",
        "",
        f"**Pull Request :** #{pr['number']}",
        "",
        f"**Risque estime :** {risk}",
        "",
        f"**Statut de l'analyse :** {status}",
        "",
        "## Identification",
        "",
        literal_block(
            f"Titre : {pr['title']}\n"
            f"Branche source : {pr['head']}\n"
            f"Branche cible : {pr['base']}\n"
            f"Commit analyse : {pr['head_sha']}"
        ),
        "",
        "## Resume des modifications",
        "",
        literal_block(review["summary"]),
        "",
        "## Statistiques",
        "",
        "| Gravite | Nombre |",
        "|---|---:|",
    ]

    for severity in SEVERITIES:
        label = SEVERITY_LABELS[severity]
        count = stats["by_severity"][severity]
        lines.append(f"| {label} | {count} |")

    lines.extend([
        "",
        f"**Observations retenues :** {stats['accepted']}",
        "",
        f"**Observations rejetees :** {stats['rejected']}",
        "",
        "## Couverture de l'analyse",
        "",
        f"- Fichiers modifies : {coverage['total_files']}",
        f"- Fichiers analyses : {coverage['analyzed_files']}",
        f"- Couverture : {coverage['percentage']:.2f} %",
        f"- Lignes ajoutees : {pr['additions']}",
        f"- Lignes supprimees : {pr['deletions']}",
        "",
        "## Observations retenues",
        "",
    ])

    if not review["findings"]:
        lines.extend([
            "Aucune observation valide retenue.",
            "",
            "Cela ne garantit pas l'absence de bugs.",
            "",
        ])

    for index, finding in enumerate(
        review["findings"], start=1
    ):
        severity = SEVERITY_LABELS[finding["severity"]]

        lines.extend([
            f"### Observation {index} - {severity}",
            "",
            literal_block(
                f"Titre : {finding['title']}\n"
                f"Categorie : {finding['category']}\n"
                f"Fichier : {finding['file']}"
            ),
            "",
            "**Preuve presente dans le diff :**",
            "",
            literal_block(finding["evidence"]),
            "",
            "**Explication :**",
            "",
            literal_block(finding["description"]),
            "",
            "**Recommandation :**",
            "",
            literal_block(finding["recommendation"]),
            "",
        ])

    lines.extend([
        "## Tests recommandes",
        "",
    ])

    if review["missing_tests"]:
        for index, test in enumerate(
            review["missing_tests"], start=1
        ):
            lines.extend([
                literal_block(f"{index}. {test}"),
                "",
            ])
    else:
        lines.extend([
            "Aucun test supplementaire propose.",
            "",
        ])

    lines.extend([
        "## Observations rejetees",
        "",
    ])

    if review["rejected_findings"]:
        for rejected in review["rejected_findings"]:
            lines.extend([
                literal_block(
                    f"Observation {rejected['index']} : "
                    f"{rejected['reason']}"
                ),
                "",
            ])
    else:
        lines.extend([
            "Aucune observation rejetee.",
            "",
        ])

    lines.extend([
        "## Fichiers exclus",
        "",
    ])

    if coverage["skipped_files"]:
        for file in coverage["skipped_files"]:
            lines.extend([
                literal_block(
                    f"{file['filename']} : {file['reason']}"
                ),
                "",
            ])
    else:
        lines.extend([
            "Aucun fichier exclu.",
            "",
        ])

    lines.extend([
        "## Performances du moteur IA",
        "",
        literal_block(
            f"Modele : {metrics['model']}"
        ),
        "",
        "| Indicateur | Valeur |",
        "|---|---:|",
        f"| Duree totale | {metrics['duration_seconds']:.2f} s |",
        f"| Tokens generes | {metrics['tokens']} |",
        (
    f"| Vitesse | {metrics['tokens_per_second']:.2f} tokens/s |"
    if metrics["tokens_per_second"] > 0
    else "| Vitesse | Non mesuree |"
),
        "",
        "---",
        "",
        "La presence d'une preuve textuelle ne garantit pas "
        "la justesse de son interpretation.",
        "",
        "L'IA ne remplace ni Pytest, ni Ruff, ni la revue humaine.",
        "",
        f"AI Code Guardian v{GUARDIAN_VERSION}",
    ])

    return "\n".join(lines) + "\n"


def write_reports(report: dict, directory: Path) -> tuple[Path, Path]:
    """Enregistre les deux formats du rapport."""

    directory.mkdir(parents=True, exist_ok=True)

    markdown_path = directory / "review.md"
    json_path = directory / "review.json"

    markdown_path.write_text(
        render_markdown(report),
        encoding="utf-8",
    )

    json_path.write_text(
        json.dumps(
            report,
            ensure_ascii=False,
            indent=2,
            allow_nan=False,
        ) + "\n",
        encoding="utf-8",
    )

    return markdown_path, json_path
