
"""Preparation du contexte et analyse intelligente des pull requests."""

import json
from dataclasses import dataclass, replace

from .config import MAX_CONTEXT_CHARS, MAX_PATCH_CHARS, SYSTEM_PROMPT
from .gemini_client import GeminiClient
from .github_client import ChangedFile, PullRequest
from .ollama_client import AIResponse, OllamaClient


class AnalysisError(RuntimeError):
    """Erreur de preparation ou d'analyse."""


@dataclass(frozen=True)
class SkippedFile:
    """Fichier exclu de l'analyse et justification."""

    filename: str
    reason: str


@dataclass(frozen=True)
class AnalysisContext:
    """Contexte transmis au modele."""

    prompt: str
    analyzed_files: tuple[str, ...]
    skipped_files: tuple[SkippedFile, ...]


@dataclass(frozen=True)
class AnalysisResult:
    """Resultat brut de l'analyse intelligente."""

    response: AIResponse
    context: AnalysisContext


def serialize(data: dict) -> str:
    """Serialise les donnees non fiables en JSON."""

    return json.dumps(
        data,
        ensure_ascii=False,
        separators=(",", ":"),
    )


def patch_is_complete(file: ChangedFile) -> bool:
    """Compare le patch aux compteurs de modifications GitHub."""

    if not file.patch:
        return False

    lines = file.patch.split("\n")

    additions = sum(line.startswith("+") for line in lines)
    deletions = sum(line.startswith("-") for line in lines)

    return (
        additions == file.additions
        and deletions == file.deletions
    )


def build_context(
    pr: PullRequest,
    max_chars: int = MAX_CONTEXT_CHARS,
    *,
    allow_empty: bool = False,
) -> AnalysisContext:
    """Construit un contexte limite et trace les fichiers exclus."""

    data = {
        "number": pr.number,
        "title": pr.title[:200],
        "base": pr.base,
        "head": pr.head,
        "files": [],
    }

    analyzed = []
    skipped = []

    for file in pr.files:
        if not file.patch or not file.patch.strip():
            skipped.append(
                SkippedFile(file.filename, "Patch indisponible")
            )
            continue

        if len(file.patch) > MAX_PATCH_CHARS:
            skipped.append(
                SkippedFile(file.filename, "Patch trop volumineux")
            )
            continue

        if not patch_is_complete(file):
            skipped.append(
                SkippedFile(file.filename, "Patch potentiellement incomplet")
            )
            continue

        entry = {
            "filename": file.filename,
            "status": file.status,
            "additions": file.additions,
            "deletions": file.deletions,
            "patch": file.patch,
        }

        candidate = {
            **data,
            "files": [*data["files"], entry],
        }

        if len(serialize(candidate)) > max_chars:
            skipped.append(
                SkippedFile(file.filename, "Limite du contexte atteinte")
            )
            continue

        data["files"].append(entry)
        analyzed.append(file.filename)

    if not analyzed and not allow_empty:
        raise AnalysisError("Aucun fichier analysable dans cette PR.")

    return AnalysisContext(
        prompt=serialize(data),
        analyzed_files=tuple(analyzed),
        skipped_files=tuple(skipped),
    )


class AIAnalyzer:
    """Orchestre l'analyse semantique d'une pull request."""

    def __init__(self, client: OllamaClient | GeminiClient):
        self.client = client

    def analyze(self, pr: PullRequest) -> AnalysisResult:
        """Prepare les donnees et interroge le modele."""

        context = build_context(pr)

        response = self.client.chat(
            system=SYSTEM_PROMPT,
            prompt=context.prompt,
        )

        return AnalysisResult(
            response=response,
            context=context,
        )



@dataclass(frozen=True)
class BatchPlan:
    """Plan d'analyse organise en plusieurs lots."""

    contexts: tuple[AnalysisContext, ...]
    skipped_files: tuple[SkippedFile, ...]


def build_context_batches(
    pr: PullRequest,
    max_chars: int = MAX_CONTEXT_CHARS,
) -> BatchPlan:
    """Repartit les fichiers analysables dans plusieurs contextes."""

    remaining = list(pr.files)
    contexts = []
    skipped = []

    while remaining:
        partial_pr = replace(
            pr,
            files=tuple(remaining),
        )

        context = build_context(
            partial_pr,
            max_chars=max_chars,
            allow_empty=True,
        )

        if not context.analyzed_files:
            skipped.extend(context.skipped_files)
            break

        contexts.append(
            replace(context, skipped_files=())
        )

        deferred = set()

        for file in context.skipped_files:
            if file.reason == "Limite du contexte atteinte":
                deferred.add(file.filename)
            else:
                skipped.append(file)

        remaining = [
            file
            for file in remaining
            if file.filename in deferred
        ]

    if not contexts:
        raise AnalysisError(
            "Aucun fichier analysable dans cette PR."
        )

    return BatchPlan(
        contexts=tuple(contexts),
        skipped_files=tuple(skipped),
    )
