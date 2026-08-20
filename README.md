# samba-sysvol-replication

> Multi-master SYSVOL replication across Samba domain controllers.

**Requires: a running Samba Active Directory domain controller, on Debian
stable.**

Active Directory replication carries the directory, not the SYSVOL share. Samba
has no DFS-R, so the Group Policy files and logon scripts that live in
`/var/lib/samba/sysvol` drift apart between controllers, and clients start
applying different policy depending on which controller they happened to reach.
Anybody running more than one Samba domain controller has this problem, and it
is the most common way a multi-controller Samba domain fails.

This module keeps that share consistent: a systemd timer, a plan, and a
replication pass that authenticates the peer it talks to.

## Status

Early development, version 0.1.0. **Not ready for production use, and never yet
run against a live domain.**

What works today, offline-tested only:

- Domain discovery: the realm, the controllers, and which of them holds the PDC
  emulator role. Any number of controllers, not the two the imported base
  insisted on.
- A replication pass between the PDC emulator and every other controller, over
  SSH, preserving POSIX ACLs and extended attributes.
- Host key verification that fails a pass rather than trusting whatever answers.
- Protection against the failure a naive two-way copy causes: a file deleted on
  one controller is not put back by the next pass.
- `samba-tool ntacl sysvolcheck` on both sides after each pass, and a unit that
  fails when Samba is not satisfied.
- A systemd service and timer, shipped disabled.

What is **not** built yet, and matters:

- **Deletions do not propagate.** A deleted file stays deleted where it was
  deleted and present everywhere else. It is not resurrected; it simply stops
  replicating. Ticket #3.
- **Conflicts are not resolved**, and nothing records that one happened. Ticket
  #3.
- **No verification mode.** The pass compares by size and timestamp, not by
  checksum. Ticket #4.
- **No metrics.** The journal is the only record. Ticket #5.
- **No Debian package.** `install.sh` is the only installation path. Ticket #6.

One consequence of deletions not propagating is worth reading before the timer is
enabled: the record of what each side held lives only on the controller that
drove the pass, so moving the PDC emulator role to a controller that has never
held it starts that record empty, and a deletion nobody propagated can come back.
The run says so in the journal, and
[docs/replication.md](docs/replication.md) gives the two ways round it.

**Replication with a Windows domain controller is not supported and is not
planned.** That would require implementing the Microsoft file replication
protocol. Replication is between Samba controllers running this module, and
nowhere else. [docs/strategy.md](docs/strategy.md) records that decision, what
it costs and what it forecloses.

Separately, `MODULE.yaml` records a language exception: the transfers of a pass
are executed by a PowerShell script rather than by Python, which is what puts
`powershell` in the dependency list below. The two facts are unrelated. The
exception is about the implementation language, not about interoperating with
Windows. See the caveat under *Requirements*.

