"""Listing what each side of a pass holds, without transferring anything."""

from __future__ import annotations

from samba_sysvol_replication import outcomes, ssh
from samba_sysvol_replication.commands import execute, failure_text
from samba_sysvol_replication.config import Settings
from samba_sysvol_replication.errors import ReplicationError

RSYNC = "/usr/bin/rsync"
# The listing has to see a path exactly as the transfer will, or a kind of file
# the transfer moves would never be protected from being resurrected.
LIST_FLAGS = ("--archive", "--list-only", "--no-motd")
ENTRY_KINDS = "-dlspcb"


# The read-only rsync invocation that lists one side of a pass.
def list_argv(settings: Settings, target: str) -> list[str]:
    return [
        RSYNC, *LIST_FLAGS,
        "--rsh", ssh.remote_shell(settings),
        "--rsync-path", settings.remote_rsync,
        target,
    ]


# The relative paths an rsync listing names, symbolic link targets excluded.
def parse_paths(output: str) -> set[str]:
    found: set[str] = set()
    for line in output.splitlines():
        fields = line.split(None, 4)
        if len(fields) == 5 and fields[0][:1] in ENTRY_KINDS:
            found.add(fields[4].split(" -> ")[0].strip())
    return {path for path in found if path not in ("", ".")}


# Asks one side of a pass what it holds. The listing runs over the same live
# share as the transfer, so it tolerates the same exit codes: rsync reports a
# file vanishing while the list is built exactly as it does during a transfer.
def collect(settings: Settings, target: str) -> set[str]:
    argv = list_argv(settings, target)
    completed = execute(argv, settings.pass_timeout)
    if not outcomes.succeeded(completed.returncode):
        raise ReplicationError(
            f"{outcomes.describe(completed.returncode)}: {failure_text(argv, completed)}")
    return parse_paths(completed.stdout)
