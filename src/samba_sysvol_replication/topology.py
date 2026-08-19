"""The set of domain controllers a replication run has to reach."""

from __future__ import annotations

import socket
from dataclasses import dataclass

from samba_sysvol_replication import parsing, sambatool
from samba_sysvol_replication.errors import ReplicationError


# The controllers of one domain, by short name, and which of them drives replication.
@dataclass(frozen=True)
class Topology:
    realm: str
    initiator: str
    local: str
    controllers: tuple[str, ...]

    # True when this machine holds the PDC emulator role and therefore drives the pass.
    def drives_replication(self) -> bool:
        return self.local == self.initiator

    # The other controllers this machine replicates with.
    def peers(self) -> tuple[str, ...]:
        return tuple(name for name in self.controllers if name != self.local)


# The short name of the controller this process runs on.
def local_name() -> str:
    return parsing.short_name(socket.gethostname())


# Asks samba-tool for the realm, the controller list and the PDC emulator holder.
def discover() -> Topology:
    realm = sambatool.realm()
    controllers = tuple(sambatool.controllers())
    local = local_name()
    if local not in controllers:
        raise ReplicationError(
            f"this machine calls itself {local!r}, which is not one of the domain controllers "
            f"the directory lists ({', '.join(controllers) or 'none'})")
    return Topology(realm=realm, initiator=sambatool.pdc_emulator(), local=local,
                    controllers=controllers)
