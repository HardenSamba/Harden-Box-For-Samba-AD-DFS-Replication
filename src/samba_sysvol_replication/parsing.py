"""Parsers for the samba-tool output this module reads."""

from __future__ import annotations

import re

from samba_sysvol_replication.errors import ReplicationError

PDC_ROLE = "PdcEmulationMasterRole"
_PDC_OWNER = re.compile(r"^\s*" + PDC_ROLE + r"\s+owner:\s*(?P<dn>.+?)\s*$", re.MULTILINE)
_SERVER_CN = re.compile(r"CN=NTDS Settings,\s*CN=(?P<name>[^,]+)", re.IGNORECASE)


# The short name of a controller, however the directory or the host spelled it.
def short_name(value: str) -> str:
    return value.strip().rstrip("$").split(".")[0].lower()


# Returns the value samba-tool testparm printed for a single parameter.
def testparm_value(output: str) -> str:
    lines = [line.strip() for line in output.splitlines() if line.strip()]
    if not lines:
        raise ReplicationError("samba-tool testparm printed no value")
    return lines[-1].lower()


# Turns the Domain Controllers group membership into short controller names.
def controller_names(output: str) -> list[str]:
    names = {short_name(line) for line in output.splitlines() if line.strip()}
    return sorted(name for name in names if name)


# Reads the controller holding the PDC emulator role out of samba-tool fsmo show.
def pdc_emulator_name(output: str) -> str:
    owner = _PDC_OWNER.search(output)
    if owner is None:
        raise ReplicationError(f"{PDC_ROLE} is absent from the samba-tool fsmo show output")
    server = _SERVER_CN.search(owner.group("dn"))
    if server is None:
        raise ReplicationError(f"{PDC_ROLE} owner {owner.group('dn')!r} names no server")
    return short_name(server.group("name"))
