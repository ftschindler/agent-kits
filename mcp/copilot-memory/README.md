# copilot-memory

Lists your GitHub Copilot Memory from a terminal, or serves it to any MCP client.

```sh
./copilot-memory.py list                     # your preferences, plus this repository's facts
./copilot-memory.py search tests --no-repo   # your preferences that mention "tests"
./copilot-memory.py status                   # whether Copilot Memory is on for you and this repository
./copilot-memory.py mcp                      # serve list_memories and search_memories over stdio
```

It needs [uv](https://docs.astral.sh/uv/), and a GitHub account with a Copilot
licence and Copilot Memory turned on. It only reads: it cannot store, vote on
or delete a memory.

> **The endpoint is undocumented.** GitHub publishes no API for reading Copilot
> Memory, so this calls the one Copilot CLI uses,
> `<copilot api>/agents/swe/internal/memory/v0/memories`. It can change without
> notice. When it does, the script fails with a message naming the URL rather
> than reporting no memories.

## Which account

The script uses the first of these it finds:

1. `--user <login>` (or `COPILOT_MEMORY_GH_USER`): that account's token from
   `gh auth token --user <login>`. Use this when gh holds several accounts and
   only one has Copilot.
2. `COPILOT_GITHUB_TOKEN`, `GH_TOKEN` or `GITHUB_TOKEN`, in the order Copilot
   CLI reads them.
3. gh's active account.

The Copilot API host comes from GitHub, so an enterprise-managed account
reaches `api.enterprise.githubcopilot.com` without configuration. For GHE.com
or GitHub Enterprise Server, pass `--hostname` (or `COPILOT_MEMORY_HOSTNAME`).

## Repository facts

`list` and `search` include the facts stored for the repository your working
directory belongs to, read from its `origin` remote. `--repo owner/name` picks
another, `--no-repo` skips them, and `--scope user|repository|all` filters.

The MCP tools take `repo` and `scope` as arguments instead, because a server
has no working directory of its own.

## In opencode

Add the server to `~/.config/opencode/opencode.json`:

```json
{
  "mcp": {
    "copilot-memory": {
      "type": "local",
      "command": ["/path/to/agent-kits/mcp/copilot-memory/copilot-memory.py", "mcp"],
      "environment": { "COPILOT_MEMORY_GH_USER": "your-copilot-login" },
      "enabled": true
    }
  }
}
```

`opencode mcp list` then shows it as connected. Leave out `environment` when
gh's active account is the one with Copilot.

## What a memory is worth

Copilot treats a memory as a hint to check, not a rule. So should whatever
reads it through this server. A rule that must apply every time belongs in
`rules/`.
