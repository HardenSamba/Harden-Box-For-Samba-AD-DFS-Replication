"""The samba-tool queries that describe the domain this controller belongs to."""

from __future__ import annotations

from samba_sysvol_replication import parsing
from samba_sysvol_replication.commands import capture

SAMBA_TOOL = "/usr/bin/samba-tool"
DC_GROUP = "Domain Controllers"
DC_ROLE = "active directory domain controller"


# Reads one setting out of the running Samba configuration.
def testparm(parameter: str) -> str:
    argv = [SAMBA_TOOL, "testparm", "--suppress-prompt", f"--parameter-name={parameter}"]
    return parsing.testparm_value(capture(argv))


# The Kerberos realm of the domain, which is also its DNS domain name.
def realm() -> str:
    return testparm("realm")


# The role Samba is configured to play on this machine.
def server_role() -> str:
    return testparm("server role")


# The short names of every domain controller the directory knows about.
def controllers() -> list[str]:
    return parsing.controller_names(capture([SAMBA_TOOL, "group", "listmembers", DC_GROUP]))


# The short name of the controller currently holding the PDC emulator role.
def pdc_emulator() -> str:
    return parsing.pdc_emulator_name(capture([SAMBA_TOOL, "fsmo", "show"]))
