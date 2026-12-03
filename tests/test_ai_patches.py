
import pytest

from outils.ai_guardian.analyzer import patch_is_complete
from outils.ai_guardian.github_client import ChangedFile
from outils.ai_guardian.patches import (
    NO_NEWLINE,
    PatchSplitError,
    split_patch,
)


def make_file(patch, additions, deletions):
    return ChangedFile(
        filename="notes.py",
        status="modified",
        additions=additions,
        deletions=deletions,
        patch=patch,
    )


def test_patch_small():
    file = make_file(
        "@@ -1 +1 @@\n-old\n+new",
        additions=1,
        deletions=1,
    )

    fragments = split_patch(file)

    assert len(fragments) == 1
    assert fragments[0].filename == "notes.py"
    assert fragments[0].additions == 1
    assert fragments[0].deletions == 1
    assert patch_is_complete(fragments[0])


def test_patch_multiple_fragments():
    patch = (
        "@@ -10,4 +20,4 @@\n"
        " keep\n"
        "-old1\n"
        "+new1\n"
        "-old2\n"
        "+new2\n"
        " tail"
    )

    file = make_file(patch, 2, 2)

    fragments = split_patch(
        file,
        max_chars=36,
    )

    assert len(fragments) > 1

    assert all(
        len(fragment.patch) <= 36
        for fragment in fragments
    )

    assert all(
        patch_is_complete(fragment)
        for fragment in fragments
    )

    assert sum(
        fragment.additions
        for fragment in fragments
    ) == 2

    assert sum(
        fragment.deletions
        for fragment in fragments
    ) == 2

    reconstructed = [
        line
        for fragment in fragments
        for line in fragment.patch.split("\n")
        if not line.startswith("@@")
    ]

    assert reconstructed == patch.split("\n")[1:]


def test_patch_line_positions():
    file = make_file(
        "@@ -10 +20 @@\n-old\n+new",
        1,
        1,
    )

    fragments = split_patch(
        file,
        max_chars=23,
    )

    assert len(fragments) == 2

    assert fragments[0].patch == (
        "@@ -10,1 +19,0 @@\n-old"
    )

    assert fragments[1].patch == (
        "@@ -10,0 +20,1 @@\n+new"
    )


def test_patch_added_file():
    file = make_file(
        "@@ -0,0 +1,2 @@\n+first\n+second",
        2,
        0,
    )

    fragments = split_patch(
        file,
        max_chars=24,
    )

    assert len(fragments) == 2

    assert fragments[0].patch.startswith(
        "@@ -0,0 +1,1 @@"
    )

    assert fragments[1].patch.startswith(
        "@@ -0,0 +2,1 @@"
    )


def test_patch_multiple_hunks():
    file = make_file(
        "@@ -3 +3 @@\n-old\n+new\n"
        "@@ -15 +15 @@\n-abc\n+xyz",
        2,
        2,
    )

    fragments = split_patch(
        file,
        max_chars=30,
    )

    assert len(fragments) == 2
    assert fragments[0].patch.startswith("@@ -3,1")
    assert fragments[1].patch.startswith("@@ -15,1")


def test_patch_invalid_counters():
    file = make_file(
        "@@ -1 +1 @@\n-old\n+new",
        100,
        1,
    )

    with pytest.raises(
        PatchSplitError,
        match="Compteurs globaux",
    ):
        split_patch(file)


def test_patch_oversized_line():
    file = make_file(
        "@@ -0,0 +1 @@\n+" + "x" * 200,
        1,
        0,
    )

    with pytest.raises(
        PatchSplitError,
        match="Une ligne depasse",
    ):
        split_patch(file, max_chars=50)


def test_patch_no_newline_marker():
    patch = (
        "@@ -1 +1 @@\n"
        "-old\n"
        + NO_NEWLINE
        + "\n+new\n"
        + NO_NEWLINE
    )

    file = make_file(patch, 1, 1)

    fragments = split_patch(
        file,
        max_chars=55,
    )

    assert len(fragments) == 2

    assert fragments[0].patch.endswith(
        "-old\n" + NO_NEWLINE
    )

    assert fragments[1].patch.endswith(
        "+new\n" + NO_NEWLINE
    )


def test_patch_invalid_hunk():
    file = make_file(
        "@@ -1,10 +1,10 @@\n-old\n+new",
        1,
        1,
    )

    with pytest.raises(
        PatchSplitError,
        match="Compteurs du fragment original",
    ):
        split_patch(file)
