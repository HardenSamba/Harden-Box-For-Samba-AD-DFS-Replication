"""Working out what a pass must leave alone before it is allowed to move anything."""

from __future__ import annotations

from pathlib import Path

from samba_sysvol_replication import inventory, snapshots, transfer
from samba_sysvol_replication.config import Settings


# Compares both sides against what they held last time and records the paths a
# plain copy would resurrect. Returns where they were written, and everything the
# two sides hold between them.
def exclusions(settings: Settings, peer: str, address: str) -> tuple[Path, set[str]]:
    local, remote = transfer.endpoints(settings, address)
    here = inventory.collect(settings, local)
    there = inventory.collect(settings, remote)
    previous = snapshots.read(snapshots.snapshot_path(settings, peer))
    target = snapshots.exclude_path(settings, peer)
    snapshots.write(target, snapshots.excluded(previous, here, there))
    return target, here | there


# Remembers what the two sides held, once a pass has actually succeeded. A pass
# that failed must not be remembered: a file it never managed to deliver would
# read as a deletion on the next run, and be excluded from then on.
def remember(settings: Settings, peer: str, seen: set[str]) -> None:
    snapshots.write(snapshots.snapshot_path(settings, peer), seen)
