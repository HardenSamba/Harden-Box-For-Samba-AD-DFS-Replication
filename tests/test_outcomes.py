"""Reading an rsync exit status, which decides whether a run passed."""

from __future__ import annotations

from samba_sysvol_replication import outcomes


# A clean transfer is a success.
def test_zero_is_a_success() -> None:
    assert outcomes.succeeded(0)


# Files disappearing from a live share while it is read is routine, not a failure:
# SYSVOL is being written by Samba throughout the pass.
def test_vanished_files_are_tolerated() -> None:
    assert outcomes.succeeded(24)
    assert "vanished" in outcomes.describe(24)


# A partial transfer means SYSVOL is not consistent, which is the thing this
# module exists to report, so it fails the run rather than being smoothed over.
def test_a_partial_transfer_fails_the_run() -> None:
    assert not outcomes.succeeded(23)
    assert "partial" in outcomes.describe(23)


# A refused connection is named, because that is what a wrong host key looks like.
def test_a_failed_connection_is_named() -> None:
    assert not outcomes.succeeded(255)
    assert "ssh" in outcomes.describe(255)


# The driver reports its own refusals through the same channel, so they must read
# as what they are rather than as a transfer that went wrong.
def test_the_driver_s_own_refusals_are_named() -> None:
    assert "allow list" in outcomes.describe(126)
    assert "missing" in outcomes.describe(127)
    assert "internal error" in outcomes.describe(125)
    assert not any(outcomes.succeeded(code) for code in (125, 126, 127))


# An unknown status is still reported with its number rather than swallowed.
def test_an_unknown_status_is_still_reported() -> None:
    assert "17" in outcomes.describe(17)
    assert not outcomes.succeeded(17)
