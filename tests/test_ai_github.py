
from urllib.error import URLError

import pytest

from outils.ai_guardian import github_client
from outils.ai_guardian.github_client import GitHubClient, GitHubError


def make_metadata(count):
    return {
        "title": "Correction des notes invalides",
        "changed_files": count,
        "base": {
            "ref": "develop",
            "sha": "abc123",
        },
        "head": {
            "ref": "feature/test",
            "sha": "def456",
        },
    }


def make_file(index):
    return {
        "filename": f"file_{index}.py",
        "status": "modified",
        "additions": 5,
        "deletions": 2,
        "patch": "@@ -1 +1 @@\n-old\n+new",
    }


def test_github_pull_request(monkeypatch):
    client = GitHubClient("owner/repo", "fake-token")

    def fake_get(path):
        if "/files?" in path:
            return [make_file(1), make_file(2)]
        return make_metadata(2)

    monkeypatch.setattr(client, "_get", fake_get)

    result = client.get_pull_request(44)

    assert result.number == 44
    assert result.base == "develop"
    assert result.head_sha == "def456"
    assert len(result.files) == 2
    assert result.additions == 10
    assert result.deletions == 4


def test_github_pagination(monkeypatch):
    client = GitHubClient("owner/repo", "fake-token")
    calls = []

    def fake_get(path):
        calls.append(path)

        if path.endswith("&page=1"):
            return [make_file(i) for i in range(100)]

        if path.endswith("&page=2"):
            return [make_file(100)]

        return make_metadata(101)

    monkeypatch.setattr(client, "_get", fake_get)

    result = client.get_pull_request(44)

    assert len(result.files) == 101
    assert len({file.filename for file in result.files}) == 101
    assert "/pulls/44/files?per_page=100&page=1" in calls
    assert "/pulls/44/files?per_page=100&page=2" in calls


def test_github_missing_patch(monkeypatch):
    client = GitHubClient("owner/repo", "fake-token")
    file = make_file(1)
    del file["patch"]

    def fake_get(path):
        if "/files?" in path:
            return [file]
        return make_metadata(1)

    monkeypatch.setattr(client, "_get", fake_get)

    result = client.get_pull_request(44)

    assert result.files[0].patch is None


def test_github_incomplete_files(monkeypatch):
    client = GitHubClient("owner/repo", "fake-token")

    def fake_get(path):
        if "/files?" in path:
            return [make_file(1)]
        return make_metadata(2)

    monkeypatch.setattr(client, "_get", fake_get)

    with pytest.raises(GitHubError, match="incomplete"):
        client.get_pull_request(44)


def test_github_changed_pr(monkeypatch):
    client = GitHubClient("owner/repo", "fake-token")
    before = make_metadata(1)
    after = make_metadata(1)
    after["head"]["sha"] = "new-sha"

    responses = iter([before, [make_file(1)], after])

    monkeypatch.setattr(client, "_get", lambda path: next(responses))

    with pytest.raises(GitHubError, match="a change"):
        client.get_pull_request(44)


def test_github_unavailable(monkeypatch):
    def fake_urlopen(request, timeout):
        raise URLError("Connection refused")

    monkeypatch.setattr(github_client, "urlopen", fake_urlopen)

    client = GitHubClient("owner/repo", "fake-token")

    with pytest.raises(GitHubError, match="indisponible"):
        client.get_pull_request(44)


def test_github_invalid_repository():
    with pytest.raises(GitHubError, match="depot invalide"):
        GitHubClient("invalid-repository", "fake-token")


def test_github_missing_token():
    with pytest.raises(GitHubError, match="Jeton GitHub absent"):
        GitHubClient("owner/repo", "")

def test_github_duplicate_files(monkeypatch):
    client = GitHubClient("owner/repo", "fake-token")

    def fake_get(path):
        if "/files?" in path:
            return [make_file(1), make_file(1)]

        return make_metadata(2)

    monkeypatch.setattr(client, "_get", fake_get)

    with pytest.raises(GitHubError, match="duplique"):
        client.get_pull_request(44)
