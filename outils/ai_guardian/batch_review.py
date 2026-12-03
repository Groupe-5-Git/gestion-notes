
"""Analyse par lots et consolidation des resultats."""

from collections import Counter
from dataclasses import replace
from time import monotonic

from .analyzer import (
    AnalysisContext,
    AnalysisError,
    AnalysisResult,
    BatchPlan,
    SkippedFile,
    build_context,
    build_context_batches,
    patch_is_complete,
)
from .config import MAX_CONTEXT_CHARS, MAX_PATCH_CHARS, RISK_LEVELS, SYSTEM_PROMPT
from .gemini_client import GeminiClient, GeminiError
from .github_client import PullRequest
from .ollama_client import AIResponse, OllamaClient, OllamaError
from .patches import PatchSplitError, split_patch
from .security import (
    RejectedFinding,
    ValidatedReview,
    ValidationError,
    calculate_risk,
    validate_analysis,
)

MAX_BATCHES = 6
MAX_REVIEW_SECONDS = 900


def prepare_batches(
    pr: PullRequest,
    max_chars: int = MAX_CONTEXT_CHARS,
) -> BatchPlan:
    """Prepare les fragments et les repartit sans doublon par lot."""

    groups = []
    skipped = []

    for file in pr.files:
        if not file.patch or not file.patch.strip():
            skipped.append(
                SkippedFile(file.filename, "Patch indisponible")
            )
            continue

        if not patch_is_complete(file):
            skipped.append(
                SkippedFile(
                    file.filename,
                    "Patch potentiellement incomplet",
                )
            )
            continue

        try:
            if len(file.patch) > MAX_PATCH_CHARS:
                fragments = split_patch(file)
            else:
                fragments = (file,)

        except PatchSplitError as error:
            skipped.append(
                SkippedFile(file.filename, str(error))
            )
            continue

        # Chaque fragment doit tenir dans un contexte individuel.
        fits = all(
            build_context(
                replace(pr, files=(fragment,)),
                max_chars=max_chars,
                allow_empty=True,
            ).analyzed_files
            for fragment in fragments
        )

        if not fits:
            skipped.append(
                SkippedFile(
                    file.filename,
                    "Fragment trop volumineux pour le contexte",
                )
            )
            continue

        groups.append(fragments)

    if not groups:
        raise AnalysisError(
            "Aucun fichier analysable dans cette PR."
        )

    contexts = []

    # Une vague ne contient jamais plusieurs fragments
    # portant le meme nom de fichier.
    waves = max(len(group) for group in groups)

    for index in range(waves):
        files = tuple(
            group[index]
            for group in groups
            if index < len(group)
        )

        plan = build_context_batches(
            replace(pr, files=files),
            max_chars=max_chars,
        )

        contexts.extend(plan.contexts)
        skipped.extend(plan.skipped_files)

    return BatchPlan(
        contexts=tuple(contexts),
        skipped_files=tuple(skipped),
    )


def aggregate_metrics(
    responses: list[AIResponse],
) -> AIResponse:
    """Consolide les mesures des appels Ollama termines."""

    tokens = sum(
        response.tokens
        for response in responses
    )

    duration = sum(
        response.duration
        for response in responses
    )

    valid_rates = all(
        response.tokens == 0
        or response.tokens_per_second > 0
        for response in responses
    )

    generation_time = sum(
        response.tokens / response.tokens_per_second
        for response in responses
        if response.tokens_per_second > 0
    )

    speed = (
        tokens / generation_time
        if generation_time > 0 and valid_rates
        else 0.0
    )

    models = ", ".join(
        dict.fromkeys(
            response.model
            for response in responses
        )
    )

    return AIResponse(
        content="",
        model=models,
        duration=duration,
        tokens=tokens,
        tokens_per_second=speed,
    )


