
import json

import pytest

from outils.ai_guardian import batch_review
from outils.ai_guardian.analyzer import AnalysisError
from outils.ai_guardian.batch_review import (
    prepare_batches,
    run_batched_review,
)
from outils.ai_guardian.gemini_client import GeminiError
from outils.ai_guardian.github_client import ChangedFile, PullRequest
from outils.ai_guardian.ollama_client import AIResponse, OllamaError


def make_file(filename="notes.py"):
    return ChangedFile(
        filename=filename,
        status="modified",
        additions=1,
        deletions=1,
        patch="@@ -1 +1 @@\n-old_code\n+new_code",
    )


def make_large_file():
    line = '+value = "' + "x" * 100 + '"'

    patch = (
        "@@ -0,0 +1,80 @@\n"
        + "\n".join([line] * 80)
    )

    return ChangedFile(
        filename="large.py",
        status="added",
        additions=80,
        deletions=0,
        patch=patch,
    )


def make_pr(*files):
    return PullRequest(
        number=44,
        title="Analyse par lots",
        base="develop",
        head="feature/test",
        base_sha="abc123",
        head_sha="def456",
        files=tuple(files),
    )


class FakeClient:
    """Simule plusieurs appels au modele IA."""

    def __init__(
        self,
        fail_on=(),
        invalid_on=(),
    ):
        self.calls = []
        self.fail_on = fail_on
        self.invalid_on = invalid_on

    def chat(self, system, prompt):
        data = json.loads(prompt)
        self.calls.append(data)

        number = len(self.calls)

        if number in self.fail_on:
            raise OllamaError(
                "Inference indisponible."
            )

        findings = []

        for file in data["files"]:
            evidence = next(
                line
                for line in file["patch"].split("\n")
                if line.startswith("+")
            )

            findings.append({
                "severity": "medium",
                "category": "bug",
                "file": file["filename"],
                "evidence": evidence,
                "title": "Observation de test",
                "description": "Probleme simule.",
                "recommendation": "Verifier le code.",
            })

        review = {
            "summary": "Analyse simulee.",
            "risk_level": "high",
            "findings": findings,
            "missing_tests": [
                "Ajouter un test de regression."
            ],
        }

        content = (
            "{}"
            if number in self.invalid_on
            else json.dumps(review)
        )

        return AIResponse(
            content=content,
            model="qwen2.5-coder:3b",
            duration=10.0,
            tokens=100,
            tokens_per_second=20.0,
        )


def test_batch_prepare_fragments():
    pr = make_pr(
        make_file(),
        make_large_file(),
    )

    plan = prepare_batches(pr)

    assert len(plan.contexts) == 2
    assert plan.skipped_files == ()

    for context in plan.contexts:
        assert len(context.analyzed_files) == len(
            set(context.analyzed_files)
        )

    assert sum(
        context.analyzed_files.count("large.py")
        for context in plan.contexts
    ) == 2


def test_batch_aggregate_unique_files():
    pr = make_pr(
        make_file(),
        make_large_file(),
    )

    client = FakeClient()

    result, review = run_batched_review(
        pr,
        client,
    )

    assert len(client.calls) == 2

    assert result.context.analyzed_files == (
        "notes.py",
        "large.py",
    )

    assert result.context.skipped_files == ()
    assert result.response.duration == 20.0
    assert result.response.tokens == 200
    assert result.response.tokens_per_second == 20.0

    assert review.risk_level == "medium"
    assert review.model_risk_level == "high"
    assert review.complete


def test_batch_duplicate_findings():
    pr = make_pr(make_large_file())

    result, review = run_batched_review(
        pr,
        FakeClient(),
    )

    assert result.context.analyzed_files == (
        "large.py",
    )

    assert len(review.findings) == 1
    assert len(review.missing_tests) == 1
    assert review.complete


def test_batch_partial_failure():
    pr = make_pr(make_large_file())

    result, review = run_batched_review(
        pr,
        FakeClient(fail_on=(2,)),
    )

    assert result.context.analyzed_files == ()
    assert len(result.context.skipped_files) == 1

    skipped = result.context.skipped_files[0]

    assert skipped.filename == "large.py"
    assert "1/2 fragments" in skipped.reason
    assert "Echec" in skipped.reason

    assert len(review.findings) == 1
    assert not review.complete


def test_batch_invalid_model_response():
    pr = make_pr(make_large_file())

    result, review = run_batched_review(
        pr,
        FakeClient(invalid_on=(2,)),
    )

    assert not review.complete
    assert result.response.tokens == 200
    assert result.response.duration == 20.0

    assert "Reponse du modele invalide" in (
        result.context.skipped_files[0].reason
    )


def test_batch_all_failed():
    pr = make_pr(make_file())

    with pytest.raises(
        AnalysisError,
        match="Aucun lot analyse avec succes",
    ):
        run_batched_review(
            pr,
            FakeClient(fail_on=(1,)),
        )


def test_batch_missing_patch():
    unavailable = ChangedFile(
        filename="image.png",
        status="modified",
        additions=0,
        deletions=0,
        patch=None,
    )

    result, review = run_batched_review(
        make_pr(make_file(), unavailable),
        FakeClient(),
    )

    assert result.context.analyzed_files == (
        "notes.py",
    )

    assert result.context.skipped_files[0].filename == (
        "image.png"
    )

    assert not review.complete


def test_batch_execution_limit():
    pr = make_pr(make_large_file())
    client = FakeClient()

    result, review = run_batched_review(
        pr,
        client,
        max_batches=1,
    )

    assert len(client.calls) == 1
    assert result.context.analyzed_files == ()
    assert not review.complete

    assert "Limite du nombre de lots" in (
        result.context.skipped_files[0].reason
    )


def test_batch_time_budget(monkeypatch):
    pr = make_pr(make_large_file())
    client = FakeClient()

    clock = iter([0.0, 0.0, 11.0])

    monkeypatch.setattr(
        batch_review,
        "monotonic",
        lambda: next(clock),
    )

    result, review = run_batched_review(
        pr,
        client,
        max_seconds=10,
    )

    assert len(client.calls) == 1
    assert not review.complete
    assert result.context.analyzed_files == ()

    assert len(result.context.skipped_files) == 1

    skipped = result.context.skipped_files[0]

    assert skipped.filename == "large.py"
    assert "1/2 fragments" in skipped.reason
    assert "Budget temporel atteint" in skipped.reason

    assert result.response.tokens == 100
    assert len(review.findings) == 1


def test_batch_invalid_time_budget():
    pr = make_pr(make_file())
    client = FakeClient()

    with pytest.raises(
        AnalysisError,
        match="Budget temporel invalide",
    ):
        run_batched_review(
            pr,
            client,
            max_seconds=0,
        )

    assert client.calls == []


def test_batch_gemini_partial_failure():
    class FakeGeminiClient(FakeClient):
        def chat(self, system, prompt):
            if len(self.calls) == 1:
                raise GeminiError("Erreur Gemini HTTP 503.")

            return super().chat(system, prompt)

    pr = make_pr(make_large_file())

    result, review = run_batched_review(
        pr,
        FakeGeminiClient(),
    )

    assert not review.complete
    assert len(review.findings) == 1
    assert result.context.analyzed_files == ()
    assert len(result.context.skipped_files) == 1

    assert "Echec de l'inference" in (
        result.context.skipped_files[0].reason
    )
