"""Asking Samba whether the SYSVOL security descriptors are still what it expects."""

from __future__ import annotations

from samba_sysvol_replication import ssh
from samba_sysvol_replication.commands import execute
from samba_sysvol_replication.config import Settings

SAMBA_TOOL = "/usr/bin/samba-tool"
NTACL_CHECK = (SAMBA_TOOL, "ntacl", "sysvolcheck")


# The check as it runs on this controller.
def local_argv() -> list[str]:
    return list(NTACL_CHECK)


# The check as it runs on a peer, through the same restricted account as the transfer.
def remote_argv(settings: Settings, address: str) -> list[str]:
    return [ssh.SSH_BINARY, *ssh.ssh_options(settings),
            f"{settings.ssh_user}@{address}", "sudo", "-n", *NTACL_CHECK]


# Runs one check and reports whether Samba is satisfied.
def check(settings: Settings, argv: list[str]) -> tuple[bool, str]:
    completed = execute(argv, settings.pass_timeout)
    detail = completed.stderr.strip() or completed.stdout.strip() or "no output"
    return completed.returncode == 0, detail
