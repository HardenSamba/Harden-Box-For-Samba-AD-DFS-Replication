"""Running the external commands this module depends on."""

from __future__ import annotations

import subprocess

from samba_sysvol_replication.errors import ReplicationError


# Builds the operator-readable message for a command that exited non-zero.
def failure_text(argv: list[str], completed: subprocess.CompletedProcess[str]) -> str:
    detail = completed.stderr.strip() or completed.stdout.strip() or "no output"
    return f"{' '.join(argv)} exited {completed.returncode}: {detail}"


# Runs a command to completion and returns it, never raising on a non-zero status.
def execute(argv: list[str], timeout: int) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(argv, capture_output=True, text=True,
                              timeout=timeout, check=False)
    except (OSError, subprocess.SubprocessError) as exc:
        raise ReplicationError(f"{argv[0]} could not be run: {exc}") from exc


# Runs a command and returns its standard output, raising when it fails.
def capture(argv: list[str], timeout: int = 60) -> str:
    completed = execute(argv, timeout)
    if completed.returncode != 0:
        raise ReplicationError(failure_text(argv, completed))
    return completed.stdout
