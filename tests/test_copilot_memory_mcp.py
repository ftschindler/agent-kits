"""Tests for the copilot-memory MCP server and CLI, with the network replaced.

The endpoint is undocumented, so what is worth pinning is our side of it: which
account's token is used, which URL is asked, how the answer is filtered, and
that a changed endpoint says so instead of looking like an empty memory.
"""

from __future__ import annotations

import asyncio
import importlib.util
import io
import json
import subprocess
import sys
import urllib.error

import pytest
from kit_layout import REPO_ROOT
from mcp.client.stdio import stdio_client

from mcp import ClientSession, StdioServerParameters

pytestmark = pytest.mark.scripts

SCRIPT = REPO_ROOT / "mcp" / "copilot-memory" / "copilot-memory.py"
_spec = importlib.util.spec_from_file_location("copilot_memory", SCRIPT)
assert _spec is not None and _spec.loader is not None
memory = importlib.util.module_from_spec(_spec)
# A dataclass looks its module up by name while it is being defined.
sys.modules[_spec.name] = memory
_spec.loader.exec_module(memory)

USER_URL = "https://api.github.com/copilot_internal/user"
API = "https://api.enterprise.githubcopilot.com"
PAYLOAD = {
    "userMemories": [
        {"id": "u1", "subject": "testing", "fact": "Run focused tests first.", "reason": "Stated.", "citations": []},
        {"id": "u2", "subject": "style", "fact": "Prefer British spelling.", "reason": "Stated.", "citations": []},
    ],
    "repositoryMemories": [
        {"id": "r1", "subject": "build", "fact": "Run make check before pushing.", "reason": "CI.", "citations": []},
    ],
}


