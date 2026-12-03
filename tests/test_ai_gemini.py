
import io
import json
from urllib.error import HTTPError, URLError

import pytest

from outils.ai_guardian import gemini_client
from outils.ai_guardian.gemini_client import (
    DEFAULT_GEMINI_MODEL,
    GeminiClient,
    GeminiError,
)


def mock_response(monkeypatch, payload):
    """Simule une reponse HTTP Gemini."""

    def fake_urlopen(request, timeout):
        body = json.loads(request.data)

        assert request.full_url.endswith(
            ":generateContent"
        )

        assert request.get_header(
            "X-goog-api-key"
        ) == "test-key"

        assert "test-key" not in request.full_url

        assert body["generationConfig"][
            "responseMimeType"
        ] == "application/json"

        assert body["generationConfig"][
            "responseJsonSchema"
        ]["type"] == "object"

        assert body["generationConfig"][
            "thinkingConfig"
        ]["thinkingLevel"] == "LOW"

        return io.BytesIO(
            json.dumps(payload).encode("utf-8")
        )

    monkeypatch.setattr(
        gemini_client,
        "urlopen",
        fake_urlopen,
    )


def test_gemini_success(monkeypatch):
    mock_response(
        monkeypatch,
        {
            "candidates": [
                {
                    "finishReason": "STOP",
                    "content": {
                        "parts": [
                            {
                                "text": "Raisonnement",
                                "thought": True,
                            },
                            {"text": '{"findings":[]}'},
                        ]
                    },
                }
            ],
            "usageMetadata": {
                "candidatesTokenCount": 80,
            },
        },
    )

    client = GeminiClient(api_key="test-key")

    result = client.chat(
        "Systeme",
        "Analyse du code",
    )

    assert result.content == '{"findings":[]}'
    assert result.model == DEFAULT_GEMINI_MODEL
    assert result.tokens == 80
    assert result.duration >= 0


def test_gemini_missing_key(monkeypatch):
    monkeypatch.delenv(
        "GEMINI_API_KEY",
        raising=False,
    )

    with pytest.raises(
        GeminiError,
        match="GEMINI_API_KEY",
    ):
        GeminiClient()


@pytest.mark.parametrize("status", [429, 503])
def test_gemini_http_error(monkeypatch, status):
    def fake_urlopen(request, timeout):
        raise HTTPError(
            request.full_url,
            status,
            "API error",
            {},
            None,
        )

    monkeypatch.setattr(
        gemini_client,
        "urlopen",
        fake_urlopen,
    )

    with pytest.raises(
        GeminiError,
        match=f"HTTP {status}",
    ):
        GeminiClient(
            api_key="test-key"
        ).chat("Systeme", "Prompt")


def test_gemini_unavailable(monkeypatch):
    def fake_urlopen(request, timeout):
        raise URLError("Connection refused")

    monkeypatch.setattr(
        gemini_client,
        "urlopen",
        fake_urlopen,
    )

    with pytest.raises(
        GeminiError,
        match="indisponible",
    ):
        GeminiClient(
            api_key="test-key"
        ).chat("Systeme", "Prompt")


def test_gemini_no_candidate(monkeypatch):
    mock_response(
        monkeypatch,
        {"candidates": []},
    )

    with pytest.raises(
        GeminiError,
        match="Aucun candidat",
    ):
        GeminiClient(
            api_key="test-key"
        ).chat("Systeme", "Prompt")


@pytest.mark.parametrize(
    "reason",
    ["MAX_TOKENS", "SAFETY"],
)
def test_gemini_incomplete(monkeypatch, reason):
    mock_response(
        monkeypatch,
        {
            "candidates": [
                {
                    "finishReason": reason,
                }
            ]
        },
    )

    with pytest.raises(
        GeminiError,
        match="incomplete ou bloquee",
    ):
        GeminiClient(
            api_key="test-key"
        ).chat("Systeme", "Prompt")


def test_gemini_empty_response(monkeypatch):
    mock_response(
        monkeypatch,
        {
            "candidates": [
                {
                    "finishReason": "STOP",
                    "content": {
                        "parts": [
                            {"text": ""}
                        ]
                    },
                }
            ]
        },
    )

    with pytest.raises(
        GeminiError,
        match="vide",
    ):
        GeminiClient(
            api_key="test-key"
        ).chat("Systeme", "Prompt")
