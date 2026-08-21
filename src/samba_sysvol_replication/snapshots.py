"""What each peer pair held last time, and what must therefore not move."""

from __future__ import annotations

from pathlib import Path

from samba_sysvol_replication.config import Settings

WILDCARDS = ("\\", "*", "?", "[")


# Where the paths seen at the last attempted pass with a peer are remembered.
def snapshot_path(settings: Settings, peer: str) -> Path:
    return Path(settings.state_dir) / f"seen-{peer}.txt"


# Where the paths this pass must leave alone are written for rsync to read.
def exclude_path(settings: Settings, peer: str) -> Path:
    return Path(settings.state_dir) / f"exclude-{peer}.txt"


# Reads a recorded set of paths, treating an absent file as an empty one.
def read(path: Path) -> set[str]:
    if not path.is_file():
        return set()
    return {line.strip() for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()}


# Writes a set of paths, creating the state directory out of reach of other users.
def write(path: Path, values: list[str] | set[str]) -> None:
    path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    path.write_text("".join(f"{value}\n" for value in sorted(values)), encoding="utf-8")


# The anchored rsync patterns for paths that were known and are now on one side only:
# a deletion nobody has propagated yet, which a plain copy would undo. rsync reads
# these as patterns, so a name holding a wildcard character is escaped into a literal.
def excluded(previous: set[str], local: set[str], remote: set[str]) -> list[str]:
    patterns = []
    for path in sorted(previous - (local & remote)):
        for wildcard in WILDCARDS:
            path = path.replace(wildcard, "\\" + wildcard)
        patterns.append(f"/{path}")
    return patterns
