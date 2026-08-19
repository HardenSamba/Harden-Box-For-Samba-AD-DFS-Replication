"""The rsync invocations that move SYSVOL between two controllers."""

from __future__ import annotations

from samba_sysvol_replication import ssh
from samba_sysvol_replication.config import Settings

RSYNC = "/usr/bin/rsync"
IO_TIMEOUT = "300"
RSYNC_FLAGS = (
    "--archive",
    "--hard-links",
    "--acls",
    "--xattrs",
    "--update",
    "--itemize-changes",
    "--stats",
    f"--timeout={IO_TIMEOUT}",
)


# The two ends of one peer's transfer, as rsync source and destination arguments.
def endpoints(settings: Settings, address: str) -> tuple[str, str]:
    local = settings.sysvol_dir.rstrip("/") + "/"
    return local, f"{settings.ssh_user}@{address}:{local}"


# One rsync invocation, carrying what the source holds and the destination lacks.
def rsync_argv(settings: Settings, source: str, destination: str,
               exclude_file: str) -> list[str]:
    return [
        RSYNC, *RSYNC_FLAGS,
        "--exclude-from", exclude_file,
        "--rsh", ssh.remote_shell(settings),
        "--rsync-path", settings.remote_rsync,
        source, destination,
    ]


# One pass with a peer: write first, so this controller wins a tie, then read back.
def steps(settings: Settings, address: str,
          exclude_file: str) -> tuple[tuple[str, ...], ...]:
    local, remote = endpoints(settings, address)
    return (tuple(rsync_argv(settings, local, remote, exclude_file)),
            tuple(rsync_argv(settings, remote, local, exclude_file)))
