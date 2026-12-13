"""Install or inspect the skill bundled with this version of termseries."""

from __future__ import annotations

from importlib.metadata import version
from pathlib import Path
from typing import Annotated

import typer

from termseries import skills
from termseries.cli.commands.utility import JsonOption
from termseries.cli.reports import emit_json

app = typer.Typer(
    help="Manage the bundled coding agent skill offline.", no_args_is_help=True
)
Project = Annotated[
    bool, typer.Option("--project", help="Use the current directory instead of home.")
]
Agents = Annotated[
    list[str] | None,
    typer.Option(
        "--agent", help="Select an agent by name. Repeat for multiple agents."
    ),
]
Custom = Annotated[
    Path | None, typer.Option("--path", help="Custom skills parent directory.")
]


@app.command("list")
def list_agents(project: Project = False, as_json: JsonOption = False) -> None:
    """List supported agents, detection results and shared destinations."""
    agents = [
        {"name": name, "detected": skills.detected(name), "path": str(path)}
        for name, path in skills.agent_paths(project).items()
    ]
    if as_json:
        emit_json(agents=agents)
        return
    for agent in agents:
        state = "detected" if agent["detected"] else "not detected"
        typer.echo(f"{agent['name']:<14} {state:<14} {agent['path']}")


@app.command()
def show(as_json: JsonOption = False) -> None:
    """Print the bundled SKILL.md without installing it."""
    content = skills.bundle()["SKILL.md"].decode("utf-8")
    if as_json:
        emit_json(version=version("termseries"), content=content)
    else:
        typer.echo(content, nl=False)


def _paths(
    action: str,
    agents: list[str] | None,
    project: bool,
    custom: Path | None,
    all_agents: bool,
) -> dict[Path, list[str]]:
    if custom is not None:
        if agents or all_agents or project:
            raise typer.BadParameter(
                "--path cannot be combined with --agent, --all or --project."
            )
        return {custom.expanduser().absolute() / "termseries": []}
    if agents and all_agents:
        raise typer.BadParameter("Choose --all or --agent.")
    paths = skills.agent_paths(project)
    aliases = {"claude": "claude-code", "gemini-cli": "gemini"}
    selected = {aliases.get(name, name) for name in agents or []}
    unknown = selected.difference(paths)
    if unknown:
        raise typer.BadParameter(
            f"Unknown agent: {', '.join(sorted(unknown))}. Run termseries skills list."
        )
    # Shared locations must be updated once, even for multiple agent names.
    if not selected and not all_agents and action == "install":
        selected = {
            name
            for name, folder in paths.items()
            if skills.AGENTS[name][2] == skills.SHARED
            or skills.detected(name)
            or folder.parent.parent.is_dir()
        }
    locations = dict.fromkeys(
        path for name, path in paths.items() if not selected or name in selected
    )
    return {
        folder: [name for name, path in paths.items() if path == folder]
        for folder in locations
    }


@app.command(
    "install", help="Install the skill for detected agents or selected destinations."
)
@app.command("update", help="Refresh managed copies from the installed package.")
@app.command("remove", help="Remove managed skill files and preserve unrelated files.")
@app.command("status", help="Compare installed copies with the bundled skill.")
def manage(
    ctx: typer.Context,
    agent: Agents = None,
    project: Project = False,
    path: Custom = None,
    all_agents: Annotated[
        bool, typer.Option("--all", help="Target every supported agent.")
    ] = False,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help="Preview changes without writing.")
    ] = False,
    force: Annotated[
        bool,
        typer.Option(
            "--force", help="Allow replacing or removing locally edited managed files."
        ),
    ] = False,
    as_json: JsonOption = False,
) -> None:
    action = ctx.info_name or "status"
    dry_run = dry_run or ctx.find_root().params["dry_run"]
    targets = _paths(action, agent, project, path, all_agents)
    try:
        files = skills.bundle()
        items = [skills.inspect(folder, files) for folder in targets]
        changes = [(item, skills.plan(action, item, force)) for item in items]
        blocked = any(change == "blocked" for _, change in changes)
        if not blocked and not dry_run:
            for item, change in changes:
                skills.apply(item.path, change, files)
    except OSError as exc:
        if as_json:
            emit_json(status="error", message=str(exc))
        else:
            typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(1) from exc
    if as_json:
        emit_json(
            command=action,
            version=version("termseries"),
            dry_run=dry_run,
            status="blocked" if blocked else "ok",
            destinations=[
                {
                    "path": str(item.path),
                    "agents": targets[item.path],
                    "state": item.state,
                    "installed_version": item.installed_version,
                    "modified": item.modified,
                    "action": change,
                    "applied": not (blocked or dry_run or change == "none"),
                }
                for item, change in changes
            ],
        )
    elif blocked or not ctx.find_root().params["quiet"]:
        typer.echo(f"Bundled termseries {version('termseries')}")
        for item, change in changes:
            label = item.state
            if item.installed_version:
                label += f" ({item.installed_version})"
            if change != "none":
                if dry_run or blocked:
                    label += f" -> {change}"
                else:
                    label = {
                        "install": "installed",
                        "update": "updated",
                        "remove": "removed",
                    }[change]
            shared = ", ".join(targets[item.path]) or "custom"
            typer.echo(f"{label}  {item.path}  [{shared}]")
            if item.modified:
                typer.echo(f"  Local changes: {', '.join(item.modified)}")
        if dry_run or blocked:
            typer.echo("No files changed.")
        if blocked:
            typer.echo(
                "Resolve unmanaged or unsafe paths manually. "
                "Use --force only for modified managed files.",
                err=True,
            )
    if blocked:
        raise typer.Exit(1)
