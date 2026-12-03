
"""Client REST Gemini pour AI Code Guardian."""

import json
import os
import re
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from .config import REVIEW_SCHEMA
from .ollama_client import AIResponse

DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"


class GeminiError(RuntimeError):
    """Erreur de communication ou d'inference Gemini."""


def schema_for_gemini(value):
    """Adapte le schema commun aux contraintes Gemini."""

    if isinstance(value, dict):
        return {
            key: schema_for_gemini(item)
            for key, item in value.items()
            if key not in {"minLength", "maxLength"}
        }

    if isinstance(value, list):
        return [
            schema_for_gemini(item)
            for item in value
        ]

    return value


class GeminiClient:
    """Client REST compatible avec AIAnalyzer."""

    def __init__(
        self,
        model: str = DEFAULT_GEMINI_MODEL,
        timeout: int = 60,
        api_key: str | None = None,
    ):
        self.model = model
        self.timeout = timeout

        self.api_key = (
            api_key or os.environ.get("GEMINI_API_KEY", "")
        ).strip()

        if not self.api_key:
            raise GeminiError(
                "Variable GEMINI_API_KEY manquante."
            )

        if not re.fullmatch(
            r"gemini-[a-z0-9.-]+",
            self.model,
        ):
            raise GeminiError("Nom de modele invalide.")

        self.url = (
            "https://generativelanguage.googleapis.com"
            f"/v1beta/models/{self.model}:generateContent"
        )

    def chat(self, system: str, prompt: str) -> AIResponse:
        """Execute une inference structuree avec Gemini."""

        payload = {
            "systemInstruction": {
                "parts": [
                    {"text": system}
                ]
            },
            "contents": [
                {
                    "role": "user",
                    "parts": [
                        {"text": prompt}
                    ],
                }
            ],
            "generationConfig": {
                "candidateCount": 1,
                "maxOutputTokens": 2048,
                "thinkingConfig": {
                    "thinkingLevel": "LOW",
                },
                "responseMimeType": "application/json",
                "responseJsonSchema": schema_for_gemini(
                    REVIEW_SCHEMA
                ),
            },
        }

        request = Request(
            self.url,
            data=json.dumps(
                payload,
                ensure_ascii=False,
            ).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json",
                "x-goog-api-key": self.api_key,
            },
            method="POST",
        )

        started = time.perf_counter()

        try:
            with urlopen(
                request,
                timeout=self.timeout,
            ) as response:
                result = json.load(response)

        except HTTPError as error:
            raise GeminiError(
                f"Erreur Gemini HTTP {error.code}."
            ) from None

        except (URLError, TimeoutError):
            raise GeminiError(
                "API Gemini indisponible ou timeout."
            ) from None

        except (json.JSONDecodeError, UnicodeDecodeError):
            raise GeminiError(
                "Reponse HTTP JSON invalide."
            ) from None

        duration = time.perf_counter() - started

        if not isinstance(result, dict):
            raise GeminiError("Reponse Gemini invalide.")

        candidates = result.get("candidates")

        if not isinstance(candidates, list) or not candidates:
            raise GeminiError(
                "Aucun candidat retourne par Gemini."
            )

        candidate = candidates[0]

        if not isinstance(candidate, dict):
            raise GeminiError("Candidat Gemini invalide.")

        if candidate.get("finishReason") != "STOP":
            raise GeminiError(
                "Inference Gemini incomplete ou bloquee."
            )

        message = candidate.get("content")

        if not isinstance(message, dict):
            raise GeminiError("Contenu Gemini absent.")

        parts = message.get("parts")

        if not isinstance(parts, list):
            raise GeminiError("Contenu Gemini invalide.")

        content = "".join(
            part["text"]
            for part in parts
            if isinstance(part, dict)
            and not part.get("thought", False)
            and isinstance(part.get("text"), str)
        ).strip()

        if not content:
            raise GeminiError("Reponse Gemini vide.")

        usage = result.get("usageMetadata", {})

        tokens = (
            usage.get("candidatesTokenCount", 0)
            if isinstance(usage, dict)
            else 0
        )

        if type(tokens) is not int or tokens < 0:
            raise GeminiError(
                "Metriques Gemini invalides."
            )

        version = result.get("modelVersion")

        return AIResponse(
            content=content,
            model=(
                version
                if isinstance(version, str) and version
                else self.model
            ),
            duration=duration,
            tokens=tokens,
            tokens_per_second=0.0,
        )
