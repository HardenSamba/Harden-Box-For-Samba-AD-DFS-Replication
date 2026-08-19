"""Starting the replication driver, one process per peer."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from samba_sysvol_replication.commands import execute
from samba_sysvol_replication.config import Settings
from samba_sysvol_replication.errors import ReplicationError
from samba_sysvol_replication.plan import PeerPlan


# Where one peer's plan is written for its driver process to read.
def plan_path(settings: Settings, peer: str) -> Path:
    return Path(settings.state_dir) / f"plan-{peer}.json"


# Writes a peer's plan where only root can read it, and returns the path.
def write_plan(settings: Settings, item: PeerPlan) -> Path:
    target = plan_path(settings, item.peer)
    target.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    target.write_text(json.dumps(item.as_dict(), indent=1), encoding="utf-8")
    target.chmod(0o600)
    return target


# The command line that runs the driver against one peer's plan.
def driver_argv(settings: Settings, path: Path) -> list[str]:
    return [settings.pwsh, "-NoProfile", "-NonInteractive",
            "-File", settings.driver, "-PlanPath", str(path)]


# Runs the driver for one peer, in a process of its own, and returns the outcome.
def run(settings: Settings, item: PeerPlan) -> subprocess.CompletedProcess[str]:
    if not Path(settings.driver).is_file():
        raise ReplicationError(f"the replication driver is missing: {settings.driver}")
    return execute(driver_argv(settings, write_plan(settings, item)), settings.pass_timeout)


# Reads the driver's report, and says so plainly when it did not produce one.
def report(completed: subprocess.CompletedProcess[str]) -> dict[str, object]:
    try:
        parsed = json.loads(completed.stdout)
    except ValueError as exc:
        detail = completed.stderr.strip() or completed.stdout.strip() or "no output"
        raise ReplicationError(f"the driver produced no usable report: {detail}") from exc
    if not isinstance(parsed, dict):
        raise ReplicationError(f"the driver's report is not an object: {parsed!r}")
    return parsed
