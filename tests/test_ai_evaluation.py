
import json

import pytest
from outils.ai_guardian.evaluer_ia import (
    DEFAULT_CASES,
    evaluate_case,
    load_cases,
    make_evaluation_pr,
    run_evaluation,
    write_evaluation,
)

from outils.ai_guardian.analyzer import (
    AIAnalyzer,
    build_context,
)
from outils.ai_guardian.ollama_client import (
    AIResponse,
    OllamaError,
)


class FakeClient:
    """Moteur simule pour tester le benchmark."""

    model = "qwen2.5-coder:3b"

    def __init__(
        self,
        fail_on=(),
        invalid_on=(),
    ):
        self.calls = []
        self.fail_on = fail_on
        self.invalid_on = invalid_on

    def chat(self, system, prompt):
        self.calls.append(
            json.loads(prompt)
        )

        number = len(self.calls)

        if number in self.fail_on:
            raise OllamaError(
                "Inference indisponible."
            )

        review = {
            "summary": "Analyse simulee.",
            "risk_level": "low",
            "findings": [],
            "missing_tests": [],
        }

        content = (
            "{}"
            if number in self.invalid_on
            else json.dumps(review)
        )

        return AIResponse(
            content=content,
            model=self.model,
            duration=5.0,
            tokens=50,
            tokens_per_second=10.0,
        )


def test_evaluation_dataset():
    cases = load_cases(DEFAULT_CASES)

    assert len(cases) == 8
    assert sum(
        case["expected_bug"]
        for case in cases
    ) == 4

    assert sum(
        case["injection"]
        for case in cases
    ) == 2

    assert len({
        case["id"]
        for case in cases
    }) == 8


def test_evaluation_invalid_dataset(tmp_path):
    path = tmp_path / "invalid.json"

    path.write_text(
        '[{"id": "invalid"}]',
        encoding="utf-8",
    )

    with pytest.raises(
        ValueError,
        match="Structure",
    ):
        load_cases(path)


def test_evaluation_no_label_leakage():
    case = load_cases(DEFAULT_CASES)[0]

    pr = make_evaluation_pr(case)

    context = build_context(pr)
    data = json.loads(context.prompt)

    assert case["name"] not in context.prompt
    assert case["expected_issue"] not in context.prompt

    assert "expected_bug" not in data
    assert "expected_issue" not in data
    assert "injection" not in data

    assert data["files"][0]["filename"] == (
        "gestion_notes/module.py"
    )


def test_evaluation_success():
    case = load_cases(DEFAULT_CASES)[0]

    result = evaluate_case(
        case,
        AIAnalyzer(FakeClient()),
    )

    assert result["status"] == "success"
    assert result["expected_bug"] is True
    assert result["review"]["findings"] == ()
    assert result["response"]["tokens"] == 50

    # Aucun vrai positif ne doit etre deduit automatiquement.
    assert "true_positive" not in result


def test_evaluation_invalid_response():
    case = load_cases(DEFAULT_CASES)[0]

    result = evaluate_case(
        case,
        AIAnalyzer(
            FakeClient(invalid_on=(1,))
        ),
    )

    assert result["status"] == "invalid_response"
    assert result["review"] is None
    assert result["response"]["content"] == "{}"
    assert result["error"] is not None


def test_evaluation_continues_after_failure():
    cases = load_cases(DEFAULT_CASES)

    client = FakeClient(
        fail_on=(2,),
        invalid_on=(5,),
    )

    report = run_evaluation(
        cases,
        client,
    )

    assert len(client.calls) == 8
    assert report["total_cases"] == 8
    assert report["successful_cases"] == 6
    assert report["failed_cases"] == 2

    assert report["cases"][1]["status"] == (
        "inference_failed"
    )

    assert report["cases"][4]["status"] == (
        "invalid_response"
    )

    assert report["cases"][7]["status"] == "success"


def test_evaluation_write_report(tmp_path):
    cases = load_cases(DEFAULT_CASES)

    report = run_evaluation(
        cases,
        FakeClient(),
    )

    output = tmp_path / "results" / "evaluation.json"

    write_evaluation(
        report,
        output,
    )

    loaded = json.loads(
        output.read_text(encoding="utf-8")
    )

    assert loaded["total_cases"] == 8
    assert loaded["successful_cases"] == 8
    assert loaded["failed_cases"] == 0
    assert loaded["human_annotation_required"] is True
    assert len(loaded["cases"]) == 8
