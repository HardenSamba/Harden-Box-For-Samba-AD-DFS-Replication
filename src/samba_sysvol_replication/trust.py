"""Recording the host keys this controller will accept from a peer."""

from __future__ import annotations

from pathlib import Path

from samba_sysvol_replication.commands import capture
from samba_sysvol_replication.config import Settings
from samba_sysvol_replication.errors import ReplicationError

KEYSCAN = "/usr/bin/ssh-keyscan"
SCAN_TIMEOUT = "10"


# Asks a peer which host keys it presents, trusting none of them yet.
def scan(settings: Settings, peer: str) -> list[str]:
    argv = [KEYSCAN, "-T", SCAN_TIMEOUT, "-p", str(settings.ssh_port), peer]
    offered = [line.strip() for line in capture(argv).splitlines()
               if line.strip() and not line.lstrip().startswith("#")]
    if not offered:
        raise ReplicationError(f"{peer} offered no host key on port {settings.ssh_port}")
    return offered


# The host keys already recorded as acceptable.
def recorded(settings: Settings) -> list[str]:
    target = Path(settings.known_hosts)
    if not target.is_file():
        return []
    return [line.strip() for line in target.read_text(encoding="utf-8").splitlines()
            if line.strip()]


# Adds entries to the recorded set, creating the file if this is the first peer.
def record(settings: Settings, entries: list[str]) -> None:
    target = Path(settings.known_hosts)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("a", encoding="utf-8") as handle:
        handle.writelines(f"{entry.rstrip()}\n" for entry in entries)
