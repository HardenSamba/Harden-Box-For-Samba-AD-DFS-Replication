"""Configuration loading: shipped defaults, administrator overrides, bad values."""

from __future__ import annotations

from pathlib import Path

import pytest

from samba_sysvol_replication import config
from samba_sysvol_replication.errors import ReplicationError


# Writes a configuration file and returns its path.
def written(tmp_path: Path, text: str) -> Path:
    target = tmp_path / "replication.conf"
    target.write_text(text, encoding="utf-8")
    return target


# An absent configuration file leaves the module on the defaults it ships with.
def test_load_without_a_file_uses_the_defaults(tmp_path: Path) -> None:
    assert config.load(tmp_path / "absent.conf") == config.Settings()


# A file without the expected section is treated as an unconfigured install.
def test_load_ignores_a_file_without_the_section(tmp_path: Path) -> None:
    assert config.load(written(tmp_path, "[other]\nssh_user = wrong\n")) == config.Settings()


# Every key an administrator sets overrides the default and nothing else changes.
def test_load_applies_the_administrator_overrides(tmp_path: Path) -> None:
    loaded = config.load(written(tmp_path, "[replication]\nssh_user = repl\nssh_port = 2222\n"))
    assert (loaded.ssh_user, loaded.ssh_port) == ("repl", 2222)
    assert loaded.sysvol_dir == config.Settings().sysvol_dir


# A domain whose controllers are not named after the realm can give each address.
def test_load_reads_the_peer_addresses(tmp_path: Path) -> None:
    loaded = config.load(written(tmp_path, "[peers]\nDC2 = dc2.ad.example.com\n"))
    assert loaded.addresses == (("dc2", "dc2.ad.example.com"),)


# The health check is on unless an administrator deliberately turns it off.
def test_the_health_check_is_on_by_default(tmp_path: Path) -> None:
    assert config.load(tmp_path / "absent.conf").ntacl_check is True
    assert config.load(written(tmp_path, "[replication]\nntacl_check = no\n")).ntacl_check is False


# The declared configuration directory is the one the manifest says the module owns.
def test_the_config_file_lives_in_the_declared_directory() -> None:
    assert config.CONFIG_DIR == "/etc/hardensamba/samba-sysvol-replication"
    assert config.CONFIG_FILE.startswith(config.CONFIG_DIR + "/")


# Nothing the module reads or writes may sit under /usr/local, as the imported base did.
def test_no_default_path_lives_under_usr_local() -> None:
    defaults = config.Settings()
    values = [defaults.sysvol_dir, defaults.ssh_key, defaults.known_hosts,
              defaults.driver, defaults.state_dir, config.CONFIG_FILE]
    assert not [value for value in values if value.startswith("/usr/local")]


# Builds a configuration file holding one setting of the replication section.
def one_setting(tmp_path: Path, key: str, value: str) -> Path:
    return written(tmp_path, "[replication]\n" + f"{key} = {value}\n")


# A value that is neither true nor false must not read as false: the health check
# is the one thing that says the security descriptors survived a pass, and turning
# it off by typo, while the unit stays green, is the worst way to lose it. An
# inline comment is the likeliest way in, since the shipped file is full of them.
@pytest.mark.parametrize("value", ["enabled", "Y", "", "true  # keep this on"])
def test_a_health_check_setting_that_is_neither_is_refused(tmp_path: Path,
                                                           value: str) -> None:
    with pytest.raises(ReplicationError, match="ntacl_check"):
        config.load(one_setting(tmp_path, "ntacl_check", value))


# Every spelling an administrator is likely to reach for is understood.
@pytest.mark.parametrize("value", ["false", "no", "off", "0"])
def test_the_usual_spellings_of_no_are_understood(tmp_path: Path, value: str) -> None:
    assert config.load(one_setting(tmp_path, "ntacl_check", value)).ntacl_check is False


# And the same for the ones that mean yes.
@pytest.mark.parametrize("value", ["true", "YES", "on", "1"])
def test_the_usual_spellings_of_yes_are_understood(tmp_path: Path, value: str) -> None:
    assert config.load(one_setting(tmp_path, "ntacl_check", value)).ntacl_check is True


# A port that is not a number is reported against its key rather than crashing later.
def test_a_non_numeric_port_names_the_key(tmp_path: Path) -> None:
    with pytest.raises(ReplicationError, match="ssh_port"):
        config.load(written(tmp_path, "[replication]\nssh_port = ssh\n"))
