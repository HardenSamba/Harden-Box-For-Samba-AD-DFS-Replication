"""Reading and comparing the peer host keys that authorise a transfer."""

from __future__ import annotations

import base64
import hashlib

from samba_sysvol_replication.errors import ReplicationError


# The OpenSSH SHA256 fingerprint of one known_hosts entry.
def fingerprint(line: str) -> str:
    fields = line.split()
    if len(fields) < 3:
        raise ReplicationError(f"not a host key entry: {line!r}")
    try:
        blob = base64.b64decode(fields[2], validate=True)
    except ValueError as exc:
        raise ReplicationError(f"host key entry carries no usable key: {line!r}") from exc
    return "SHA256:" + base64.b64encode(hashlib.sha256(blob).digest()).decode().rstrip("=")


# The host names one entry speaks for, with the bracketed port form reduced to the name.
def host_patterns(field: str) -> list[str]:
    hosts: list[str] = []
    for entry in field.split(","):
        name = entry.strip().lower()
        if name.startswith("[") and "]" in name:
            name = name[1:name.index("]")]
        if name:
            hosts.append(name)
    return hosts


# Every host and algorithm pair an entry claims, which is what makes two entries rivals.
def identities(line: str) -> list[tuple[str, str]]:
    fields = line.split()
    if len(fields) < 3:
        raise ReplicationError(f"not a host key entry: {line!r}")
    return [(host, fields[1].lower()) for host in host_patterns(fields[0])]


# The recorded entries an offered key would replace rather than join.
def conflicts(known: list[str], offered: list[str]) -> list[str]:
    recorded = {claim: line for line in known for claim in identities(line)}
    clashing: list[str] = []
    for line in offered:
        rivals = [recorded[claim] for claim in identities(line) if claim in recorded]
        clashing += [rival for rival in rivals if rival.split()[2] != line.split()[2]]
    return sorted(set(clashing))


# The offered entries that are not recorded yet, in the order they were offered.
def additions(known: list[str], offered: list[str]) -> list[str]:
    recorded = {line.strip() for line in known}
    return [line for line in offered if line.strip() not in recorded]
