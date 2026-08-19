# samba-sysvol-replication

> Multi-master SYSVOL replication across Samba domain controllers.

## Status

Early development. Not ready for production use.

## What it does

Keeps the SYSVOL share consistent across every controller in the domain, with conflict resolution and a verification pass that reports divergence.

## Why it exists

Directory replication does not carry SYSVOL. Samba has no DFS-R, so Group Policy and logon scripts silently drift apart between controllers. This is the single most common multi-controller failure.

## In scope

- Bidirectional replication between two or more controllers
- Conflict detection and a documented resolution rule
- A verification mode that reports divergence without changing anything
- Metrics a monitoring system can consume

## Out of scope

- Replication with a Windows controller. Doing so would require implementing the Microsoft file replication protocol, which is out of scope: replication here works between Samba controllers running this module only.

## Requirements

- A running Samba AD domain
- Debian packages: `rsync`, `openssh-client`

This module installs on: domain-controller.

## Upstream

Derived from [futur-tech-osync-sysvol](https://github.com/Futur-Tech/futur-tech-osync-sysvol), licensed BSD-3-Clause.

Divergence: Conflict resolution, consistency verification, Debian packaging, observability.

## Contract

This module follows the [HardenSamba module contract](https://github.com/HardenSamba/hardensamba-modulekit). Run `modulekit validate .` before opening a pull request.