The repository began as a fork of
[futur-tech-osync-sysvol](https://github.com/Futur-Tech/futur-tech-osync-sysvol).
What was imported, what survived and why is recorded file by file in
[docs/upstream-audit.md](docs/upstream-audit.md).

## What a pass does

The controller holding the PDC emulator role drives replication; every other
controller runs the same timer, sees that it does not hold the role, and exits.
Transferring the role therefore moves replication with it, on the next run,
without touching any controller.

It discovers the domain once, then, for each peer in turn:

1. Both sides are listed with `rsync --list-only`, which transfers nothing.
2. Anything that was present at the previous pass and is now on one side only is
   a deletion nobody has propagated, and is excluded from this pass in both
   directions.
3. Two `rsync` invocations run over SSH, in a driver process of their own — this
   controller to the peer, then the peer back — preserving ACLs and extended
   attributes, deleting nothing.
4. `samba-tool ntacl sysvolcheck` runs on the peer, and once on this controller
   after every peer.

A change made on any controller reaches the PDC emulator on the next run and the
other controllers on the run after that: about twenty-two minutes in the worst
case with the shipped ten-minute timer.

[docs/replication.md](docs/replication.md) is the operator's document: what is
guaranteed, what is not, and what to do before enabling the timer.

## Why it exists

The Samba project documents the problem and offers a wiki page of manual
instructions as the answer. That page is the state of the art, and it is a page
of instructions rather than something you can install, upgrade and monitor.

What people do today is one of three things. They follow the wiki by hand, which
works until the person who did it leaves. They run a one-way `rsync` from a
designated master, which quietly discards any policy edit made on the wrong
controller, and administrators do make edits on the wrong controller. Or they do
nothing, and find out months later that half their clients have been applying a
stale policy.

None of the three detects a conflict, none verifies that the sides actually
match, and none reports anything a monitoring system can act on. A naive `rsync`
also drops the POSIX ACLs and extended attributes that carry the Windows
security descriptors, after which Group Policy silently stops applying even
though the files are all present.

This module exists to turn that wiki page into an installable, monitored,
upgradable package.

## Requirements

Taken from `MODULE.yaml`, which is authoritative.

| Requirement | Value | Why |
|---|---|---|
| Installs on | Every domain controller in the domain | Each is both a sender and a receiver. A controller without the module cannot receive. |
| Samba AD domain | Required | The module reads FSMO roles and the `Domain Controllers` group to decide who replicates with whom. |
| Operating system | Debian stable | A module installs and runs on plain Debian, never only on a HardenSamba image. |
| Python | 3.11 or later | The version in Debian stable. |
| Module dependencies | None | This module requires no other HardenSamba module. |

Debian packages, from `requires.debian_packages`:

| Package | Why |
|---|---|
| `python3` | Discovery, planning and reporting. |
| `rsync` | The file transfer the replication is built on. |
| `openssh-client` | Replication runs over SSH, with a dedicated key. |
| `openssh-server` | Every controller is also a receiver. |
| `sudo` | The inbound half of a pass runs as root; the account that receives is not root. |
| `powershell` | The transfers of a pass are executed by a PowerShell script. |

One honest caveat about that third line. PowerShell is not part of Debian
stable, it comes from Microsoft's own package repository. Contract rule 7.2
requires runtime dependencies to be available as Debian packages in stable, so
this is an open point the packaging work has to resolve rather than one that is
already settled. [docs/strategy.md](docs/strategy.md) sets out the two routes
and what each costs; choosing between them is the owner's, and is tracked as
`hardensamba-modulekit#6` and issue #1 here. The module will not install from
Debian stable alone until it is settled.

`MODULE.yaml` declares every path the module writes, and `install.sh` states at
the top of itself the paths it writes. A test asserts the installer's list is a
subset of the manifest's, which is what makes the installer's claim checkable.

## Installation

### From the package archive

Not available yet. There is no `debian/control` and nothing published. When it
exists, installation will be:

```bash
sudo apt install samba-sysvol-replication
```

The units will ship disabled. Enabling them is an explicit administrator action,
or the job of `hardensamba-roles`.

### From source

On **every** domain controller in the domain:

```bash
git clone https://github.com/HardenSamba/samba-sysvol-replication.git
cd samba-sysvol-replication
sudo ./install.sh
```

`install.sh` refuses to run anywhere but on a Samba Active Directory domain
controller, installs the module, the driver, the two units and the default
configuration, creates the `samba-sysvol-repl` account and two `sudo` grants — one for
`rsync`, one for the read-only `samba-tool ntacl sysvolcheck` — generates a
transport key, and **does not enable the timer**. It then
prints the two remaining steps: the `authorized_keys` line to add on the other
controllers, and the `trust` command to record their host keys.

Do not enable the timer until you have read *Before you enable the timer* in
[docs/replication.md](docs/replication.md).

## Usage

```bash
# What this controller sees of the domain
samba-sysvol-replication status

# What a run would do. Changes nothing, starts nothing.
samba-sysvol-replication plan

# Record a peer's host key, against a fingerprint read on its own console
samba-sysvol-replication trust dc2 --expect SHA256:...

# One pass, as the timer runs it
sudo samba-sysvol-replication replicate
```

Once the timer is enabled, on every controller:

```bash
sudo systemctl enable --now samba-sysvol-replication.timer
systemctl status samba-sysvol-replication.service
journalctl -u samba-sysvol-replication.service -n 50
```

The service unit succeeds and does nothing on a controller that does not hold the
PDC emulator role. That is the normal state of every controller but one.

## Configuration

`/etc/hardensamba/samba-sysvol-replication/replication.conf`, installed as a
Debian conffile so administrator edits survive an upgrade. Every key is optional;
the shipped file documents each one with its default, so an empty file and the
shipped file behave identically.

The schedule is not in it. It belongs to the timer, and the supported way to
change it is `systemctl edit samba-sysvol-replication.timer`.

The keys worth knowing about:

```ini
[replication]
## Where the peers are reached, and as whom.
ssh_user = samba-sysvol-repl
ssh_port = 22
connect_timeout = 10

## The only host keys a peer may present. An unknown or changed key fails
## the pass rather than being trusted.
known_hosts = /etc/hardensamba/samba-sysvol-replication/known_hosts

## Run samba-tool ntacl sysvolcheck on both sides after each pass, and fail
## the run when Samba is not satisfied. This is the module's health signal.
ntacl_check = true

## Where a run records what each side held and what it must leave alone.
## Never inside the share being replicated; the module refuses to start if it is.
state_dir = /var/lib/samba-sysvol-replication

# Only needed when a controller is not reachable at <short name>.<realm>
# [peers]
# dc2 = dc2.ad.example.com
```

## How it fits the ecosystem

This module declares no dependency on any other module, and it must never depend
on the `hardensamba` distribution. It does depend on a running Samba Active
Directory domain, which in this ecosystem is normally provisioned by
`samba-dc-role`.

| Relationship | Module | Nature |
|---|---|---|
| Consumes this module | `samba-domain-health` | Will read the replication metrics this module publishes once #5 lands. |
| Depends on the behaviour | `samba-gpo-engine` | Writes policy files into SYSVOL and relies on them reaching every controller. |
| Depends on the behaviour | `gpo-agent-linux` | Linux clients read policy out of SYSVOL, so they read whatever this module propagated. |
| Overlapping surface | `samba-domain-backup` | Backs up the directory and SYSVOL together. It reads the same share, it does not replicate it. |
| Provides the platform | `samba-dc-role`, `hardensamba-roles`, `hardensamba-apt` | Own the controller role, unit enablement and the package archive respectively. |

Deliberately out of scope, because another module owns it:

- Directory replication itself. Samba's own DRS handles it.
- `/etc/samba/smb.conf`, owned exclusively by `samba-dc-role`. This module ships
  no `smb.conf` fragment and needs none.
- Group Policy semantics, including keeping the directory version and the SYSVOL
  version of a policy in step. That belongs to `samba-gpo-engine`.
- Replication with a Windows domain controller, which would require the
  Microsoft file replication protocol. See [docs/strategy.md](docs/strategy.md),
  which names `[MS-FRS1]` and `[MS-FRS2]` as the rejected option.

## Development

```bash
git clone https://github.com/HardenSamba/samba-sysvol-replication.git
cd samba-sysvol-replication

sudo apt install python3 python3-pytest python3-yaml mypy shellcheck

python3 -m pytest tests -q
mypy --strict src
shellcheck install.sh
```

The two contract checks, both of which must pass before a commit:

```bash
modulekit validate .
modulekit lint src
python3 -m modulekit.norms tests --require-headers --max-functions 50 --max-classes 5
```

Test files take the second command, not `modulekit lint`: they are exempt from
the per-file function count, and `modulekit lint src tests` reports every test
module as a violation while telling you nothing.

If `modulekit` is not installed:

```bash
git clone https://github.com/HardenSamba/hardensamba-modulekit /tmp/mk
PYTHONPATH=/tmp/mk/src python3 -m modulekit.cli validate .
```

The PowerShell driver is not covered by any of those. Run `PSScriptAnalyzer` on
it yourself, and say in the pull request that you did.

CI runs on a `debian:stable` container: `mypy --strict src`, the test suite, and
`shellcheck install.sh`. It does not run `modulekit`, because that repository is
private and the workflow token is scoped to this one. The coding standard and the
module contract remain normative and are checked locally only.

### Layout

| Path | Contents |
|---|---|
| `MODULE.yaml` | The manifest. Authoritative for dependencies, written paths and units. |
| `install.sh` | Manual installation. States at the top of itself everything it writes. |
| `src/` | Discovery, configuration, planning, host keys, reporting. |
| `powershell/` | The replication driver: it executes a plan and decides nothing. |
| `systemd/` | The service and the timer. The timer is the only one that can be enabled. |
| `etc/` | The default configuration, installed as a conffile. |
| `tests/` | Runnable on plain Debian, offline, without the rest of the ecosystem. |
| `docs/` | The upstream audit and the operator's document. |
| `debian/` | Debian packaging. Placeholder until #6. |
| `LICENCE.TXT`, `README.upstream.md` | Provenance of the imported base. |

## Contributing

The coding standard is section 8 of the
[HardenSamba module contract](https://github.com/HardenSamba/hardensamba-modulekit).
It is checked by `modulekit lint`, which fails rather than files a comment. No
continuous integration job runs that check, so today the standard rests entirely
on running it yourself.

Three rules surprise people, so they are worth stating here:

- **One class and five functions maximum per file.** A sixth function is the
  signal to ask what the file is for, at the cheapest moment to answer.
- **Functions of twenty lines or fewer**, blank lines excluded, with at most two
  levels of nesting.
- **A comment block of one to three lines above every class and every function**,
  above any decorator, saying what it does and why rather than how. No other
  inline comment inside a body: the names and the types carry the detail.

Everything is in English: code, identifiers, comments, documentation, commit
messages and issues.

Every text file uses LF endings, pinned by `.gitattributes`. A shell script or a
systemd unit with carriage returns does not run on Debian.

A change in observable behaviour updates `docs/` in the same commit, and a change
to the written surface updates `MODULE.yaml` too, or validation will fail.

## Licence

This is a fork of
[futur-tech-osync-sysvol](https://github.com/Futur-Tech/futur-tech-osync-sysvol),
recorded in `MODULE.yaml` as BSD-3-Clause.

State the tree rather than infer from it. The only licence file present is
`LICENCE.TXT`, a BSD-3-Clause notice copyright 2013-2020 Orsiris de Jong. It
covers the [osync](https://github.com/deajan/osync) engine the imported base was
built on. That engine no longer ships — see
[docs/upstream-audit.md](docs/upstream-audit.md) — but the published git history
still redistributes it, so the notice is retained deliberately.

The module's own code carries no licence statement of its own yet. Settling that,
and writing `debian/copyright`, is packaging work still to be done.
