"""The work a replication run has to do, as data the driver can execute."""

from __future__ import annotations

from dataclasses import dataclass

from samba_sysvol_replication import layout, outcomes, snapshots, transfer
from samba_sysvol_replication.config import Settings
from samba_sysvol_replication.topology import Topology

SCHEMA_VERSION = 1


# One peer's share of a replication run: the commands, in the order they run.
@dataclass(frozen=True)
class PeerPlan:
    peer: str
    address: str
    steps: tuple[tuple[str, ...], ...]

    # The plan as the JSON-compatible mapping the driver reads. Its shape is the
    # interface tickets 3, 4 and 5 consume, so it carries a version.
    def as_dict(self) -> dict[str, object]:
        return {
            "schemaVersion": SCHEMA_VERSION,
            "peer": self.peer,
            "address": self.address,
            "allowed": [transfer.RSYNC],
            "tolerated": sorted(outcomes.TOLERATED),
            "steps": [list(step) for step in self.steps],
        }


# Builds the plan for one peer, reading the exclusions this run prepared for it.
def build_peer(settings: Settings, realm: str, peer: str) -> PeerPlan:
    address = layout.peer_address(settings, realm, peer)
    exclude_file = str(snapshots.exclude_path(settings, peer))
    return PeerPlan(peer=peer, address=address,
                    steps=transfer.steps(settings, address, exclude_file))


# Builds one plan per peer, in a stable order, for the driver to execute in turn.
def build(settings: Settings, found: Topology) -> tuple[PeerPlan, ...]:
    return tuple(build_peer(settings, found.realm, peer) for peer in found.peers())
