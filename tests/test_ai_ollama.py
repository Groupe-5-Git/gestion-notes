
import io
import json
from urllib.error import URLError

import pytest

from outils.ai_guardian import ollama_client
from outils.ai_guardian.ollama_client import OllamaClient, OllamaError


def mock_response(monkeypatch, payload):
    """Simule une reponse HTTP du moteur Ollama."""

    def fake_urlopen(request, timeout):
        body = json.loads(request.data)

        assert body["format"] == ollama_client.REVIEW_SCHEMA
        assert body["format"]["type"] == "object"
        assert body["format"]["additionalProperties"] is False
        assert body["format"]["properties"]["findings"]["maxItems"] == 2
        assert body["stream"] is False
        assert body["options"]["num_predict"] == 1024
        assert body["options"]["temperature"] == 0
        assert body["options"]["seed"] == 42

        return io.BytesIO(
            json.dumps(payload).encode("utf-8")
        )

    monkeypatch.setattr(
        ollama_client,
        "urlopen",
        fake_urlopen,
    )


def test_ollama_inference_success(monkeypatch):
    mock_response(
        monkeypatch,
        {
            "done": True,
            "message": {"content": "Risque de division par zero."},
            "eval_count": 100,
            "eval_duration": 5_000_000_000,
        },
    )

    result = OllamaClient().chat("Systeme", "Analyse du code")

    assert result.content == "Risque de division par zero."
    assert result.model == "qwen2.5-coder:3b"
    assert result.tokens == 100
    assert result.tokens_per_second == 20
    assert result.duration >= 0


def test_ollama_empty_response(monkeypatch):
    mock_response(
        monkeypatch,
        {
            "done": True,
            "message": {"content": ""},
        },
    )

    with pytest.raises(OllamaError, match="vide"):
        OllamaClient().chat("Systeme", "Analyse du code")


def test_ollama_incomplete_response(monkeypatch):
    mock_response(
        monkeypatch,
        {
            "done": False,
            "message": {"content": "Analyse incomplete"},
        },
    )

    with pytest.raises(OllamaError, match="incomplete"):
        OllamaClient().chat("Systeme", "Analyse du code")


def test_ollama_invalid_json(monkeypatch):
    def fake_urlopen(request, timeout):
        return io.BytesIO(b"OK")

    monkeypatch.setattr(ollama_client, "urlopen", fake_urlopen)

    with pytest.raises(OllamaError, match="JSON invalide"):
        OllamaClient().chat("Systeme", "Analyse du code")


def test_ollama_unavailable(monkeypatch):
    def fake_urlopen(request, timeout):
        raise URLError("Connection refused")

    monkeypatch.setattr(ollama_client, "urlopen", fake_urlopen)

    with pytest.raises(OllamaError, match="indisponible"):
        OllamaClient().chat("Systeme", "Analyse du code")
