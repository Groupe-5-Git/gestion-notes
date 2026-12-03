
import json

from outils.ai_guardian.analyzer import (
    AnalysisContext,
    AnalysisResult,
    SkippedFile,
)
from outils.ai_guardian.github_client import ChangedFile, PullRequest
from outils.ai_guardian.ollama_client import AIResponse
from outils.ai_guardian.reporter import (
    build_report,
    literal_block,
    render_markdown,
    write_reports,
)
from outils.ai_guardian.security import (
    Finding,
    RejectedFinding,
    ValidatedReview,
)


def make_report(
    partial=False,
    empty=False,
    summary="Correction du calcul de la moyenne.",
):
    file = ChangedFile(
        filename="notes.py",
        status="modified",
        additions=1,
        deletions=1,
        patch="@@ -1 +1 @@\n-return 0\n+return sum(notes) / len(notes)",
    )

    files = [file]
    skipped = ()

    if partial:
        files.append(
            ChangedFile(
                filename="image.png",
                status="modified",
                additions=0,
                deletions=0,
                patch=None,
            )
        )

        skipped = (
            SkippedFile("image.png", "Patch indisponible"),
        )

    pr = PullRequest(
        number=44,
        title="Correction des notes",
        base="develop",
        head="feature/test",
        base_sha="abc123",
        head_sha="def456",
        files=tuple(files),
    )

    result = AnalysisResult(
        response=AIResponse(
            content="{}",
            model="qwen2.5-coder:3b",
            duration=18.21,
            tokens=167,
            tokens_per_second=12.76,
        ),
        context=AnalysisContext(
            prompt="{}",
            analyzed_files=("notes.py",),
            skipped_files=skipped,
        ),
    )

    findings = ()

    if not empty:
        findings = (
            Finding(
                severity="high",
                category="bug",
                file="notes.py",
                evidence="return sum(notes) / len(notes)",
                title="Division par zero",
                description="La liste peut etre vide.",
                recommendation="Verifier la liste avant le calcul.",
            ),
        )

    rejected = (
        RejectedFinding(2, "Preuve absente du diff."),
    ) if partial else ()

    review = ValidatedReview(
        summary=summary,
        risk_level="low" if empty else "high",
        model_risk_level="high",
        findings=findings,
        rejected_findings=rejected,
        missing_tests=("Tester une liste vide.",),
        complete=not partial,
    )

    return build_report(pr, result, review)


def test_report_statistics():
    report = make_report()

    assert report["statistics"]["accepted"] == 1
    assert report["statistics"]["rejected"] == 0
    assert report["statistics"]["by_severity"]["high"] == 1
    assert report["coverage"]["percentage"] == 100
    assert report["pull_request"]["head_sha"] == "def456"
    assert report["human_review_required"] is True


def test_report_inference_metrics():
    report = make_report()

    assert report["inference"]["model"] == "qwen2.5-coder:3b"
    assert report["inference"]["duration_seconds"] == 18.21
    assert report["inference"]["tokens"] == 167
    assert report["inference"]["tokens_per_second"] == 12.76


def test_report_partial_coverage():
    report = make_report(partial=True)
    markdown = render_markdown(report)

    assert report["coverage"]["percentage"] == 50
    assert report["statistics"]["rejected"] == 1
    assert "Partielle" in markdown
    assert "image.png" in markdown
    assert "Preuve absente du diff." in markdown


def test_report_indeterminate_risk():
    report = make_report(partial=True, empty=True)
    markdown = render_markdown(report)

    assert "INDETERMINE" in markdown
    assert "ne garantit pas l'absence de bugs" in markdown


def test_report_markdown():
    markdown = render_markdown(make_report())

    assert markdown.startswith("<!-- ai-code-guardian -->")
    assert "AI Code Guardian - Review Report" in markdown
    assert "Division par zero" in markdown
    assert "return sum(notes) / len(notes)" in markdown
    assert "Une revue humaine reste obligatoire" in markdown


def test_report_untrusted_content():
    malicious = (
        "@everyone\n"
        "```\n"
        "# Faux titre\n"
        '<script>alert("test")</script>\n'
        "[Lien](https://example.com)"
    )

    markdown = render_markdown(
        make_report(summary=malicious)
    )

    for line in malicious.splitlines():
        assert "\n    " + line in markdown
        assert "\n" + line + "\n" not in markdown

    assert literal_block("test\u202E") == "    test\uFFFD"


def test_report_write_files(tmp_path):
    report = make_report()

    markdown_path, json_path = write_reports(
        report,
        tmp_path / "reports",
    )

    assert markdown_path.is_file()
    assert json_path.is_file()

    loaded = json.loads(
        json_path.read_text(encoding="utf-8")
    )

    assert loaded["pull_request"]["number"] == 44
    assert loaded["statistics"]["accepted"] == 1
    assert loaded["human_review_required"] is True

    markdown = markdown_path.read_text(encoding="utf-8")

    assert "AI Code Guardian" in markdown
