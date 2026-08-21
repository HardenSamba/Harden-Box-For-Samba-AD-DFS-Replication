"""Handing one peer's plan to a driver process of its own, and reading its report."""

from __future__ import annotations

import dataclasses
import json
import os
import subprocess
from pathlib import Path

import pytest

from samba_sysvol_replication import driver
from samba_sysvol_replication.config import Settings
from samba_sysvol_replication.errors import ReplicationError
from samba_sysvol_replication.plan import PeerPlan

PLAN = PeerPlan(peer="dc2", address="dc2.example.com",
                steps=(("/usr/bin/rsync", "--archive", "a/", "b/"),))


# Settings pointing at a temporary state directory and a driver that exists.
def settings_in(tmp_path: Path) -> Settings:
    driver_file = tmp_path / "Invoke-SysvolReplication.ps1"
    driver_file.write_text("exit 0\n", encoding="utf-8")
    return dataclasses.replace(Settings(), state_dir=str(tmp_path / "state"),
                               driver=str(driver_file))


# Builds the process result a finished driver would have returned.
def finished(stdout: str, returncode: int = 0) -> subprocess.CompletedProcess[str]:
    return subprocess.CompletedProcess(args=["pwsh"], returncode=returncode,
                                       stdout=stdout, stderr="")


# The plan the driver reads is the plan that was built, verbatim.
def test_the_written_plan_is_the_plan(tmp_path: Path) -> None:
    written = driver.write_plan(settings_in(tmp_path), PLAN)
    assert json.loads(written.read_text(encoding="utf-8")) == PLAN.as_dict()


# Each peer's plan is a file of its own, so peers never share one.
def test_each_peer_has_its_own_plan_file(tmp_path: Path) -> None:
    settings = settings_in(tmp_path)
    assert driver.plan_path(settings, "dc2") != driver.plan_path(settings, "dc3")


# The state directory holds operational detail and is not for other users to read.
@pytest.mark.skipif(os.name != "posix", reason="POSIX modes are only meaningful on POSIX")
def test_the_plan_is_written_out_of_reach(tmp_path: Path) -> None:
    written = driver.write_plan(settings_in(tmp_path), PLAN)
    assert written.stat().st_mode & 0o777 == 0o600
    assert written.parent.stat().st_mode & 0o777 == 0o700


# The driver runs without a profile and without asking anybody anything.
def test_the_driver_runs_unattended(tmp_path: Path) -> None:
    argv = driver.driver_argv(settings_in(tmp_path), Path("/tmp/plan.json"))
    assert "-NoProfile" in argv and "-NonInteractive" in argv
    assert argv[-2:] == ["-PlanPath", str(Path("/tmp/plan.json"))]


# A missing driver is reported as such, not as a failed replication.
def test_a_missing_driver_is_named(tmp_path: Path) -> None:
    settings = dataclasses.replace(settings_in(tmp_path), driver=str(tmp_path / "absent.ps1"))
    with pytest.raises(ReplicationError, match="driver is missing"):
        driver.run(settings, PLAN)


# The report is what the run is judged on, so it is read rather than guessed at.
def test_the_report_is_read() -> None:
    assert driver.report(finished('{"failed": 24, "peer": "dc2"}'))["failed"] == 24


# A driver that died before printing anything must be reported as that, with its
# diagnostic, rather than as a replication that simply failed.
def test_a_driver_that_printed_nothing_is_named() -> None:
    with pytest.raises(ReplicationError, match="no usable report"):
        driver.report(finished("", returncode=1))


# Output that is not an object is refused rather than read as a result.
def test_a_report_that_is_not_an_object_is_refused() -> None:
    with pytest.raises(ReplicationError, match="not an object"):
        driver.report(finished("[1, 2]"))
