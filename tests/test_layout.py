"""Where the module is allowed to put things, and how it addresses a peer."""

from __future__ import annotations

import dataclasses

import pytest

from samba_sysvol_replication import layout
from samba_sysvol_replication.config import Settings
from samba_sysvol_replication.errors import ReplicationError

SETTINGS = Settings()


# A path inside a directory is recognised however deep it sits.
def test_is_inside_recognises_a_descendant() -> None:
    assert layout.is_inside("/var/lib/samba/sysvol/state", "/var/lib/samba/sysvol")
    assert layout.is_inside("/var/lib/samba/sysvol", "/var/lib/samba/sysvol")


# A directory whose name merely starts the same way is not inside it.
def test_is_inside_is_not_fooled_by_a_shared_prefix() -> None:
    assert not layout.is_inside("/var/lib/samba/sysvol-old", "/var/lib/samba/sysvol")


# The shipped defaults keep every written path out of the replicated share.
def test_the_shipped_defaults_are_accepted() -> None:
    layout.check(SETTINGS)


# The imported base put its state inside the share; a configuration that repeats
# that mistake must be refused before anything is written.
@pytest.mark.parametrize("field", ["state_dir", "ssh_key", "known_hosts"])
def test_state_inside_the_share_is_refused(field: str) -> None:
    broken = dataclasses.replace(SETTINGS, **{field: "/var/lib/samba/sysvol/.state"})
    with pytest.raises(ReplicationError, match=field):
        layout.check(broken)


# An empty or shallow share would make the transfer root "/", and a pass copies
# everything under its root, in both directions, as root.
@pytest.mark.parametrize("share", ["", "/", "//", "/var", "relative/path"])
def test_a_share_that_would_replicate_the_filesystem_is_refused(share: str) -> None:
    with pytest.raises(ReplicationError, match="sysvol_dir"):
        layout.check(dataclasses.replace(SETTINGS, sysvol_dir=share))


# A peer with no configured address is reached at its short name in the realm.
def test_a_peer_is_addressed_in_the_realm() -> None:
    assert layout.peer_address(SETTINGS, "EXAMPLE.COM", "dc2") == "dc2.example.com"


# A domain whose controllers are not named after the realm can say so.
def test_a_configured_address_wins() -> None:
    configured = dataclasses.replace(SETTINGS, addresses=(("dc2", "dc2.ad.example.com"),))
    assert layout.peer_address(configured, "example.com", "dc2") == "dc2.ad.example.com"
    assert layout.peer_address(configured, "example.com", "dc3") == "dc3.example.com"


# Without a realm there is no name to reach an unconfigured peer by.
def test_a_peer_without_a_realm_or_an_address_is_refused() -> None:
    with pytest.raises(ReplicationError):
        layout.peer_address(SETTINGS, "", "dc2")
