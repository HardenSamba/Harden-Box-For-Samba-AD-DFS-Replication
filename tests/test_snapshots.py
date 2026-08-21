"""What a pass must leave alone, which is what stops it undoing a deletion."""

from __future__ import annotations

from pathlib import Path

from samba_sysvol_replication import snapshots
from samba_sysvol_replication.config import Settings

BOTH = {"example.com", "example.com/Policies/GPT.INI"}


# With no memory of a previous pass, everything present is free to move.
def test_a_first_run_excludes_nothing() -> None:
    assert snapshots.excluded(set(), BOTH, BOTH) == []


# A path both sides still hold is ordinary content and keeps replicating.
def test_a_path_on_both_sides_is_not_excluded() -> None:
    assert snapshots.excluded(BOTH, BOTH, BOTH) == []


# A path that was known and has since gone from one side is a deletion nobody has
# propagated. A plain bidirectional copy would put it back; this is what stops it.
def test_a_path_deleted_on_one_side_is_excluded() -> None:
    remote = BOTH - {"example.com/Policies/GPT.INI"}
    assert snapshots.excluded(BOTH, BOTH, remote) == ["/example.com/Policies/GPT.INI"]


# A path deleted on both sides is already agreed upon and is left alone too.
def test_a_path_deleted_everywhere_is_excluded() -> None:
    assert snapshots.excluded(BOTH, set(), set()) == sorted(f"/{path}" for path in BOTH)


# A file an administrator has just created is not in the previous listing, so it
# replicates: the rule must not mistake new content for a deletion.
def test_a_new_path_still_replicates() -> None:
    fresh = BOTH | {"example.com/Policies/new.pol"}
    assert snapshots.excluded(BOTH, fresh, BOTH) == []


# The exclusion is stable: the next run remembers the union, so a deletion stays
# excluded instead of being resurrected on the following pass.
def test_an_exclusion_survives_the_next_run() -> None:
    remote = BOTH - {"example.com/Policies/GPT.INI"}
    remembered = BOTH | remote
    assert snapshots.excluded(remembered, BOTH, remote) == ["/example.com/Policies/GPT.INI"]


# rsync matches a leading slash against the root of the transfer, not the filesystem,
# so anchoring is what keeps an exclusion from matching a same-named file elsewhere.
def test_exclusions_are_anchored_to_the_transfer_root() -> None:
    assert all(line.startswith("/") for line in snapshots.excluded(BOTH, set(), BOTH))


# rsync reads the exclusion file as patterns, so a file whose name happens to
# contain a wildcard must be escaped or it excludes something else entirely.
def test_a_name_holding_a_wildcard_is_escaped() -> None:
    previous = {"example.com/scripts/report[1].txt", "example.com/a*b"}
    assert snapshots.excluded(previous, previous, set()) == [
        r"/example.com/a\*b", r"/example.com/scripts/report\[1].txt"]


# Each peer pair remembers separately, so one peer's divergence is not another's.
def test_each_peer_has_its_own_memory() -> None:
    settings = Settings()
    assert snapshots.snapshot_path(settings, "dc2") != snapshots.snapshot_path(settings, "dc3")
    assert snapshots.exclude_path(settings, "dc2") != snapshots.snapshot_path(settings, "dc2")


# What is written is what is read back, sorted, so a run is reproducible.
def test_what_is_written_is_read_back(tmp_path: Path) -> None:
    target = tmp_path / "state" / "seen-dc2.txt"
    snapshots.write(target, BOTH)
    assert snapshots.read(target) == BOTH


# A peer never replicated with yet has an empty memory rather than an error.
def test_an_unknown_peer_reads_as_empty(tmp_path: Path) -> None:
    assert snapshots.read(tmp_path / "absent.txt") == set()
