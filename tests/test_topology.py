"""Topology discovery, with samba-tool and the host name replaced by fixtures."""

from __future__ import annotations

import pytest

from samba_sysvol_replication import sambatool, topology
from samba_sysvol_replication.errors import ReplicationError
from samba_sysvol_replication.topology import Topology

THREE = ("dc1", "dc2", "dc3")


# Replaces every command this module shells out to, so discovery runs offline.
@pytest.fixture
def domain(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sambatool, "realm", lambda: "example.com")
    monkeypatch.setattr(sambatool, "controllers", lambda: list(THREE))
    monkeypatch.setattr(sambatool, "pdc_emulator", lambda: "dc2")
    monkeypatch.setattr(topology.socket, "gethostname", lambda: "dc2.example.com")


# Discovery reports the whole domain, by the short names the directory uses.
def test_discover_reports_the_whole_domain(domain: None) -> None:
    found = topology.discover()
    assert found.controllers == THREE
    assert (found.initiator, found.local, found.realm) == ("dc2", "dc2", "example.com")


# The controller holding the PDC emulator role is the one that drives a pass.
def test_the_pdc_emulator_drives_replication(domain: None) -> None:
    assert topology.discover().drives_replication() is True


# Any other controller waits to be reached instead of starting a second pass.
def test_a_controller_without_the_role_does_not_drive(monkeypatch: pytest.MonkeyPatch,
                                                      domain: None) -> None:
    monkeypatch.setattr(topology.socket, "gethostname", lambda: "dc3")
    assert topology.discover().drives_replication() is False


# Comparing short names keeps a fully qualified host name from hiding the role.
def test_a_qualified_host_name_still_matches_the_role_holder(
        monkeypatch: pytest.MonkeyPatch, domain: None) -> None:
    monkeypatch.setattr(topology.socket, "gethostname", lambda: "DC2.ad.example.com")
    assert topology.discover().drives_replication() is True


# A machine the directory does not list must fail loudly, not decide it is idle:
# silence on every controller is the worst failure a replication tool can have.
def test_a_machine_the_directory_does_not_list_fails_loudly(
        monkeypatch: pytest.MonkeyPatch, domain: None) -> None:
    monkeypatch.setattr(topology.socket, "gethostname", lambda: "backup01")
    with pytest.raises(ReplicationError, match="backup01"):
        topology.discover()


# The peer list is every controller except this one, however many there are.
def test_peers_exclude_the_local_controller() -> None:
    found = Topology(realm="example.com", initiator="dc1", local="dc1", controllers=THREE)
    assert found.peers() == THREE[1:]


# A domain of one controller has nothing to replicate with, and says so by being empty.
def test_a_single_controller_has_no_peers() -> None:
    found = Topology(realm="example.com", initiator="dc1", local="dc1", controllers=("dc1",))
    assert found.peers() == ()


# Discovery must not assume two controllers the way the imported deploy.sh did.
def test_discover_accepts_more_than_two_controllers(domain: None) -> None:
    assert topology.discover().peers() == ("dc1", "dc3")
