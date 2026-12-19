# Install the termseries skill

The skill helps a coding agent choose a data source, export a chart and verify
the result. It ships with termseries and installs offline. The agent still
needs access to the CLI or a checkout.

```sh
termseries skills show
termseries skills list
termseries skills install --dry-run
termseries skills install
termseries skills status
```

From a checkout, prefix each command with `uv run`. The preview shows the
destinations before any files change. By default, installation creates the
shared copy and adds a Claude Code copy when it detects Claude Code through
its executable or configuration directory.

The skill works through the command line. For clients that support MCP, the
[MCP server](mcp.md) offers typed tools as well. The skill prefers those when
they are there.

## Show a chart in a conversation

With the skill installed and a CSV in your workspace, try this prompt.

> Show me the inside and outside readings from sensors.csv indexed to 100.
> Include the whole sample and link the saved chart.

The skill asks the agent to embed a PNG or open a visible preview. For an
interactive chart, ask for standalone HTML with controls. The agent needs
the Plotly backend for this option.

For a full-resolution chart beside the conversation, try “Show this in a
Rex pane”, “Open a HERDR split below” or “Update the iTerm2 chart pane”. The skill can send a saved
PNG to [a reusable split](output.md#reusable-chart-panes) without repeating
the data request.

A client can let the agent inspect an image without displaying it to you.
If the client captures shell output, terminal graphics may never reach your
screen. In that case expect a file link or workspace path and a short
summary. Ask for a file only to skip the preview.

## Choose a destination

| Agent names | User installation |
| --- | --- |
| [codex](https://developers.openai.com/codex/skills/), [gemini](https://geminicli.com/docs/cli/skills/), [cursor](https://cursor.com/docs/context/skills), [copilot](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-skills) | `~/.agents/skills/termseries/` |
| [claude-code](https://code.claude.com/docs/en/skills) | `~/.claude/skills/termseries/` |

**Agents sharing a directory see the same copy.** Removing it with
`--agent codex` also removes it for Gemini, Cursor and Copilot.

Repeat `--agent` to select destinations or use `--all` for both directories.
Use `--project` to start at the current directory instead of your home.
For a custom location, pass the parent directory alone with `--path`.
The last example writes to `./my-skills/termseries/`.

```sh
termseries skills install --agent codex --agent claude-code
termseries skills install --project --all
termseries skills install --path ./my-skills
```

Use the same scope when checking, updating or removing a copy. Restart the
agent if needed. For Gemini CLI, run `gemini skills list` to check discovery.
If you previously copied the skill manually, check for duplicates in the
agent's own skills directory.

## Maintain installed copies

```sh
termseries skills status --json
termseries skills update --dry-run
termseries skills update
termseries skills remove --project --agent claude-code --dry-run
```

Status, update and removal check both standard destinations by default.
Update refreshes existing copies from the installed termseries version.
Repeating an install on a current copy leaves it unchanged.

The installer records file hashes in `.termseries-skill.json`. Back up
local edits before using `--force` to replace or remove modified files.
Unmanaged directories, invalid records and unsafe symlinks block changes
even with `--force`. Move a manual installation aside before installing.
Removal preserves unrelated files.

Use `--json` for scripts. Each destination reports its state before the
operation, the planned action and whether it was applied. A blocked change
exits with code 1. Run status again to check the resulting state.