def run_batched_review(
    pr: PullRequest,
    client: OllamaClient | GeminiClient,
    max_batches: int = MAX_BATCHES,
    max_seconds: float = MAX_REVIEW_SECONDS,
) -> tuple[AnalysisResult, ValidatedReview]:
    """Execute les lots et consolide les analyses validees."""

    if max_batches <= 0:
        raise AnalysisError(
            "Nombre maximal de lots invalide."
        )

    if max_seconds <= 0:
        raise AnalysisError(
            "Budget temporel invalide."
        )

    started = monotonic()
    plan = prepare_batches(pr)

    expected = Counter(
        filename
        for context in plan.contexts
        for filename in context.analyzed_files
    )

    completed = Counter()

    failed = {
        file.filename: file.reason
        for file in plan.skipped_files
    }

    responses = []
    findings = []
    rejected = []
    missing_tests = []
    summaries = []
    model_risks = []

    observation_offset = 0
    successful_batches = 0

    for index, context in enumerate(
        plan.contexts, start=1
    ):
        if index > max_batches:
            for filename in context.analyzed_files:
                failed.setdefault(
                    filename,
                    "Limite du nombre de lots atteinte",
                )
            continue

        if monotonic() - started >= max_seconds:
            for filename in context.analyzed_files:
                failed.setdefault(
                    filename,
                    "Budget temporel atteint",
                )

            print(
                f"Lot {index} : budget temporel atteint"
            )
            continue

        print(
            f"Analyse du lot {index}/{len(plan.contexts)} "
            f"({len(context.analyzed_files)} fichiers)"
        )

        try:
            response = client.chat(
                system=SYSTEM_PROMPT,
                prompt=context.prompt,
            )

            responses.append(response)

            result = AnalysisResult(
                response=response,
                context=context,
            )

            review = validate_analysis(result)

        except (OllamaError, GeminiError):
            for filename in context.analyzed_files:
                failed.setdefault(
                    filename,
                    "Echec de l'inference du modele",
                )

            print(f"Lot {index} : inference en echec")
            continue

        except ValidationError:
            for filename in context.analyzed_files:
                failed.setdefault(
                    filename,
                    "Reponse du modele invalide",
                )

            print(f"Lot {index} : reponse invalide")
            continue

        successful_batches += 1
        completed.update(context.analyzed_files)

        summaries.append(
            f"Lot {index} : {review.summary}"
        )

        model_risks.append(
            review.model_risk_level
        )

        for finding in review.findings:
            if finding not in findings:
                findings.append(finding)

        for item in review.rejected_findings:
            rejected.append(
                RejectedFinding(
                    index=observation_offset + item.index,
                    reason=f"Lot {index} : {item.reason}",
                )
            )

        observation_offset += (
            len(review.findings)
            + len(review.rejected_findings)
        )

        for test in review.missing_tests:
            if test not in missing_tests:
                missing_tests.append(test)

        print(
            f"Lot {index} : "
            f"{len(review.findings)} retenues, "
            f"{len(review.rejected_findings)} rejetees"
        )

    if successful_batches == 0:
        raise AnalysisError(
            "Aucun lot analyse avec succes."
        )

    analyzed_files = []
    skipped_files = []

    # La couverture est calculee sur les fichiers originaux,
    # et non sur le nombre de fragments.
    for file in pr.files:
        filename = file.filename

        if (
            expected[filename] > 0
            and completed[filename] == expected[filename]
            and filename not in failed
        ):
            analyzed_files.append(filename)

        else:
            reason = failed.get(
                filename,
                "Analyse incomplete",
            )

            if expected[filename] > 0:
                reason = (
                    f"{completed[filename]}/"
                    f"{expected[filename]} fragments traites : "
                    f"{reason}"
                )

            skipped_files.append(
                SkippedFile(filename, reason)
            )

    consolidated_review = ValidatedReview(
        summary="\n".join(summaries),
        risk_level=calculate_risk(findings),
        model_risk_level=max(
            model_risks,
            key=RISK_LEVELS.index,
        ),
        findings=tuple(findings),
        rejected_findings=tuple(rejected),
        missing_tests=tuple(missing_tests),
        complete=(
            not skipped_files
            and not rejected
        ),
    )

    # Cet objet consolide sert uniquement au reporting.
    # Chaque reponse a deja ete validee dans son contexte.
    consolidated_result = AnalysisResult(
        response=aggregate_metrics(responses),
        context=AnalysisContext(
            prompt="",
            analyzed_files=tuple(analyzed_files),
            skipped_files=tuple(skipped_files),
        ),
    )

    print(
        f"Lots termines : "
        f"{successful_batches}/{len(plan.contexts)}"
    )

    print(
        f"Fichiers entierement traites : "
        f"{len(analyzed_files)}/{len(pr.files)}"
    )

    return consolidated_result, consolidated_review
