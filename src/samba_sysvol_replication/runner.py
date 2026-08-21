"""One replication run: decide whether to act, plan it, drive it, report it."""

from __future__ import annotations

import logging

from samba_sysvol_replication import driver, health, outcomes, plan, preparation
from samba_sysvol_replication import snapshots, topology
from samba_sysvol_replication.config import Settings
from samba_sysvol_replication.errors import ReplicationError
from samba_sysvol_replication.topology import Topology

LOGGER = logging.getLogger("samba-sysvol-replication")


# The reason this controller has nothing to do, or None when it must replicate.
def idle_reason(found: Topology) -> str | None:
    if not found.drives_replication():
        return f"{found.local} does not hold the PDC emulator role, {found.initiator} does"
    if not found.peers():
        return f"{found.local} is the only controller in {found.realm}"
    return None


# Asks Samba whether one side's SYSVOL security descriptors are still what it expects.
def descriptors_intact(settings: Settings, argv: list[str], where: str) -> bool:
    if not settings.ntacl_check:
        return True
    passed, detail = health.check(settings, argv)
    if not passed:
        LOGGER.error("%s: samba-tool ntacl sysvolcheck failed: %s", where, detail)
    return passed


# Replicates with one peer, from working out what must not move to checking the result.
def attempt(settings: Settings, found: Topology, peer: str) -> bool:
    item = plan.build_peer(settings, found.realm, peer)
    if not snapshots.snapshot_path(settings, peer).is_file():
        LOGGER.warning("%s: no record of a previous pass with this peer, so a deletion "
                       "nobody propagated cannot be told from new content and may come "
                       "back; see docs/replication.md", peer)
    seen = preparation.exclusions(settings, peer, item.address)[1]
    reported = driver.report(driver.run(settings, item))
    code = reported.get("failed", 1)
    status = code if isinstance(code, int) else 1
    LOGGER.info("%s: %s", peer, outcomes.describe(status))
    if not outcomes.succeeded(status):
        return False
    preparation.remember(settings, peer, seen)
    return descriptors_intact(settings, health.remote_argv(settings, item.address), peer)


# Runs one peer's pass, so that an unreachable peer does not starve the others.
def run_peer(settings: Settings, found: Topology, peer: str) -> bool:
    try:
        return attempt(settings, found, peer)
    except ReplicationError as exc:
        LOGGER.error("%s: %s", peer, exc)
        return False


# Replicates with every peer in turn, and fails the run if any of them ended unsound.
def replicate(settings: Settings) -> int:
    found = topology.discover()
    reason = idle_reason(found)
    if reason is not None:
        LOGGER.info("nothing to do: %s", reason)
        return 0
    failed = [peer for peer in found.peers() if not run_peer(settings, found, peer)]
    if not descriptors_intact(settings, health.local_argv(), found.local):
        failed.append(found.local)
    if failed:
        LOGGER.error("SYSVOL is not known to be consistent with %s", ", ".join(failed))
        return 1
    LOGGER.info("replicated with %s", ", ".join(found.peers()))
    return 0
