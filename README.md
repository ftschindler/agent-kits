# agent-kits

Felix's agent kits: **skills** an agent can open, and **rules** that go into every
prompt. Subscribe to them with
[akit](https://github.com/ftschindler/federated-agent-kits), which renders them
into whichever directory your harness reads.

```sh
uvx --from federated-agent-kits akit add ftschindler/agent-kits writing
uvx --from federated-agent-kits akit render
```

This repository is an ordinary git repository and knows nothing about who has
subscribed to it. Clone it, copy a directory out of it by hand, or point
`npx skills add` at it; all three work.

## What is in here

| Directory | Holds | Found by |
| --- | --- | --- |
| `skills/<name>/` | a `SKILL.md`, plus the `references/` and `scripts/` it reads | akit, `npx skills add`, any harness reading `.agents/skills/` |
| `rules/<name>.md` | one instruction that applies without being opened | akit |
| `mcp/<name>/` | an MCP server, as one `uv run --script` file with its README | nothing yet; register it with your harness by hand |

`agents/` arrives with the first agent definition. akit does not distribute MCP
servers yet, so each one's README says how to register it.

## Working on it

```sh
make bootstrap   # install the pre-commit hooks into this clone
make check       # the full guard suite, which is what CI runs
make test        # the offline test layers
```

[CONTRIBUTING.md](CONTRIBUTING.md) covers authoring a kit, the test layers, recording
evidence for a kit, and what each guard is for.

## Licence

[MIT](LICENSE).
