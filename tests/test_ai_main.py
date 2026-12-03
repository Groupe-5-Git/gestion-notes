
import json

import pytest

from outils.ai_guardian import main as guardian_main
from outils.ai_guardian.github_client import ChangedFile, PullRequest
from outils.ai_guardian.ollama_client import AIResponse, OllamaError


@pytest.fixture
def configured_env(monkeypatch):
    monkeypatch.setenv("GITHUB_REPOSITORY", "owner/repo")
    monkeypatch.setenv("GH_TOKEN", "fake-token")
    monkeypatch.setenv("PR_NUMBER", "44")
    monkeypatch.setenv("EXPECTED_HEAD_SHA", "def456")
    monkeypatch.setenv("EXPECTED_BASE_SHA", "abc123")


@pytest.fixture
def mock_clients(monkeypatch):
    pr = PullRequest(
        number=44,
        title="Modification de la moyenne",
        base="develop",
        head="feature/test",
        base_sha="abc123",
        head_sha="def456",
        files=(
            ChangedFile(
                filename="notes.py",
                status="modified",
                additions=1,
                deletions=1,
                patch=(
                    "@@ -1 +1 @@\n"
                    "-return 0\n"
                    "+return sum(notes) / len(notes)"
                ),
            ),
        ),
    )

    response = {
        "summary": "Modification du calcul de la moyenne.",
        "risk_level": "high",
        "findings": [
            {
                "severity": "high",
                "category": "bug",
                "file": "notes.py",
                "evidence": "return sum(notes) / len(notes)",
                "title": "Division par zero",
                "description": "La liste peut etre vide.",
                "recommendation": "Verifier la liste avant le calcul.",
            }
        ],
        "missing_tests": [
            "Tester une liste vide."
        ],
    }

    class FakeGitHubClient:
        def __init__(self, repository, token):
            assert repository == "owner/repo"
            assert token == "fake-token"

        def get_pull_request(self, number):
            assert number == 44
            return pr

    class FakeOllamaClient:
        def __init__(self, model, timeout=300):
            self.model = model
            assert timeout == 240

        def chat(self, system, prompt):
            data = json.loads(prompt)

            assert data["number"] == 44
            assert data["files"][0]["filename"] == "notes.py"

            return AIResponse(
                content=json.dumps(response),
                model=self.model,
                duration=18.21,
                tokens=167,
                tokens_per_second=12.76,
            )

    monkeypatch.setattr(
        guardian_main,
        "GitHubClient",
        FakeGitHubClient,
    )

    monkeypatch.setattr(
        guardian_main,
        "OllamaClient",
        FakeOllamaClient,
    )

    return response


def test_main_full_review(
    configured_env,
    mock_clients,
    tmp_path,
):
    output = tmp_path / "reports"

    code = guardian_main.main(
        ["--output-dir", str(output)]
    )

    assert code == 0
    assert (output / "review.md").is_file()
    assert (output / "review.json").is_file()

    report = json.loads(
        (output / "review.json").read_text(
            encoding="utf-8"
        )
    )

    assert report["statistics"]["accepted"] == 1
    assert report["review"]["risk_level"] == "high"
    assert report["coverage"]["percentage"] == 100
    assert report["human_review_required"] is True
    assert report["pull_request"]["head_sha"] == "def456"


def test_main_missing_token(
    configured_env,
    monkeypatch,
    capsys,
):
    monkeypatch.delenv("GH_TOKEN")

    assert guardian_main.main([]) == 1

    error = capsys.readouterr().err

    assert "GH_TOKEN" in error
    assert "manquante" in error


def test_main_invalid_pr_number(
    configured_env,
    monkeypatch,
    capsys,
):
    monkeypatch.setenv("PR_NUMBER", "invalid")

    assert guardian_main.main([]) == 1
    assert "Numero de pull request invalide" in (
        capsys.readouterr().err
    )


@pytest.mark.parametrize(
    "variable",
    [
        "EXPECTED_HEAD_SHA",
        "EXPECTED_BASE_SHA",
    ],
)
def test_main_stale_commit(
    configured_env,
    mock_clients,
    monkeypatch,
    tmp_path,
    capsys,
    variable,
):
    monkeypatch.setenv(variable, "outdated-sha")

    output = tmp_path / "reports"

    code = guardian_main.main(
        ["--output-dir", str(output)]
    )

    assert code == 1
    assert not output.exists()
    assert "commits attendus" in (
        capsys.readouterr().err
    )


def test_main_ollama_failure(
    configured_env,
    mock_clients,
    monkeypatch,
    tmp_path,
):
    def unavailable(self, system, prompt):
        raise OllamaError("Moteur indisponible.")

    monkeypatch.setattr(
        guardian_main.OllamaClient,
        "chat",
        unavailable,
    )

    output = tmp_path / "reports"

    code = guardian_main.main(
        ["--output-dir", str(output)]
    )

    assert code == 1
    assert not output.exists()


def test_main_invalid_model_response(
    configured_env,
    mock_clients,
    tmp_path,
):
    mock_clients.clear()
    mock_clients["invalid"] = True

    output = tmp_path / "reports"

    code = guardian_main.main(
        ["--output-dir", str(output)]
    )

    assert code == 1
    assert not output.exists()



def test_main_gemini_review(
    configured_env,
    mock_clients,
    monkeypatch,
    tmp_path,
):
    class FakeGeminiClient:
        def __init__(self, model, timeout=60):
            assert model == "gemini-3.5-flash-lite"
            assert timeout == 60
            self.model = model

        def chat(self, system, prompt):
            data = json.loads(prompt)

            assert data["number"] == 44

            return AIResponse(
                content=json.dumps(mock_clients),
                model=self.model,
                duration=1.25,
                tokens=150,
                tokens_per_second=0.0,
            )

    monkeypatch.setattr(
        guardian_main,
        "GeminiClient",
        FakeGeminiClient,
    )

    original_review = guardian_main.run_batched_review

    def check_budget(
        pr,
        client,
        *,
        max_batches,
        max_seconds,
    ):
        assert max_batches == 40
        assert max_seconds == 300

        return original_review(
            pr,
            client,
            max_batches=max_batches,
            max_seconds=max_seconds,
        )

    monkeypatch.setattr(
        guardian_main,
        "run_batched_review",
        check_budget,
    )

    output = tmp_path / "reports"

    code = guardian_main.main([
        "--provider", "gemini",
        "--output-dir", str(output),
    ])

    assert code == 0

    report = json.loads(
        (output / "review.json").read_text(
            encoding="utf-8"
        )
    )

    assert report["statistics"]["accepted"] == 1
    assert report["coverage"]["percentage"] == 100
    assert report["human_review_required"] is True
    assert report["inference"]["model"] == (
        "gemini-3.5-flash-lite"
    )
