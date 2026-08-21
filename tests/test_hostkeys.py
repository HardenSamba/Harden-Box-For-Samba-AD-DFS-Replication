"""Host key handling, checked against fingerprints OpenSSH itself produced."""

from __future__ import annotations

import pytest

from conftest import fixture
from samba_sysvol_replication import hostkeys
from samba_sysvol_replication.errors import ReplicationError

# ssh-keygen -lf tests/fixtures/known-hosts.txt printed exactly these two values.
ED25519 = "SHA256:boVojtSahFonmzBlh2Dez9zSYGh5DRWdz5ySKrkE7Ao"
RSA = "SHA256:sClbUqXmeh9uGkxzMPHY4g0JZI698YCf1gTWrckq5Ww"


# Reads the recorded host key entries an operator would be shown.
def entries() -> list[str]:
    return [line for line in fixture("known-hosts.txt").splitlines() if line.strip()]


# The fingerprint shown to an operator must be the one ssh-keygen would show.
def test_fingerprint_matches_openssh() -> None:
    assert [hostkeys.fingerprint(line) for line in entries()] == [ED25519, RSA]


# A line that is not a host key entry is refused rather than fingerprinted.
def test_fingerprint_rejects_a_line_that_is_not_a_key() -> None:
    with pytest.raises(ReplicationError):
        hostkeys.fingerprint("dc2.example.com ssh-ed25519")


# A key field that is not base64 is refused rather than silently hashed.
def test_fingerprint_rejects_an_unusable_key() -> None:
    with pytest.raises(ReplicationError):
        hostkeys.fingerprint("dc2.example.com ssh-ed25519 not-base64!!")


# Two entries are rivals when they claim the same host and the same algorithm.
def test_identities_are_the_hosts_and_the_algorithm() -> None:
    assert hostkeys.identities(entries()[0]) == [("dc2.example.com", "ssh-ed25519")]


# ssh-keyscan writes several host patterns on one line; each is an identity.
def test_identities_expand_a_host_list() -> None:
    line = "dc2.example.com,192.0.2.5 " + entries()[0].split(" ", 1)[1]
    assert [host for host, _ in hostkeys.identities(line)] == ["dc2.example.com", "192.0.2.5"]


# A non-standard port is written in brackets, and must not read as a different host.
def test_identities_strip_the_bracketed_port_form() -> None:
    line = "[dc2.example.com]:2222 " + entries()[0].split(" ", 1)[1]
    assert hostkeys.identities(line) == [("dc2.example.com", "ssh-ed25519")]


# A changed key must be caught even when it is offered under a different spelling.
def test_conflicts_see_through_the_bracketed_port_form() -> None:
    known = entries()[0]
    changed = "[dc2.example.com]:2222 ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIAAAAAAAAAAAAAAAAAA"
    assert hostkeys.conflicts([known], [changed]) == [known]


# A peer offering a different key for a host and algorithm already recorded is a conflict.
def test_conflicts_reports_a_changed_key() -> None:
    known = entries()
    changed = [known[0].rsplit(" ", 1)[0] + " AAAAC3NzaC1lZDI1NTE5AAAAIAAAAAAAAAAAAAAAAAA"]
    assert hostkeys.conflicts(known, changed) == [known[0]]


# The same key offered again is not a conflict, however many times it is offered.
def test_conflicts_ignores_an_unchanged_key() -> None:
    assert hostkeys.conflicts(entries(), entries()) == []


# A second algorithm for a host already recorded joins the record rather than replacing it.
def test_conflicts_ignores_a_second_algorithm() -> None:
    known, offered = entries()
    assert hostkeys.conflicts([known], [offered]) == []


# Only entries that are not recorded yet are added, and in the order offered.
def test_additions_keeps_only_what_is_new() -> None:
    known = entries()
    fresh = "dc3.example.com " + known[0].split(" ", 1)[1]
    assert hostkeys.additions([known[0]], [known[0], known[1], fresh]) == [known[1], fresh]


# A record that already holds everything offered gains nothing.
def test_additions_is_empty_when_nothing_is_new() -> None:
    assert hostkeys.additions(entries(), entries()) == []
