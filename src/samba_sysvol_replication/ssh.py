"""The ssh transport options every replication pass uses."""

from __future__ import annotations

import shlex

from samba_sysvol_replication.config import Settings

SSH_BINARY = "/usr/bin/ssh"
ALIVE_INTERVAL = "15"
ALIVE_COUNT = "4"


# The ssh options that authenticate the peer, never prompt, and give up rather than hang.
def ssh_options(settings: Settings) -> list[str]:
    return [
        "-o", "BatchMode=yes",
        "-o", "StrictHostKeyChecking=yes",
        "-o", f"UserKnownHostsFile={settings.known_hosts}",
        "-o", "GlobalKnownHostsFile=/dev/null",
        "-o", "IdentitiesOnly=yes",
        "-o", "HashKnownHosts=no",
        "-o", f"ConnectTimeout={settings.connect_timeout}",
        "-o", f"ServerAliveInterval={ALIVE_INTERVAL}",
        "-o", f"ServerAliveCountMax={ALIVE_COUNT}",
        "-i", settings.ssh_key,
        "-p", str(settings.ssh_port),
    ]


# The remote shell command line rsync is told to use for every transfer.
def remote_shell(settings: Settings) -> str:
    return shlex.join([SSH_BINARY, *ssh_options(settings)])
