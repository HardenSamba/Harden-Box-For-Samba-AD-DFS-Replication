"""Where things are allowed to be, and how a peer is addressed."""

from __future__ import annotations

from pathlib import PurePosixPath

from samba_sysvol_replication.config import Settings
from samba_sysvol_replication.errors import ReplicationError


# True when a path sits inside a directory, which is what this module must never do
# with anything it writes and also replicates.
def is_inside(child: str, parent: str) -> bool:
    root = PurePosixPath(parent)
    candidate = PurePosixPath(child)
    return candidate == root or root in candidate.parents


# Refuses a configuration that would replicate the wrong thing, or would put the
# module's own state inside the share it replicates.
def check(settings: Settings) -> None:
    share = settings.sysvol_dir.rstrip("/")
    if not share.startswith("/") or share.count("/") < 2:
        raise ReplicationError(
            f"sysvol_dir must be an absolute path at least two levels deep, not "
            f"{settings.sysvol_dir!r}: a pass copies everything under it, in both directions")
    offenders = [name for name, value in (("state_dir", settings.state_dir),
                                          ("ssh_key", settings.ssh_key),
                                          ("known_hosts", settings.known_hosts))
                 if is_inside(value, settings.sysvol_dir)]
    if offenders:
        raise ReplicationError(
            f"{', '.join(offenders)} would sit inside {settings.sysvol_dir}, the share this "
            f"module replicates; nothing it writes may live there")


# The address a name given on the command line stands for. A short name resolves
# the way a pass resolves it, so a host key is recorded under the name the pass
# will look it up by rather than under whatever the operator typed.
def resolve(settings: Settings, realm: str, peer: str) -> str:
    name = peer.strip().lower()
    if "." in name:
        return name
    return peer_address(settings, realm, name)


# The address a peer is reached at: the configured one, or the short name in the realm.
def peer_address(settings: Settings, realm: str, name: str) -> str:
    for configured, address in settings.addresses:
        if configured == name:
            return address
    domain = realm.strip().lower().strip(".")
    if not domain:
        raise ReplicationError(f"cannot address {name!r}: the domain has no realm")
    return f"{name}.{domain}"
