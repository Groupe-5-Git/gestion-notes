
"""Decoupage des patches Git volumineux en fragments valides."""

import re
from dataclasses import replace

from .config import MAX_PATCH_CHARS
from .github_client import ChangedFile

HUNK_HEADER = re.compile(
    r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@.*$"
)

NO_NEWLINE = "\\ No newline at end of file"


class PatchSplitError(RuntimeError):
    """Patch impossible a decouper sans perte de donnees."""


def count_changes(lines):
    """Compte les lignes ajoutees et supprimees."""

    additions = sum(line.startswith("+") for line in lines)
    deletions = sum(line.startswith("-") for line in lines)

    return additions, deletions


def count_positions(lines):
    """Compte les lignes avant et apres modification."""

    old_count = sum(
        line.startswith((" ", "-"))
        for line in lines
    )

    new_count = sum(
        line.startswith((" ", "+"))
        for line in lines
    )

    return old_count, new_count


def parse_hunks(patch: str) -> list:
    """Identifie les sections du diff et leurs lignes."""

    hunks = []
    header = None
    units = []

    lines = patch.split("\n")

    if lines[-1] == "":
        lines.pop()

    for line in lines:
        if line.startswith("@@"):
            if header is not None:
                hunks.append((header, units))

            header = HUNK_HEADER.fullmatch(line)

            if header is None:
                raise PatchSplitError(
                    "En-tete de diff invalide."
                )

            units = []

        elif header is None:
            raise PatchSplitError(
                "Ligne presente avant un en-tete de diff."
            )

        elif line == NO_NEWLINE:
            if not units or units[-1].endswith(
                "\n" + NO_NEWLINE
            ):
                raise PatchSplitError(
                    "Marqueur de fin de ligne invalide."
                )

            units[-1] += "\n" + line

        elif line.startswith((" ", "+", "-")):
            units.append(line)

        else:
            raise PatchSplitError(
                "Ligne de diff invalide."
            )

    if header is not None:
        hunks.append((header, units))

    if not hunks:
        raise PatchSplitError("Aucun fragment de diff.")

    return hunks


def render_fragment(
    old_position: int,
    new_position: int,
    lines: list[str],
) -> str:
    """Reconstruit un fragment avec des compteurs exacts."""

    old_count, new_count = count_positions(lines)

    old_start = (
        old_position if old_count else old_position - 1
    )

    new_start = (
        new_position if new_count else new_position - 1
    )

    header = (
        f"@@ -{old_start},{old_count} "
        f"+{new_start},{new_count} @@"
    )

    return header + "\n" + "\n".join(lines)


def split_patch(
    file: ChangedFile,
    max_chars: int = MAX_PATCH_CHARS,
) -> tuple[ChangedFile, ...]:
    """Decoupe un patch sans couper ses lignes de code."""

    if not file.patch or max_chars <= 0:
        raise PatchSplitError(
            "Patch ou limite de taille invalide."
        )

    hunks = parse_hunks(file.patch)

    fragments = []
    total_additions = 0
    total_deletions = 0

    for header, units in hunks:
        old_start = int(header.group(1))
        old_count = int(header.group(2) or "1")
        new_start = int(header.group(3))
        new_count = int(header.group(4) or "1")

        actual_old, actual_new = count_positions(units)

        if (actual_old, actual_new) != (
            old_count, new_count
        ):
            raise PatchSplitError(
                "Compteurs du fragment original invalides."
            )

        additions, deletions = count_changes(units)

        total_additions += additions
        total_deletions += deletions

        old_position = old_start + (old_count == 0)
        new_position = new_start + (new_count == 0)

        current = []

        def save_fragment(old_pos, new_pos, fragment_lines):
            patch = render_fragment(
                old_pos,
                new_pos,
                fragment_lines,
            )

            added, deleted = count_changes(fragment_lines)

            fragments.append(
                replace(
                    file,
                    additions=added,
                    deletions=deleted,
                    patch=patch,
                )
            )

        for unit in units:
            candidate = [*current, unit]

            rendered = render_fragment(
                old_position,
                new_position,
                candidate,
            )

            if len(rendered) <= max_chars:
                current.append(unit)
                continue

            if current:
                save_fragment(old_position, new_position, current)

                consumed_old, consumed_new = (
                    count_positions(current)
                )

                old_position += consumed_old
                new_position += consumed_new

                current = []

            single = render_fragment(
                old_position,
                new_position,
                [unit],
            )

            if len(single) > max_chars:
                raise PatchSplitError(
                    "Une ligne depasse la taille maximale."
                )

            current.append(unit)

        if current:
            save_fragment(old_position, new_position, current)

    if (
        total_additions != file.additions
        or total_deletions != file.deletions
    ):
        raise PatchSplitError(
            "Compteurs globaux du patch invalides."
        )

    if not fragments:
        raise PatchSplitError(
            "Aucun fragment exploitable."
        )

    return tuple(fragments)
