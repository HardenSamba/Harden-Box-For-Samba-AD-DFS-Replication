"""Command line entry point."""

from __future__ import annotations

import json
import logging
import sys
from configparser import Error as ConfigError

from samba_sysvol_replication import arguments, config, hostkeys, layout, plan
from samba_sysvol_replication import runner, sambatool, topology, trust
from samba_sysvol_replication.config import Settings
from samba_sysvol_replication.errors import ReplicationError


# Prints what this controller sees of the domain and of its own configuration.
def status(settings: Settings) -> int:
    found = topology.discover()
    print(f"realm        {found.realm}")
    print(f"controller   {found.local}")
    print(f"initiator    {found.initiator}")
    print(f"peers        {', '.join(found.peers()) or 'none'}")
    print(f"drives pass  {'yes' if found.drives_replication() else 'no'}")
    print(f"known hosts  {settings.known_hosts}")
    print(f"state        {settings.state_dir}")
    return 0


# Prints the transfers a run would make, and changes nothing.
def show_plan(settings: Settings) -> int:
    plans = plan.build(settings, topology.discover())
    print(json.dumps([item.as_dict() for item in plans], indent=1))
    return 0


# Records a peer's host keys, refusing anything but the fingerprints that were
# expected, and recording them under the name a pass will look them up by.
def trust_peer(settings: Settings, peer: str, expected: list[str], assume_yes: bool) -> int:
    if assume_yes and not expected:
        raise ReplicationError("--yes records a key unseen; give the expected --expect SHA256:...")
    address = layout.resolve(settings, sambatool.realm(), peer)
    offered = [line for line in trust.scan(settings, address)
               if not expected or hostkeys.fingerprint(line) in expected]
    if not offered:
        raise ReplicationError(f"{address} offered no key matching {', '.join(expected)}")
    changed = hostkeys.conflicts(trust.recorded(settings), offered)
    if changed:
        raise ReplicationError(
            f"{address} presents a changed host key; remove {changed[0]!r} first")
    fresh = hostkeys.additions(trust.recorded(settings), offered)
    for line in fresh:
        print(f"{address} {line.split()[1]} {hostkeys.fingerprint(line)}")
    if fresh and (assume_yes or input("record these keys? [y/N] ").strip().lower() == "y"):
        trust.record(settings, fresh)
    return 0


# Parses arguments and dispatches to a subcommand.
def main(argv: list[str] | None = None) -> int:
    args = arguments.build_parser().parse_args(argv)
    logging.basicConfig(format="%(message)s", level=logging.INFO, stream=sys.stdout)
    try:
        settings = config.load(args.config)
        layout.check(settings)
        if args.command == "status":
            return status(settings)
        if args.command == "plan":
            return show_plan(settings)
        if args.command == "trust":
            return trust_peer(settings, args.peer, args.expect, args.yes)
        return runner.replicate(settings)
    except (ReplicationError, ConfigError, OSError) as exc:
        print(f"samba-sysvol-replication: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
