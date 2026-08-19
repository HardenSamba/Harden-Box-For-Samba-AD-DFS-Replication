"""What a run decides before it starts, and what it reports when it ends."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from samba_sysvol_replication import driver, health, preparation, runner, topology
from samba_sysvol_replication.config import Settings
from samba_sysvol_replication.errors import ReplicationError
from samba_sysvol_replication.topology import Topology

SETTINGS = Settings()
PAIR = ("dc1", "dc2")


# Builds a topology as seen from one named controller.
def seen_from(local: str, initiator: str, controllers: tuple[str, ...] = PAIR) -> Topology:
    return Topology(realm="example.com", initiator=initiator, local=local,
                    controllers=controllers)


# Replaces everything that would leave this machine, with a driver that succeeds.
@pytest.fixture
def offline(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(preparation, "exclusions",
                        lambda *args: (Path("/tmp/exclude"), {"a", "b"}))
    monkeypatch.setattr(preparation, "remember", lambda *args: None)
    monkeypatch.setattr(driver, "run", lambda *args: subprocess.CompletedProcess(
        args=["pwsh"], returncode=0, stdout='{"failed": 0}', stderr=""))
    monkeypatch.setattr(health, "check", lambda settings, argv: (True, "ok"))


# Makes the driver report one exit code for every peer.
def reporting(code: int) -> object:
    return lambda *args: subprocess.CompletedProcess(
        args=["pwsh"], returncode=1 if code else 0, stdout='{"failed": %d}' % code, stderr="")


# The controller holding the PDC emulator role has work to do.
def test_the_initiator_has_work() -> None:
    assert runner.idle_reason(seen_from(PAIR[0], PAIR[0])) is None


# Any other controller waits to be reached instead of starting a second pass.
def test_a_passive_controller_names_the_initiator() -> None:
    reason = runner.idle_reason(seen_from(PAIR[1], PAIR[0]))
    assert reason is not None and PAIR[0] in reason


# A domain of one controller has nothing to replicate with and says so.
def test_a_lone_controller_is_idle() -> None:
    reason = runner.idle_reason(seen_from(PAIR[0], PAIR[0], (PAIR[0],)))
    assert reason is not None and "only controller" in reason


# A controller that must not act exits cleanly, so the timer does not report a failure.
def test_a_passive_controller_succeeds_without_replicating(
        monkeypatch: pytest.MonkeyPatch, offline: None) -> None:
    monkeypatch.setattr(topology, "discover", lambda: seen_from(PAIR[1], PAIR[0]))
    monkeypatch.setattr(driver, "run", lambda *args: pytest.fail("a passive controller ran"))
    assert runner.replicate(SETTINGS) == 0


# A run that reached every peer, and left Samba satisfied, succeeds.
def test_a_run_that_reached_every_peer_succeeds(monkeypatch: pytest.MonkeyPatch,
                                                offline: None) -> None:
    monkeypatch.setattr(topology, "discover", lambda: seen_from(PAIR[0], PAIR[0]))
    assert runner.replicate(SETTINGS) == 0


# Files vanishing from a live share during the pass is not a failed run.
def test_vanished_files_do_not_fail_the_run(monkeypatch: pytest.MonkeyPatch,
                                            offline: None) -> None:
    monkeypatch.setattr(topology, "discover", lambda: seen_from(PAIR[0], PAIR[0]))
    monkeypatch.setattr(driver, "run", reporting(24))
    assert runner.replicate(SETTINGS) == 0


# A partial transfer leaves SYSVOL inconsistent, so the unit must report failure.
def test_a_partial_transfer_fails_the_run(monkeypatch: pytest.MonkeyPatch,
                                          offline: None) -> None:
    monkeypatch.setattr(topology, "discover", lambda: seen_from(PAIR[0], PAIR[0]))
    monkeypatch.setattr(driver, "run", reporting(23))
    assert runner.replicate(SETTINGS) == 1


# A pass that moved the files but left the descriptors wrong is not a success.
def test_a_failed_descriptor_check_fails_the_run(monkeypatch: pytest.MonkeyPatch,
                                                 offline: None) -> None:
    monkeypatch.setattr(topology, "discover", lambda: seen_from(PAIR[0], PAIR[0]))
    monkeypatch.setattr(health, "check", lambda settings, argv: (False, "ACL mismatch"))
    assert runner.replicate(SETTINGS) == 1


# One unreachable peer must not stop the others from being replicated with.
def test_one_failed_peer_does_not_skip_the_rest(monkeypatch: pytest.MonkeyPatch,
                                                offline: None) -> None:
    three = PAIR + ("dc3",)
    reached: list[str] = []
    monkeypatch.setattr(topology, "discover", lambda: seen_from(PAIR[0], PAIR[0], three))
    monkeypatch.setattr(preparation, "exclusions", lambda settings, peer, address:
                        _refuse(reached, peer))
    assert runner.replicate(SETTINGS) == 1
    assert reached == ["dc2", "dc3"]


# A pass that failed must not be remembered, or a file it never managed to deliver
# reads as a deletion next run and is excluded from then on.
def test_a_failed_pass_is_not_remembered(monkeypatch: pytest.MonkeyPatch,
                                         offline: None) -> None:
    remembered: list[str] = []
    monkeypatch.setattr(topology, "discover", lambda: seen_from(PAIR[0], PAIR[0]))
    monkeypatch.setattr(preparation, "remember",
                        lambda settings, peer, seen: remembered.append(peer))
    monkeypatch.setattr(driver, "run", reporting(23))
    assert runner.replicate(SETTINGS) == 1
    assert remembered == []


# A pass that succeeded is remembered, so the next run can tell a deletion from
# a file that has always been there.
def test_a_successful_pass_is_remembered(monkeypatch: pytest.MonkeyPatch,
                                         offline: None) -> None:
    remembered: list[str] = []
    monkeypatch.setattr(topology, "discover", lambda: seen_from(PAIR[0], PAIR[0]))
    monkeypatch.setattr(preparation, "remember",
                        lambda settings, peer, seen: remembered.append(peer))
    assert runner.replicate(SETTINGS) == 0
    assert remembered == ["dc2"]


# Notes that a peer was attempted, and fails the first of them.
def _refuse(reached: list[str], peer: str) -> tuple[Path, set[str]]:
    reached.append(peer)
    if len(reached) == 1:
        raise ReplicationError("the peer is unreachable")
    return Path("/tmp/exclude"), set()
