"""What an rsync exit status means for the run that produced it."""

from __future__ import annotations

TOLERATED = {
    0: "complete",
    24: "complete; some files vanished before they could be transferred",
}
KNOWN = {
    23: "partial transfer: some files could not be transferred",
    30: "timed out waiting for the peer",
    255: "the ssh connection to the peer failed",
    126: "the driver refused a step: its program is not on the plan's allow list",
    127: "the driver could not start a step: the program is missing",
    125: "the driver hit an internal error while running a step",
}


# True when the transfer left both sides consistent, however routine the noise.
def succeeded(code: int) -> bool:
    return code in TOLERATED


# An operator-readable reading of an exit status.
def describe(code: int) -> str:
    if code in TOLERATED:
        return TOLERATED[code]
    return KNOWN.get(code, f"rsync or the driver exited {code}")
