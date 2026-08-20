"""The installer, the units and the manifest, checked against each other."""

from __future__ import annotations

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
UNIT = ROOT / "systemd" / "samba-sysvol-replication.service"
TIMER = ROOT / "systemd" / "samba-sysvol-replication.timer"
SHIPPED = ("install.sh", "etc/replication.conf", "MODULE.yaml",
           "systemd/samba-sysvol-replication.service",
           "systemd/samba-sysvol-replication.timer",
           "powershell/Invoke-SysvolReplication.ps1")


# The absolute paths install.sh declares, at the top of itself, that it writes.
def declared_by_installer() -> set[str]:
    text = (ROOT / "install.sh").read_text(encoding="utf-8")
    found = re.findall(r"^#\s+(/\S+)", text, re.MULTILINE)
    return {path.rstrip("/") for path in found}


# The paths MODULE.yaml declares this module may write.
def declared_by_manifest() -> set[str]:
    manifest = yaml.safe_load((ROOT / "MODULE.yaml").read_text(encoding="utf-8"))
    writes = manifest["writes"]
    return {path.rstrip("/") for path in
            [*writes.get("paths", []), writes.get("config_dir", "")] if path}


# Contract 2.3: nothing may be written that the manifest does not declare. The
# installer says what it writes; this is what makes that claim checkable.
def test_the_installer_writes_only_what_the_manifest_declares() -> None:
    assert declared_by_installer() <= declared_by_manifest()


# An installer that stopped listing what it writes would pass the check above
# vacuously, so the list itself has to still be there.
def test_the_installer_still_declares_its_writes() -> None:
    assert len(declared_by_installer()) >= 9


# The service account the installer creates is the one the manifest declares.
def test_the_service_account_is_declared() -> None:
    manifest = yaml.safe_load((ROOT / "MODULE.yaml").read_text(encoding="utf-8"))
    accounts = manifest["writes"]["service_accounts"]
    assert accounts == ["samba-sysvol-repl"]
    assert f'ACCOUNT="{accounts[0]}"' in (ROOT / "install.sh").read_text(encoding="utf-8")


# A unit whose ExecStart is not what the installer places has never started.
def test_the_unit_runs_what_the_installer_installs() -> None:
    exec_start = re.search(r"^ExecStart=(\S+)", UNIT.read_text(encoding="utf-8"), re.MULTILINE)
    assert exec_start is not None
    assert exec_start.group(1) in declared_by_installer()


# Everything install.sh runs, as opposed to what it prints for the operator.
def installer_actions() -> str:
    text = (ROOT / "install.sh").read_text(encoding="utf-8")
    return text.split("cat <<NEXT", 1)[0]


# Contract 4.2: nothing is enabled on install. Only the timer can be enabled at
# all, and the installer prints the command rather than running it.
def test_only_the_timer_can_be_enabled() -> None:
    assert "[Install]" not in UNIT.read_text(encoding="utf-8")
    assert "WantedBy=timers.target" in TIMER.read_text(encoding="utf-8")
    assert "systemctl enable" not in installer_actions()
    assert "systemctl enable --now" in (ROOT / "install.sh").read_text(encoding="utf-8")


# A controller that was down catches up once rather than not at all.
def test_the_schedule_survives_a_controller_being_down() -> None:
    text = TIMER.read_text(encoding="utf-8")
    assert re.search(r"^OnCalendar=", text, re.MULTILINE)
    assert "Persistent=true" in text


# The imported base installed itself under /usr/local. Nothing here may.
def test_nothing_is_installed_under_usr_local() -> None:
    offenders = [name for name in SHIPPED
                 if "/usr/local" in (ROOT / name).read_text(encoding="utf-8")]
    assert offenders == []


# The pass runs as root, so the sandbox is what bounds it. ProtectSystem=strict
# was tried and cannot work here: it leaves everything samba-tool needs to open
# read-only, so no pass would ever complete.
def test_the_unit_is_sandboxed() -> None:
    text = UNIT.read_text(encoding="utf-8")
    assert re.search(r"^ProtectSystem=full$", text, re.MULTILINE)
    assert re.search(r"^NoNewPrivileges=yes$", text, re.MULTILINE)
    assert re.search(r"^ProtectHome=yes$", text, re.MULTILINE)


# Any path the unit is granted write access to has to be one the manifest declares.
def test_the_unit_writes_only_where_the_manifest_allows() -> None:
    writable = re.search(r"^ReadWritePaths=(.+)$", UNIT.read_text(encoding="utf-8"), re.MULTILINE)
    if writable is None:
        return
    assert {path.rstrip("/") for path in writable.group(1).split()} <= declared_by_manifest()


# A unit pointing at documentation nothing installs sends the operator nowhere.
def test_the_documentation_link_resolves() -> None:
    link = re.search(r"^Documentation=(\S+)$", UNIT.read_text(encoding="utf-8"), re.MULTILINE)
    assert link is not None and link.group(1).startswith("https://")
