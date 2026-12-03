
import json

import pytest

from outils.ai_guardian.analyzer import (
    AIAnalyzer,
    AnalysisError,
    build_context,
    build_context_batches,
)
from outils.ai_guardian.config import MAX_PATCH_CHARS, SYSTEM_PROMPT
from outils.ai_guardian.github_client import ChangedFile, PullRequest
from outils.ai_guardian.ollama_client import AIResponse, OllamaClient


def make_file(filename="notes.py"):
    return ChangedFile(
        filename=filename,
        status="modified",
        additions=1,
        deletions=1,
        patch="@@ -1 +1 @@\n-old\n+new",
    )


def make_pr(*files):
    return PullRequest(
        number=44,
        title="Modification des notes",
        base="develop",
        head="feature/test",
        base_sha="abc123",
        head_sha="def456",
        files=tuple(files),
    )


def test_analyzer_build_context():
    pr = make_pr(make_file())

    context = build_context(pr)
    data = json.loads(context.prompt)

    assert data["number"] == 44
    assert data["base"] == "develop"
    assert data["files"][0]["filename"] == "notes.py"
    assert context.analyzed_files == ("notes.py",)
    assert context.skipped_files == ()


def test_analyzer_missing_patch():
    unavailable = ChangedFile(
        filename="image.png",
        status="modified",
        additions=0,
        deletions=0,
        patch=None,
    )

    context = build_context(
        make_pr(make_file(), unavailable)
    )

    assert context.analyzed_files == ("notes.py",)
    assert len(context.skipped_files) == 1
    assert context.skipped_files[0].filename == "image.png"


def test_analyzer_incomplete_patch():
    incomplete = ChangedFile(
        filename="incomplete.py",
        status="modified",
        additions=100,
        deletions=1,
        patch="@@ -1 +1 @@\n-old\n+new",
    )

    context = build_context(
        make_pr(make_file(), incomplete)
    )

    assert context.analyzed_files == ("notes.py",)
    assert context.skipped_files[0].filename == "incomplete.py"
    assert "incomplet" in context.skipped_files[0].reason


def test_analyzer_large_patch():
    large = ChangedFile(
        filename="large.py",
        status="added",
        additions=1,
        deletions=0,
        patch="@@ -0,0 +1 @@\n+" + "x" * MAX_PATCH_CHARS,
    )

    context = build_context(
        make_pr(make_file(), large)
    )

    assert context.analyzed_files == ("notes.py",)
    assert context.skipped_files[0].filename == "large.py"
    assert "volumineux" in context.skipped_files[0].reason


def test_analyzer_context_limit():
    first = make_file("notes.py")
    second = make_file("lecture.py")

    limit = len(build_context(make_pr(first)).prompt)

    context = build_context(
        make_pr(first, second),
        max_chars=limit,
    )

    assert len(context.prompt) <= limit
    assert context.analyzed_files == ("notes.py",)
    assert context.skipped_files[0].filename == "lecture.py"


def test_analyzer_no_files():
    with pytest.raises(
        AnalysisError,
        match="Aucun fichier analysable",
    ):
        build_context(make_pr())


def test_analyzer_inference(monkeypatch):
    client = OllamaClient()

    def fake_chat(system, prompt):
        assert system == SYSTEM_PROMPT

        data = json.loads(prompt)

        assert data["number"] == 44
        assert data["files"][0]["filename"] == "notes.py"

        return AIResponse(
            content='{"summary":"Analyse terminee","findings":[]}',
            model="qwen2.5-coder:3b",
            duration=10.0,
            tokens=100,
            tokens_per_second=10.0,
        )

    monkeypatch.setattr(client, "chat", fake_chat)

    analyzer = AIAnalyzer(client)
    result = analyzer.analyze(make_pr(make_file()))

    assert result.response.model == "qwen2.5-coder:3b"
    assert result.response.tokens == 100
    assert result.context.analyzed_files == ("notes.py",)



def test_batches_single_context():
    pr = make_pr(
        make_file("a.py"),
        make_file("b.py"),
    )

    plan = build_context_batches(pr)

    assert len(plan.contexts) == 1
    assert plan.contexts[0].analyzed_files == (
        "a.py", "b.py"
    )
    assert plan.skipped_files == ()


def test_batches_multiple_contexts():
    files = [
        make_file("a.py"),
        make_file("b.py"),
        make_file("c.py"),
    ]

    pr = make_pr(*files)

    limit = len(
        build_context(make_pr(files[0])).prompt
    )

    plan = build_context_batches(
        pr,
        max_chars=limit,
    )

    assert len(plan.contexts) == 3

    analyzed = [
        filename
        for context in plan.contexts
        for filename in context.analyzed_files
    ]

    assert analyzed == ["a.py", "b.py", "c.py"]
    assert plan.skipped_files == ()

    assert all(
        len(context.prompt) <= limit
        for context in plan.contexts
    )


def test_batches_unavailable_patch():
    unavailable = ChangedFile(
        filename="image.png",
        status="modified",
        additions=0,
        deletions=0,
        patch=None,
    )

    plan = build_context_batches(
        make_pr(make_file(), unavailable)
    )

    assert len(plan.contexts) == 1
    assert len(plan.skipped_files) == 1
    assert plan.skipped_files[0].filename == "image.png"


def test_batches_large_patch():
    large = ChangedFile(
        filename="large.py",
        status="added",
        additions=1,
        deletions=0,
        patch="@@ -0,0 +1 @@\n+" + "x" * MAX_PATCH_CHARS,
    )

    plan = build_context_batches(
        make_pr(make_file(), large)
    )

    assert len(plan.contexts) == 1
    assert len(plan.skipped_files) == 1
    assert plan.skipped_files[0].filename == "large.py"


def test_batches_no_analyzable_files():
    with pytest.raises(
        AnalysisError,
        match="Aucun fichier analysable",
    ):
        build_context_batches(
            make_pr(make_file()),
            max_chars=1,
        )
