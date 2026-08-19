"""The command line surface, kept apart from what the commands do."""

from __future__ import annotations

import argparse
from pathlib import Path

from samba_sysvol_replication import __version__

PROG = "samba-sysvol-replication"


# Builds the parser for every subcommand this module answers to.
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog=PROG, description="Multi-master SYSVOL replication across Samba domain controllers.")
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("--config", type=Path, default=None,
                        help="read this configuration file instead of the installed one")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("status", help="report the domain and the configuration this controller sees")
    sub.add_parser("plan", help="print the transfers a run would make, and change nothing")
    sub.add_parser("replicate", help="run one replication pass, as the systemd unit does")
    trust = sub.add_parser("trust", help="record the host keys a peer presents")
    trust.add_argument("peer", help="the short name or address of the other controller")
    trust.add_argument("--expect", action="append", default=[], metavar="SHA256:...",
                       help="record only a key with this fingerprint; may be repeated")
    trust.add_argument("--yes", action="store_true",
                       help="record without asking, which requires --expect")
    return parser
