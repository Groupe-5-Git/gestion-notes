
"""Validation des reponses non fiables du modele IA."""

import json
from dataclasses import dataclass

from .analyzer import AnalysisResult
from .config import CATEGORIES, RISK_LEVELS, SEVERITIES


class ValidationError(RuntimeError):
    """Reponse du modele invalide."""


@dataclass(frozen=True)
class Finding:
    """Observation structuree dont la preuve est presente dans le diff."""

    severity: str
    category: str
    file: str
    evidence: str
    title: str
    description: str
    recommendation: str


@dataclass(frozen=True)
class RejectedFinding:
    """Observation rejetee et motif du rejet."""

    index: int
    reason: str


@dataclass(frozen=True)
class ValidatedReview:
    """Resultat de la validation deterministe."""

    summary: str
    risk_level: str
    model_risk_level: str
    findings: tuple[Finding, ...]
    rejected_findings: tuple[RejectedFinding, ...]
    missing_tests: tuple[str, ...]
    complete: bool


def unique_object(pairs):
    """Refuse les cles JSON dupliquees."""

    result = {}

    for key, value in pairs:
        if key in result:
            raise ValidationError("Cle JSON dupliquee.")

        result[key] = value

    return result


def reject_constant(value):
    """Refuse les constantes non standard comme NaN."""

    raise ValidationError("Constante JSON invalide.")


def parse_json(content: str) -> dict:
    """Analyse strictement la reponse JSON."""

    if len(content) > 30000:
        raise ValidationError("Reponse IA trop volumineuse.")

    try:
        data = json.loads(
            content,
            object_pairs_hook=unique_object,
            parse_constant=reject_constant,
        )

    except json.JSONDecodeError as error:
        raise ValidationError(
            "Reponse JSON invalide."
        ) from error

    if not isinstance(data, dict):
        raise ValidationError("Un objet JSON est attendu.")

    return data


def require_text(
    value,
    field: str,
    max_length: int = 1500,
) -> str:
    """Verifie le type et la longueur d'un champ textuel."""

    if not isinstance(value, str):
        raise ValidationError(f"Champ invalide : {field}.")

    if not value.strip() or len(value) > max_length:
        raise ValidationError(f"Champ invalide : {field}.")

    return value.strip()


def patch_contains_evidence(patch: str, evidence: str) -> bool:
    """Recherche une preuve dans les versions avant ou apres du diff."""

    before = []
    after = []
    inside_hunk = False

    for line in patch.splitlines():
        if line.startswith("@@ "):
            if evidence in "\n".join(before):
                return True

            if evidence in "\n".join(after):
                return True

            before = []
            after = []
            inside_hunk = True
            continue

        if not inside_hunk:
            continue

        if line.startswith(" "):
            before.append(line[1:])
            after.append(line[1:])

        elif line.startswith("-"):
            before.append(line[1:])

        elif line.startswith("+"):
            after.append(line[1:])

    return (
        evidence in "\n".join(before)
        or evidence in "\n".join(after)
    )


def resolve_evidence(patch: str, evidence: str) -> str:
    """Verifie une preuve et retourne son contenu source."""

    # Cas d'une ligne copiee avec son prefixe Git.
    if evidence.startswith(("+", "-")) and "\n" not in evidence:
        inside_hunk = False

        for line in patch.split("\n"):
            if line.startswith("@@ "):
                inside_hunk = True
                continue

            if inside_hunk and line == evidence:
                source = line[1:].strip()

                if len(source) < 3:
                    raise ValidationError("Preuve insuffisante.")

                return source

    # Compatibilite avec les extraits de code sans prefixe Git.
    if patch_contains_evidence(patch, evidence):
        return evidence

    raise ValidationError("Preuve absente du diff.")


def validate_finding(data, patches: dict) -> Finding:
    """Valide une observation individuelle."""

    expected_fields = {
        "severity",
        "category",
        "file",
        "evidence",
        "title",
        "description",
        "recommendation",
    }

    if not isinstance(data, dict):
        raise ValidationError("Observation invalide.")

    if set(data) != expected_fields:
        raise ValidationError("Structure de l'observation invalide.")

    severity = require_text(data["severity"], "severity", 20)
    category = require_text(data["category"], "category", 30)
    filename = require_text(data["file"], "file", 1000)
    evidence = require_text(data["evidence"], "evidence", 1000)

    if severity not in SEVERITIES:
        raise ValidationError("Gravite inconnue.")

    if category not in CATEGORIES:
        raise ValidationError("Categorie inconnue.")

    if filename not in patches:
        raise ValidationError("Fichier non analyse.")

    if len(evidence) < 3:
        raise ValidationError("Preuve insuffisante.")

    evidence = resolve_evidence(
        patches[filename],
        evidence,
    )

    return Finding(
        severity=severity,
        category=category,
        file=filename,
        evidence=evidence,
        title=require_text(data["title"], "title", 200),
        description=require_text(
            data["description"], "description"
        ),
        recommendation=require_text(
            data["recommendation"], "recommendation"
        ),
    )


def calculate_risk(findings: list[Finding]) -> str:
    """Calcule le risque selon les observations retenues."""

    priorities = {
        "info": 0,
        "low": 1,
        "medium": 2,
        "high": 3,
        "critical": 4,
    }

    if not findings:
        return "low"

    severity = max(
        (finding.severity for finding in findings),
        key=priorities.__getitem__,
    )

    return "low" if severity == "info" else severity


def validate_analysis(result: AnalysisResult) -> ValidatedReview:
    """Valide une analyse en utilisant son contexte d'origine."""

    data = parse_json(result.response.content)

    expected_fields = {
        "summary",
        "risk_level",
        "findings",
        "missing_tests",
    }

    if set(data) != expected_fields:
        raise ValidationError("Structure globale invalide.")

    summary = require_text(data["summary"], "summary")
    model_risk = require_text(data["risk_level"], "risk_level", 20)

    if model_risk not in RISK_LEVELS:
        raise ValidationError("Niveau de risque invalide.")

    raw_findings = data["findings"]

    if not isinstance(raw_findings, list) or len(raw_findings) > 6:
        raise ValidationError("Liste des observations invalide.")

    raw_tests = data["missing_tests"]

    if not isinstance(raw_tests, list) or len(raw_tests) > 8:
        raise ValidationError("Liste des tests manquants invalide.")

    missing_tests = tuple(
        require_text(test, "missing_tests", 500)
        for test in raw_tests
    )

    context = json.loads(result.context.prompt)

    patches = {
        file["filename"]: file["patch"]
        for file in context["files"]
        if file["filename"] in result.context.analyzed_files
    }

    findings = []
    rejected = []

    for index, item in enumerate(raw_findings, start=1):
        try:
            finding = validate_finding(item, patches)

            if finding in findings:
                raise ValidationError("Observation dupliquee.")

            findings.append(finding)

        except ValidationError as error:
            rejected.append(
                RejectedFinding(
                    index=index,
                    reason=str(error),
                )
            )

    return ValidatedReview(
        summary=summary,
        risk_level=calculate_risk(findings),
        model_risk_level=model_risk,
        findings=tuple(findings),
        rejected_findings=tuple(rejected),
        missing_tests=missing_tests,
        complete=not rejected and not result.context.skipped_files,
    )
