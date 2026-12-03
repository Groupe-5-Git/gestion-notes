
import json

import pytest

from outils.ai_guardian.analyzer import AnalysisResult, build_context
from outils.ai_guardian.github_client import ChangedFile, PullRequest
from outils.ai_guardian.ollama_client import AIResponse
from outils.ai_guardian.security import (
    ValidationError,
    parse_json,
    patch_contains_evidence,
    validate_analysis,
)


def make_finding():
    return {
        "severity": "high",
        "category": "bug",
        "file": "notes.py",
        "evidence": "return sum(notes) / len(notes)",
        "title": "Division par zero",
        "description": "La liste de notes peut etre vide.",
        "recommendation": "Verifier que la liste est non vide.",
    }


def make_review():
    return {
        "summary": "Modification du calcul de la moyenne.",
        "risk_level": "high",
        "findings": [make_finding()],
        "missing_tests": ["Tester une liste vide."],
    }


def make_result(review, extra_files=()):
    file = ChangedFile(
        filename="notes.py",
        status="modified",
        additions=1,
        deletions=1,
        patch=(
            "@@ -1,2 +1,2 @@\n"
            " def moyenne(notes):\n"
            "-    return 0\n"
            "+    return sum(notes) / len(notes)"
        ),
    )

    pr = PullRequest(
        number=44,
        title="Modification de la moyenne",
        base="develop",
        head="feature/test",
        base_sha="abc123",
        head_sha="def456",
        files=(file, *extra_files),
    )

    return AnalysisResult(
        response=AIResponse(
            content=json.dumps(review),
            model="qwen2.5-coder:3b",
            duration=10.0,
            tokens=100,
            tokens_per_second=10.0,
        ),
        context=build_context(pr),
    )


def test_security_valid_review():
    result = validate_analysis(make_result(make_review()))

    assert result.complete
    assert result.risk_level == "high"
    assert len(result.findings) == 1
    assert result.rejected_findings == ()


@pytest.mark.parametrize(
    "content",
    [
        "Ceci n'est pas du JSON",
        '["invalid"]',
        '{"summary":"a","summary":"b"}',
        '{"value":NaN}',
    ],
)
def test_security_invalid_json(content):
    with pytest.raises(ValidationError):
        parse_json(content)


def test_security_invalid_structure():
    review = make_review()
    del review["summary"]

    with pytest.raises(ValidationError, match="Structure"):
        validate_analysis(make_result(review))


@pytest.mark.parametrize(
    ("field", "value", "reason"),
    [
        ("file", "database.py", "Fichier non analyse"),
        ("evidence", "password = secret", "Preuve absente"),
        ("severity", "extreme", "Gravite inconnue"),
        ("category", "unknown", "Categorie inconnue"),
    ],
)
def test_security_rejects_invalid_finding(field, value, reason):
    review = make_review()
    review["findings"][0][field] = value

    result = validate_analysis(make_result(review))

    assert result.findings == ()
    assert len(result.rejected_findings) == 1
    assert reason in result.rejected_findings[0].reason
    assert not result.complete


def test_security_recalculates_risk():
    review = make_review()
    review["risk_level"] = "low"

    result = validate_analysis(make_result(review))

    assert result.model_risk_level == "low"
    assert result.risk_level == "high"


def test_security_duplicate_finding():
    review = make_review()
    review["findings"].append(make_finding())

    result = validate_analysis(make_result(review))

    assert len(result.findings) == 1
    assert len(result.rejected_findings) == 1
    assert not result.complete


def test_security_empty_findings():
    review = make_review()
    review["findings"] = []

    result = validate_analysis(make_result(review))

    assert result.findings == ()
    assert result.risk_level == "low"


def test_security_partial_coverage():
    skipped = ChangedFile(
        filename="image.png",
        status="modified",
        additions=0,
        deletions=0,
        patch=None,
    )

    result = validate_analysis(
        make_result(make_review(), (skipped,))
    )

    assert len(result.findings) == 1
    assert not result.complete


def test_security_evidence_different_versions():
    patch = "@@ -1 +1 @@\n-old_code\n+new_code"

    assert patch_contains_evidence(patch, "old_code")
    assert patch_contains_evidence(patch, "new_code")
    assert not patch_contains_evidence(
        patch, "old_code\nnew_code"
    )


@pytest.mark.parametrize(
    ("evidence", "expected"),
    [
        (
            "+    return sum(notes) / len(notes)",
            "return sum(notes) / len(notes)",
        ),
        (
            "-    return 0",
            "return 0",
        ),
    ],
)
def test_security_accepts_exact_diff_line(evidence, expected):
    review = make_review()
    review["findings"][0]["evidence"] = evidence

    result = validate_analysis(make_result(review))

    assert len(result.findings) == 1
    assert result.findings[0].evidence == expected
    assert result.rejected_findings == ()
    assert result.complete


@pytest.mark.parametrize(
    "evidence",
    [
        "+    return 0",
        "+    return invented_function(notes)",
    ],
)
def test_security_rejects_invalid_diff_line(evidence):
    review = make_review()
    review["findings"][0]["evidence"] = evidence

    result = validate_analysis(make_result(review))

    assert result.findings == ()
    assert len(result.rejected_findings) == 1
    assert "Preuve absente" in (
        result.rejected_findings[0].reason
    )
    assert not result.complete
