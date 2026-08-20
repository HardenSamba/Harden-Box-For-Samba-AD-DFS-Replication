"""The command line: what each subcommand prints, records and returns."""

from __future__ import annotations

import dataclasses
from pathlib import Path

import pytest

from samba_sysvol_replication import cli, config, sambatool, topology, trust
from samba_sysvol_replication.errors import ReplicationError
from samba_sysvol_replication.topology import Topology

PAIR = ("dc1", "dc2")
DOMAIN = Topology(realm="example.com", initiator="dc1", local="dc1", controllers=PAIR)
KEY = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIEuz8yaafF3YKWrPfBtpJGCOiO/oM/pSG2UnpapgcaRt"
ADDRESS = "dc2.example.com"
OFFERED = f"{ADDRESS} {KEY}"
EXPECTED = "SHA256:boVojtSahFonmzBlh2Dez9zSYGh5DRWdz5ySKrkE7Ao"


# Points the module at a temporary known_hosts and a fixed view of the domain.
@pytest.fixture
def domain(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    monkeypatch.setattr(topology, "discover", lambda: DOMAIN)
    known = tmp_path / "known_hosts"
    monkeypatch.setattr(config, "load", lambda path=None: dataclasses.replace(
        config.Settings(), known_hosts=str(known), state_dir=str(tmp_path / "state")))
    monkeypatch.setattr(sambatool, "realm", lambda: "example.com")
    monkeypatch.setattr(trust, "scan", lambda settings, address: [f"{address} {KEY}"])
    return known


# The entry point answers with its version and stops.
def test_version_exits_zero() -> None:
    with pytest.raises(SystemExit) as exit_info:
        cli.main(["--version"])
    assert exit_info.value.code == 0


# Status names the realm, this controller and the one driving the pass.
def test_status_reports_the_domain(domain: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["status"]) == 0
    printed = capsys.readouterr().out
    assert "example.com" in printed and "drives pass  yes" in printed


# The plan subcommand prints the transfers and starts none of them.
def test_plan_prints_without_replicating(domain: Path,
                                         capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["plan"]) == 0
    assert "/usr/bin/rsync" in capsys.readouterr().out


# A key recorded against a fingerprint read on the peer's own console is accepted.
def test_trust_records_an_expected_key(domain: Path,
                                       capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["trust", "dc2", "--expect", EXPECTED, "--yes"]) == 0
    assert EXPECTED in capsys.readouterr().out
    assert OFFERED in domain.read_text(encoding="utf-8")


# A key is looked up by the name a transfer connects to, so recording it under the
# short name an operator typed would leave every pass failing on an unknown host.
def test_trust_records_under_the_name_a_pass_uses(domain: Path) -> None:
    assert cli.main(["trust", "dc2", "--expect", EXPECTED, "--yes"]) == 0
    recorded = domain.read_text(encoding="utf-8")
    assert recorded.startswith(f"{ADDRESS} ")


# A peer answering with a key nobody expected is refused, and nothing is written.
def test_trust_refuses_an_unexpected_key(domain: Path,
                                         capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["trust", "dc2", "--expect", "SHA256:somethingelse", "--yes"]) == 2
    assert "offered no key matching" in capsys.readouterr().err
    assert not domain.exists()


# Recording a key unseen is the whole failure this command exists to prevent.
def test_trust_refuses_to_record_blindly(domain: Path,
                                         capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["trust", "dc2", "--yes"]) == 2
    assert "--expect" in capsys.readouterr().err


# A peer whose key has changed is refused, and the recorded key is left alone.
def test_trust_refuses_a_changed_key(domain: Path,
                                     capsys: pytest.CaptureFixture[str]) -> None:
    domain.write_text(OFFERED + "AAAA\n", encoding="utf-8")
    assert cli.main(["trust", "dc2", "--expect", EXPECTED, "--yes"]) == 2
    assert "changed host key" in capsys.readouterr().err
    assert domain.read_text(encoding="utf-8") == OFFERED + "AAAA\n"


# A hand-edited known_hosts can hold an entry this module cannot compare against.
# Treating it as absent would let a changed key be recorded beside the old one,
# leaving two valid keys for the same host, so it is refused instead.
@pytest.mark.parametrize("entry", ["|1|abc=|def= ssh-ed25519 AAAA", "*.example.com ssh-rsa AAAA"])
def test_trust_refuses_a_record_it_cannot_compare(domain: Path, entry: str,
                                                  capsys: pytest.CaptureFixture[str]) -> None:
    domain.write_text(entry + "\n", encoding="utf-8")
    assert cli.main(["trust", "dc2", "--expect", EXPECTED, "--yes"]) == 2
    assert "cannot compare" in capsys.readouterr().err


# Comments in that file are the operator's, and must not stop the command working.
def test_trust_ignores_comments_in_the_record(domain: Path) -> None:
    domain.write_text("# recorded by hand on 2026-08-01\n", encoding="utf-8")
    assert cli.main(["trust", "dc2", "--expect", EXPECTED, "--yes"]) == 0
    assert ADDRESS in domain.read_text(encoding="utf-8")


# A configuration that would put the module's state inside the share never runs.
def test_state_inside_the_share_stops_every_command(monkeypatch: pytest.MonkeyPatch,
                                                    capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setattr(config, "load", lambda path=None: dataclasses.replace(
        config.Settings(), state_dir="/var/lib/samba/sysvol/.state"))
    assert cli.main(["status"]) == 2
    assert "state_dir" in capsys.readouterr().err


# A failure the module recognises is reported on standard error, not as a traceback.
def test_a_known_failure_is_reported_plainly(monkeypatch: pytest.MonkeyPatch,
                                             capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setattr(topology, "discover", _refuse)
    assert cli.main(["status"]) == 2
    assert "samba-sysvol-replication: no realm" in capsys.readouterr().err


# Stands in for a discovery that cannot reach samba-tool.
def _refuse() -> Topology:
    raise ReplicationError("no realm")
