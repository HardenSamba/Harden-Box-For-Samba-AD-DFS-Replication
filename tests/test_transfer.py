"""The rsync and ssh command lines, which are where the safety properties live."""

from __future__ import annotations

from samba_sysvol_replication import ssh, transfer
from samba_sysvol_replication.config import Settings

SETTINGS = Settings()
ADDRESS = "dc2.example.com"
EXCLUDE = "/var/lib/samba-sysvol-replication/exclude-dc2.txt"


# The two rsync command lines one pass with a peer is made of.
def pass_steps() -> tuple[tuple[str, ...], ...]:
    return transfer.steps(SETTINGS, ADDRESS, EXCLUDE)


# An unknown or changed peer host key must fail the pass rather than be accepted.
def test_host_key_checking_is_strict() -> None:
    options = ssh.ssh_options(SETTINGS)
    assert "StrictHostKeyChecking=yes" in options
    assert "StrictHostKeyChecking=no" not in options


# Only the file the module pins is consulted, so a system-wide entry cannot authorise a peer.
def test_only_the_pinned_known_hosts_file_is_consulted() -> None:
    options = ssh.ssh_options(SETTINGS)
    assert f"UserKnownHostsFile={SETTINGS.known_hosts}" in options
    assert "GlobalKnownHostsFile=/dev/null" in options
    assert "UserKnownHostsFile=/dev/null" not in options


# A pass must never wait for a passphrase or a password prompt on a timer run.
def test_the_transport_never_prompts() -> None:
    assert "BatchMode=yes" in ssh.ssh_options(SETTINGS)


# An unreachable peer must fail rather than hang, or one dead controller starves the rest.
def test_an_unreachable_peer_gives_up() -> None:
    options = " ".join(ssh.ssh_options(SETTINGS))
    assert f"ConnectTimeout={SETTINGS.connect_timeout}" in options
    assert "ServerAliveInterval=" in options and "ServerAliveCountMax=" in options
    for step in pass_steps():
        assert f"--timeout={transfer.IO_TIMEOUT}" in step


# Every rsync invocation carries the ssh options, not just the first.
def test_every_step_carries_the_ssh_options() -> None:
    for step in pass_steps():
        assert ssh.remote_shell(SETTINGS) in step


# The Windows security descriptors live in the ACLs and the extended attributes.
def test_acls_and_extended_attributes_are_preserved() -> None:
    for step in pass_steps():
        assert "--acls" in step and "--xattrs" in step and "--archive" in step


# Deletions are not propagated yet, so no invocation may carry a delete flag.
def test_no_step_deletes_on_the_far_side() -> None:
    for step in pass_steps():
        assert not [flag for flag in step if flag.startswith("--delete")]


# Both directions must honour the same exclusions, or one of them undoes a deletion.
def test_both_directions_read_the_same_exclusions() -> None:
    for step in pass_steps():
        assert step[step.index("--exclude-from") + 1] == EXCLUDE


# Identifier mapping is allocated per controller, so ownership travels by name.
def test_ownership_travels_by_name() -> None:
    for step in pass_steps():
        assert "--numeric-ids" not in step


# This controller writes before it reads, so it wins a tie on equal timestamps,
# which is where the initiator's copy is the one an administrator edited.
def test_a_pass_writes_before_it_reads() -> None:
    push, pull = pass_steps()
    assert push[-1].startswith(f"{SETTINGS.ssh_user}@{ADDRESS}:")
    assert pull[-2].startswith(f"{SETTINGS.ssh_user}@{ADDRESS}:")


# Both ends address the same share, with the trailing slash that copies contents.
def test_both_ends_address_the_sysvol_share() -> None:
    local, remote = transfer.endpoints(SETTINGS, ADDRESS)
    assert local == "/var/lib/samba/sysvol/"
    assert remote == f"{SETTINGS.ssh_user}@{ADDRESS}:/var/lib/samba/sysvol/"


# The far side needs privilege the login account does not have, and asks for it explicitly.
def test_the_far_side_rsync_is_named() -> None:
    for step in pass_steps():
        assert step[step.index("--rsync-path") + 1] == SETTINGS.remote_rsync