@pytest.fixture
def no_tokens(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in memory.TOKEN_VARIABLES:
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def requests(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, dict[str, str]]]:
    """Answer the two URLs the client asks, and record what it asked."""
    seen: list[tuple[str, dict[str, str]]] = []

    def fake_urlopen(request, timeout: float):
        seen.append((request.full_url, dict(request.header_items())))
        if request.full_url == USER_URL:
            body = {"endpoints": {"api": API}}
        elif request.full_url.startswith(f"{API}{memory.MEMORY_PATH}/memories"):
            body = PAYLOAD if "repo=" in request.full_url else {"userMemories": PAYLOAD["userMemories"]}
        else:
            raise AssertionError(f"unexpected request to {request.full_url}")
        return io.BytesIO(json.dumps(body).encode())

    monkeypatch.setattr(memory.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setenv("GH_TOKEN", "gho_env")
    return seen


def test_a_named_gh_user_wins_over_the_environment(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("GH_TOKEN", "gho_env")
    calls = []

    def fake_run(command, **kwargs):
        calls.append((command, kwargs["env"]))
        return subprocess.CompletedProcess(command, 0, stdout="gho_named\n", stderr="")

    monkeypatch.setattr(memory.subprocess, "run", fake_run)
    token = memory.resolve_token(memory.Settings(user="someone"))
    assert token == "gho_named"
    command, environment = calls[0]
    assert command[-2:] == ["--user", "someone"]
    # Left in, gh would hand back GH_TOKEN instead of the account asked for.
    assert "GH_TOKEN" not in environment


def test_without_a_user_the_environment_token_is_used_in_copilot_cli_order(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("GITHUB_TOKEN", "gho_third")
    monkeypatch.setenv("COPILOT_GITHUB_TOKEN", "gho_first")
    assert memory.resolve_token(memory.Settings()) == "gho_first"


def test_a_failing_gh_is_reported_with_its_reason(monkeypatch: pytest.MonkeyPatch, no_tokens: None):
    monkeypatch.setattr(
        memory.subprocess,
        "run",
        lambda command, **kwargs: subprocess.CompletedProcess(command, 1, stdout="", stderr="no account"),
    )
    with pytest.raises(memory.CopilotMemoryError, match="no account"):
        memory.resolve_token(memory.Settings(user="nobody"))


def test_the_copilot_api_host_is_the_one_github_assigns(requests):
    memory.Client(memory.Settings()).memories()
    assert [url for url, _ in requests] == [USER_URL, f"{API}{memory.MEMORY_PATH}/memories"]
    headers = requests[1][1]
    assert headers["Authorization"] == "Bearer gho_env"
    assert headers["Copilot-integration-id"] == memory.INTEGRATION_ID


@pytest.mark.parametrize(
    ("scope", "ids"),
    [("all", ["u1", "u2", "r1"]), ("user", ["u1", "u2"]), ("repository", ["r1"])],
)
def test_scope_picks_user_preferences_repository_facts_or_both(requests, scope: str, ids: list[str]):
    found = memory.Client(memory.Settings()).memories("octo/repo", scope)
    assert [m["id"] for m in found] == ids
    assert requests[-1][0].endswith("/memories?repo=octo%2Frepo")


def test_search_needs_every_word_and_ignores_case():
    found = memory.search([memory.simplify(m, "user") for m in PAYLOAD["userMemories"]], "TESTS focused")
    assert [m["id"] for m in found] == ["u1"]
    assert memory.search([memory.simplify(m, "user") for m in PAYLOAD["userMemories"]], "focused british") == []


def test_a_moved_endpoint_says_so_rather_than_returning_nothing(monkeypatch: pytest.MonkeyPatch, requests):
    def gone(request, timeout: float):
        raise urllib.error.HTTPError(request.full_url, 404, "Not Found", {}, io.BytesIO(b"404 page not found"))

    monkeypatch.setattr(memory.urllib.request, "urlopen", gone)
    with pytest.raises(memory.CopilotMemoryError, match="undocumented and may have moved"):
        memory.Client(memory.Settings(api_url=API)).memories()


def test_an_unexpected_answer_is_refused(monkeypatch: pytest.MonkeyPatch, requests):
    monkeypatch.setattr(memory.urllib.request, "urlopen", lambda request, timeout: io.BytesIO(b'{"items": []}'))
    with pytest.raises(memory.CopilotMemoryError, match="unexpected shape"):
        memory.Client(memory.Settings(api_url=API)).memories()


def test_a_malformed_repository_is_refused_before_any_request(requests):
    with pytest.raises(memory.CopilotMemoryError, match="owner/name"):
        memory.Client(memory.Settings()).memories("owner/name&scope=x")
    assert requests == []


@pytest.mark.parametrize(
    "remote",
    [
        "https://github.com/octo/repo.git",
        "git@github.com:octo/repo.git",
        "ssh://git@github.com/octo/repo",
        "https://octo.ghe.com/octo/repo/",
    ],
)
def test_the_repository_is_read_from_any_remote_spelling(remote: str):
    assert memory.repo_from_remote(remote) == "octo/repo"


@pytest.mark.parametrize(
    ("hostname", "api"),
    [
        ("github.com", "https://api.github.com"),
        ("octo.ghe.com", "https://api.octo.ghe.com"),
        ("git.example.com", "https://git.example.com/api/v3"),
    ],
)
def test_each_kind_of_github_host_has_its_own_rest_root(hostname: str, api: str):
    assert memory.github_api_url(hostname) == api


def test_the_cli_prints_one_line_per_memory(requests, capsys: pytest.CaptureFixture[str]):
    assert memory.main(["search", "british", "--no-repo"]) == 0
    assert capsys.readouterr().out.strip() == "[user] style: Prefer British spelling."


def test_the_cli_reports_a_failure_on_one_line(no_tokens: None, capsys: pytest.CaptureFixture[str], monkeypatch):
    monkeypatch.setattr(
        memory.subprocess,
        "run",
        lambda command, **kwargs: subprocess.CompletedProcess(command, 1, stdout="", stderr="not logged in"),
    )
    assert memory.main(["list", "--no-repo"]) == 1
    assert capsys.readouterr().err.startswith("copilot-memory: `gh auth token`")


def test_the_mcp_server_offers_only_read_only_tools():
    """Start the real server over stdio and ask it what it offers."""

    async def tools() -> list:
        server = StdioServerParameters(command="uv", args=["run", "--script", str(SCRIPT), "mcp"])
        async with stdio_client(server) as (read, write), ClientSession(read, write) as session:
            await session.initialize()
            return (await session.list_tools()).tools

    offered = asyncio.run(asyncio.wait_for(tools(), timeout=300))
    assert sorted(t.name for t in offered) == ["list_memories", "search_memories"]
    assert all(t.annotations.read_only_hint for t in offered)
