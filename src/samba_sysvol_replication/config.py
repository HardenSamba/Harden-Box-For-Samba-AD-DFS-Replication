"""The module configuration, read from the directory the manifest declares."""

from __future__ import annotations

from configparser import ConfigParser
from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping

from samba_sysvol_replication.errors import ReplicationError

CONFIG_DIR = "/etc/hardensamba/samba-sysvol-replication"
CONFIG_FILE = f"{CONFIG_DIR}/replication.conf"
SECTION = "replication"
PEERS = "peers"
TRUE = ("1", "true", "yes", "on")
FALSE = ("0", "false", "no", "off")


# Everything a replication pass needs, with the defaults a fresh install ships.
@dataclass(frozen=True)
class Settings:
    sysvol_dir: str = "/var/lib/samba/sysvol"
    ssh_user: str = "samba-sysvol-repl"
    ssh_key: str = f"{CONFIG_DIR}/id_ed25519"
    known_hosts: str = f"{CONFIG_DIR}/known_hosts"
    ssh_port: int = 22
    connect_timeout: int = 10
    remote_rsync: str = "/usr/bin/sudo -n /usr/bin/rsync"
    pwsh: str = "/usr/bin/pwsh"
    driver: str = "/usr/share/samba-sysvol-replication/Invoke-SysvolReplication.ps1"
    state_dir: str = "/var/lib/samba-sysvol-replication"
    pass_timeout: int = 900
    ntacl_check: bool = True
    addresses: tuple[tuple[str, str], ...] = field(default_factory=tuple)


# Reads a whole-number setting, naming the key when the value is not one.
def integer(values: Mapping[str, str], key: str, default: int) -> int:
    raw = values.get(key)
    if raw is None:
        return default
    try:
        return int(raw.strip())
    except ValueError as exc:
        raise ReplicationError(f"{key} must be a whole number, not {raw!r}") from exc


# Reads a yes-or-no setting, refusing a value that is neither rather than reading
# it as no and quietly turning something off.
def boolean(values: Mapping[str, str], key: str, default: bool) -> bool:
    raw = values.get(key)
    if raw is None:
        return default
    text = raw.strip().lower()
    if text in TRUE:
        return True
    if text in FALSE:
        return False
    raise ReplicationError(f"{key} must be true or false, not {raw!r}")


# Overlays the values an administrator set onto the shipped defaults.
def from_mapping(values: Mapping[str, str],
                 addresses: tuple[tuple[str, str], ...]) -> Settings:
    base = Settings()
    return Settings(
        sysvol_dir=values.get("sysvol_dir", base.sysvol_dir),
        ssh_user=values.get("ssh_user", base.ssh_user),
        ssh_key=values.get("ssh_key", base.ssh_key),
        known_hosts=values.get("known_hosts", base.known_hosts),
        ssh_port=integer(values, "ssh_port", base.ssh_port),
        connect_timeout=integer(values, "connect_timeout", base.connect_timeout),
        remote_rsync=values.get("remote_rsync", base.remote_rsync),
        pwsh=values.get("pwsh", base.pwsh),
        driver=values.get("driver", base.driver),
        state_dir=values.get("state_dir", base.state_dir),
        pass_timeout=integer(values, "pass_timeout", base.pass_timeout),
        ntacl_check=boolean(values, "ntacl_check", base.ntacl_check),
        addresses=addresses,
    )


# Loads the configuration file, falling back to the defaults when it is absent.
def load(path: Path | None = None) -> Settings:
    target = path if path is not None else Path(CONFIG_FILE)
    parser = ConfigParser()
    if target.is_file():
        parser.read(target, encoding="utf-8")
    addresses = tuple((key.strip().lower(), value.strip())
                      for key, value in parser[PEERS].items()) if parser.has_section(PEERS) \
        else ()
    if not parser.has_section(SECTION):
        return Settings(addresses=addresses)
    return from_mapping(parser[SECTION], addresses)
