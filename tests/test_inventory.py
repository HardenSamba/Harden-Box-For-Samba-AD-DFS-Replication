"""Reading what a side of a pass holds out of an rsync listing."""

from __future__ import annotations

from conftest import fixture
from samba_sysvol_replication import inventory, transfer
from samba_sysvol_replication.config import Settings

SETTINGS = Settings()


# Every file, directory and link in the listing is a path the pass knows about.
def test_the_listing_becomes_a_set_of_paths() -> None:
    paths = inventory.parse_paths(fixture("rsync-list-only.txt"))
    assert "example.com/Policies/{31B2F340-016D-11D2-945F-00C04FB984F9}/GPT.INI" in paths
    assert "example.com/Policies" in paths


# The root of the transfer is not a path that can be deleted, and is not listed.
def test_the_root_entry_is_dropped() -> None:
    assert "." not in inventory.parse_paths(fixture("rsync-list-only.txt"))


# rsync's own chatter is not a file, however much it looks like a line.
def test_progress_lines_are_not_paths() -> None:
    assert "receiving" not in " ".join(inventory.parse_paths(fixture("rsync-list-only.txt")))


# SYSVOL holds logon scripts whose names contain spaces; the whole name is the path.
def test_a_name_with_spaces_survives() -> None:
    assert "example.com/scripts/logon with spaces.bat" in inventory.parse_paths(
        fixture("rsync-list-only.txt"))


# A symbolic link is a path in its own right; where it points is not.
def test_a_link_is_recorded_without_its_target() -> None:
    paths = inventory.parse_paths(fixture("rsync-list-only.txt"))
    assert "example.com/scripts/legacy" in paths
    assert "../legacy" not in paths


# Listing must change nothing, so it asks rsync for a listing and nothing else.
def test_listing_transfers_nothing() -> None:
    argv = inventory.list_argv(SETTINGS, "/var/lib/samba/sysvol/")
    assert "--list-only" in argv
    assert not [flag for flag in argv if flag.startswith("--delete")]


# The listing and the transfer must agree on what counts as a path, or a kind of
# file the transfer moves is never protected against being resurrected.
def test_the_listing_walks_the_tree_the_way_the_transfer_does() -> None:
    argv = inventory.list_argv(SETTINGS, "/var/lib/samba/sysvol/")
    assert "--archive" in argv
    assert "--archive" in transfer.rsync_argv(SETTINGS, "a/", "b/", "x.txt")


# The peer is listed over the same authenticated transport as the transfer itself.
def test_listing_a_peer_uses_the_same_transport() -> None:
    argv = inventory.list_argv(SETTINGS, "user@dc2.example.com:/var/lib/samba/sysvol/")
    assert "StrictHostKeyChecking=yes" in " ".join(argv)
