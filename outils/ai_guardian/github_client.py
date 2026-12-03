
"""Client GitHub REST pour AI Code Guardian."""

import json
import re
from dataclasses import dataclass
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


class GitHubError(RuntimeError):
    """Erreur de communication avec GitHub."""


@dataclass(frozen=True)
class ChangedFile:
    """Informations sur un fichier modifie."""

    filename: str
    status: str
    additions: int
    deletions: int
    patch: str | None


@dataclass(frozen=True)
class PullRequest:
    """Contexte complet d'une pull request."""

    number: int
    title: str
    base: str
    head: str
    base_sha: str
    head_sha: str
    files: tuple[ChangedFile, ...]

    @property
    def additions(self) -> int:
        return sum(file.additions for file in self.files)

    @property
    def deletions(self) -> int:
        return sum(file.deletions for file in self.files)


class GitHubClient:
    """Client REST GitHub en lecture seule."""

    def __init__(
        self,
        repository: str,
        token: str,
        timeout: int = 30,
    ):
        if not re.fullmatch(r"[a-zA-Z0-9_.-]+/[a-zA-Z0-9_.-]+", repository):
            raise GitHubError("Nom de depot invalide.")

        if not token.strip():
            raise GitHubError("Jeton GitHub absent.")

        self.repository = repository
        self.token = token
        self.timeout = timeout
        self.base_url = f"https://api.github.com/repos/{repository}"

    def _get(self, path: str):
        """Recupere une ressource JSON de GitHub."""

        request = Request(
            self.base_url + path,
            headers={
                "Authorization": f"Bearer {self.token}",
                "Accept": "application/vnd.github+json",
                "User-Agent": "AI-Code-Guardian",
            },
            method="GET",
        )

        try:
            with urlopen(request, timeout=self.timeout) as response:
                return json.load(response)

        except HTTPError as error:
            raise GitHubError(
                f"Erreur HTTP GitHub : {error.code}"
            ) from error

        except (URLError, TimeoutError) as error:
            raise GitHubError("API GitHub indisponible.") from error

        except (json.JSONDecodeError, UnicodeDecodeError) as error:
            raise GitHubError("Reponse JSON GitHub invalide.") from error

    def get_pull_request(self, number: int) -> PullRequest:
        """Recupere les metadonnees et les fichiers modifies."""

        if number <= 0:
            raise GitHubError("Numero de PR invalide.")

        path = f"/pulls/{number}"
        metadata = self._get(path)
        expected = metadata["changed_files"]

        if expected > 3000:
            raise GitHubError("Limite GitHub de 3000 fichiers depassee.")

        files = []
        seen = set()

        # Recuperation de toutes les pages necessaires.
        for page in range(1, (expected + 99) // 100 + 1):
            batch = self._get(
                f"{path}/files?per_page=100&page={page}"
            )

            if not isinstance(batch, list):
                raise GitHubError("Liste de fichiers invalide.")

            for item in batch:
                filename = item["filename"]

                if filename in seen:
                    raise GitHubError("Fichier duplique dans la pagination.")

                seen.add(filename)

                files.append(
                    ChangedFile(
                        filename=filename,
                        status=item["status"],
                        additions=item["additions"],
                        deletions=item["deletions"],
                        patch=item.get("patch"),
                    )
                )

        if len(files) != expected:
            raise GitHubError("Recuperation incomplete des fichiers.")

        # Verifier que la PR n'a pas change pendant la collecte.
        latest = self._get(path)

        if (
            latest["head"]["sha"] != metadata["head"]["sha"]
            or latest["base"]["sha"] != metadata["base"]["sha"]
            or latest["changed_files"] != expected
        ):
            raise GitHubError("La pull request a change pendant la collecte.")

        return PullRequest(
            number=number,
            title=metadata["title"],
            base=metadata["base"]["ref"],
            head=metadata["head"]["ref"],
            base_sha=metadata["base"]["sha"],
            head_sha=metadata["head"]["sha"],
            files=tuple(files),
        )
