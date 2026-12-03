
"""Client d'inference locale pour AI Code Guardian."""

import json
import time
from dataclasses import dataclass
from urllib.error import URLError
from urllib.request import Request, urlopen

from .config import REVIEW_SCHEMA


class OllamaError(RuntimeError):
    """Erreur de communication ou d'inference avec Ollama."""


@dataclass(frozen=True)
class AIResponse:
    """Resultat d'une inference et metriques associees."""

    content: str
    model: str
    duration: float
    tokens: int
    tokens_per_second: float


class OllamaClient:
    """Client REST du moteur Ollama."""

    def __init__(
        self,
        model: str = "qwen2.5-coder:3b",
        timeout: int = 300,
    ):
        self.model = model
        self.timeout = timeout
        self.url = "http://127.0.0.1:11434/api/chat"

    def chat(self, system: str, prompt: str) -> AIResponse:
        """Envoie une requete au modele et valide sa reponse."""


        payload = {
            "model": self.model,
            "stream": False,
            "format": REVIEW_SCHEMA,
            "keep_alive": "20m",
            "messages": [
                {
                    "role": "system",
                    "content": system,
                },
                {
                    "role": "user",
                    "content": prompt,
                },
            ],
            "options": {
                "temperature": 0,
                "num_ctx": 8192,
                "num_predict": 1024,
                "seed": 42,
            },
        }


        request = Request(
            self.url,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            method="POST",
        )

        start = time.perf_counter()

        try:
            with urlopen(request, timeout=self.timeout) as response:
                result = json.load(response)

        except (URLError, TimeoutError) as error:
            raise OllamaError("Le moteur Ollama est indisponible.") from error

        except (json.JSONDecodeError, UnicodeDecodeError) as error:
            raise OllamaError("Reponse JSON invalide.") from error

        duration = time.perf_counter() - start

        if not isinstance(result, dict):
            raise OllamaError("Format de reponse inattendu.")

        if result.get("error"):
            raise OllamaError("Le modele a retourne une erreur.")

        message = result.get("message")

        if not isinstance(message, dict):
            raise OllamaError("Message du modele absent.")

        content = message.get("content", "")

        if not isinstance(content, str) or not content.strip():
            raise OllamaError("Reponse du modele vide.")

        if not result.get("done") or result.get("done_reason") == "length":
            raise OllamaError("Inference incomplete.")

        tokens = int(result.get("eval_count", 0))
        generation = result.get("eval_duration", 0) / 1e9

        return AIResponse(
            content=content.strip(),
            model=self.model,
            duration=duration,
            tokens=tokens,
            tokens_per_second=tokens / generation if generation > 0 else 0.0,
        )
