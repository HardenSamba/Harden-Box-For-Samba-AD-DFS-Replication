# samba-sysvol-replication

> Multi-master SYSVOL replication across Samba domain controllers.

Active Directory replication carries the directory, not the SYSVOL share. Samba
has no DFS-R, so the Group Policy files and logon scripts that live in
`/var/lib/samba/sysvol` drift apart between controllers, and clients start
applying different policy depending on which controller they happened to reach.
Anybody running more than one Samba domain controller has this problem, and it
is the most common way a multi-controller Samba domain fails.

The goal of this module is to keep that share consistent, to detect conflicts
instead of silently losing one side of them, and to report divergence without
changing anything. None of that is built yet. Read the Status section before
anything else.

## Status

Early development, version 0.1.0. Not ready for production use.

What is in the repository today is the imported upstream tree plus the
HardenSamba scaffolding. Concretely:

- The vendored `osync.sh` engine (version 1.3.0, 6773 lines of bash), the
  `ft-util` shell helper library, `deploy.sh`, `deploy-update.sh`, a cron entry,
  a logrotate rule, a Zabbix agent configuration and a Zabbix template. These
  are the upstream files, unmodified since the import. They carry whatever
  behaviour the upstream project has, within the limits listed below, and
  nothing in this repository has been tested against a live domain.
- `MODULE.yaml`, `CLAUDE.md`, a CI workflow, and empty `debian/`, `docs/` and
  `tests/` directories, each holding only a placeholder README.

Nothing HardenSamba-specific has been written yet. There is no `src/`, no test,
no Debian package, and neither of the two systemd units declared in
`MODULE.yaml` exists on disk. `modulekit lint src tests` currently has nothing
to look at.

The first working version will replace the cron-driven bash deployment with a
packaged service and timer, add conflict detection with a documented resolution
rule, add a verification mode that reports divergence and changes nothing, and
publish metrics that `samba-domain-health` can consume.

**Replication with a Windows domain controller is not supported and is not
planned.** That would require implementing the Microsoft file replication
protocol. Replication is between Samba controllers running this module, and
nowhere else. [docs/strategy.md](docs/strategy.md) records that decision, what
it costs and what it forecloses.

Separately, `MODULE.yaml` records a language exception: the replication driver
is to be written in PowerShell rather than Python, which is what puts
`powershell` in the dependency list below. The two facts are unrelated. The
exception is about the implementation language, not about interoperating with
Windows.

## What it does

Today, through the imported upstream, on a domain of exactly two controllers:

- Refuses to install unless the machine is a Samba Active Directory domain
  controller with a packaged Samba, and unless the domain has exactly two
  controllers.
- Discovers the other controller from the `Domain Controllers` group, resolves
  its FQDN and checks it answers a ping.
- Elects the holder of the PDC emulator FSMO role as the initiator, in osync's
  sense of the word: that controller is the only one that installs the engine,
  the configuration file and the cron entry, and the only one that runs the job.
  Files still move in both directions. The other controller is the passive end
  of an SSH session, not a read-only replica.
- Creates a dedicated `ft-osync-sysvol` user and group on both machines, with a
  login shell, a home directory and a locked password, and generates an SSH key
  pair for it.
- Writes a `sudoers` fragment on the controller that does not hold the PDC
  emulator role, restricting that user to `rsync`, `bash` and
  `samba-tool ntacl sysvolreset`. Where a Zabbix agent include directory exists,
  a second fragment lets the `zabbix` user run `deploy-update.sh`,
  `samba-tool fsmo show` and `samba-tool ntacl sysvolcheck`.
- Synchronises `/var/lib/samba/sysvol` in both directions over SSH with
  checksums enabled, POSIX ACLs and extended attributes preserved, deletions
  held for 30 days, and `samba-tool ntacl sysvolreset` run on both sides after
  every pass.
- Runs from `/etc/cron.d/`, logs to `/var/log/futur-tech-osync-sysvol.log`,
  rotates weekly and keeps twelve rotations.
- Exposes three Zabbix user parameters (PDC emulator role held, timestamp of the
  last successful run, `samba-tool ntacl sysvolcheck` result) and ships a
  template that alerts on critical, error and warning lines in the log, on a
  failed `sysvolcheck`, and on replication older than a configurable age.

Two defects in the imported base, both real and both visible in the tree: the
comment in `etc.cron.d/futur-tech-osync-sysvol` claims a ten minute interval
while the schedule is `*/30`, and the whole deployment aborts on a domain with
one controller or with three or more.

Planned, none of it built yet: support for more than two controllers, conflict
detection with a deterministic and documented resolution rule, a read-only
verification mode, replication metrics, a systemd service and timer, a Debian
package, and the PowerShell replication driver that replaces `osync.sh`.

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

None of the three detects a conflict, none verifies that the two sides actually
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
| Installs on | Domain controller | It replicates a share that only exists on a controller. Install it on every controller in the domain, which today means exactly two: the imported `deploy.sh` refuses to run on any other count. |
| Samba AD domain | Required | The module reads FSMO roles and the `Domain Controllers` group to decide who replicates with whom. |
| Operating system | Debian stable | Contract rule 1.1: a module installs and runs on plain Debian, never only on a HardenSamba image. |
| Python | 3.11 or later | The ecosystem baseline, from `CLAUDE.md` section 4. No Python source exists in the module yet. |
| Module dependencies | None | Declared as none in `CLAUDE.md`. This module does not require any other HardenSamba module. |

Debian packages, from `requires.debian_packages`:

| Package | Why |
|---|---|
| `rsync` | The file transfer the replication is built on. |
| `openssh-client` | Replication runs over SSH between controllers, with a dedicated key. |
| `powershell` | The replication driver is a PowerShell script. This is the declared language exception in `MODULE.yaml`. |

One honest caveat about that third line. PowerShell is not part of Debian
stable, it comes from Microsoft's own package repository. Contract rule 7.2
requires runtime dependencies to be available as Debian packages in stable, so
this is an open point the packaging work has to resolve rather than one that is
already settled. [docs/strategy.md](docs/strategy.md) sets out the two routes
and what each costs; choosing between them is the owner's, and is tracked as
`hardensamba-modulekit#6`.

The manifest and the imported tree also disagree in the other direction.
`deploy.sh` installs exactly two packages, `rsync` and `at`; `at` is not in the
manifest and is used only to schedule the Zabbix agent restart, and
`openssh-client` is in the manifest but is assumed present rather than
installed. Both are gaps to close when the packaging work starts, not declared
dependencies of the module being built.

`MODULE.yaml` also declares `/var/lib/samba/sysvol` as the one path this module
writes outside its own configuration directory. Contract rule 2.3 forbids
writing anywhere that is not declared.

## Installation

### From the package archive

Not available yet. There is no `debian/control`, no built package and nothing
published to the ecosystem APT archive. When it exists, installation will be:

```bash
sudo apt install samba-sysvol-replication
```

The units will ship disabled, as contract rule 4.2 requires. Enabling them is an
explicit administrator action, or the job of `hardensamba-roles`.

### From source, today

This installs the imported upstream, not a HardenSamba module. It runs on both
controllers, and it prints the order to follow rather than assuming it.

```bash
cd /usr/local/src
sudo git clone https://github.com/HardenSamba/samba-sysvol-replication.git
cd samba-sysvol-replication
sudo ./deploy.sh
```

On the controller holding the PDC emulator role, the run creates the key pair
and then tests the SSH connection to the other controller. The first time, that
test fails, and the script prints four numbered steps and exits: clone the
repository on the other controller, write the printed public key into
`/home/ft-osync-sysvol/.ssh/authorized_keys.d/futur-tech-osync-sysvol` there,
run `./deploy.sh` there, then run `./deploy.sh` again on the PDC emulator. Only
that last run installs the engine, the configuration file and the cron entry.

To pull the latest revision of a branch and redeploy in one step:

```bash
sudo ./deploy-update.sh -b main
```

`deploy-update.sh` refuses to run if the working tree has local modifications.
Passing `-f` resets the clone to the remote branch first, which discards those
modifications.

## Usage

There is no command line interface yet, and no command that prints "not
implemented". What exists is the engine and its configuration file.

Dry run, changes nothing, prints what would be transferred:

```bash
/usr/local/bin/futur-tech-osync-sysvol/osync.sh \
  /usr/local/etc/futur-tech-osync-sysvol.conf --dry --verbose
```

Real run, as the cron entry invokes it:

```bash
/usr/local/bin/futur-tech-osync-sysvol/osync.sh \
  /usr/local/etc/futur-tech-osync-sysvol.conf --silent
```

Reading the result. The log is `/var/log/futur-tech-osync-sysvol.log`. A pass
that completed leaves a final line matching `TIME: ... - osync finished.`, and
that pattern is exactly what the shipped Zabbix check keys on. Problems are
tagged in the line with `(WARN)`, `(ERROR)` or `(CRITICAL)`, and each of the
three has its own trigger in the template.

```bash
tail -n 40 /var/log/futur-tech-osync-sysvol.log
grep -E '\((WARN|ERROR|CRITICAL)\):' /var/log/futur-tech-osync-sysvol.log
```

Verify that the security descriptors survived the pass:

```bash
sudo samba-tool ntacl sysvolcheck
```

**Planned, and not yet implemented.** The command names below are indicative and
not settled. The packaged version will be driven by the two systemd units
declared in `MODULE.yaml`, with a verification mode that reports divergence and
writes nothing:

```bash
sudo systemctl enable --now samba-sysvol-replication.timer
systemctl status samba-sysvol-replication.service
sudo systemctl start samba-sysvol-replication.service   # replicate now
```

## Configuration

`MODULE.yaml` declares `/etc/hardensamba/samba-sysvol-replication/` as this
module's configuration directory. Contract rule 3.3 makes that directory the
only place the module may write configuration, and rule 3.4 requires the files
in it to be Debian conffiles so administrator edits survive an upgrade. Nothing
is written there yet.

Today the imported base uses a single file at
`/usr/local/etc/futur-tech-osync-sysvol.conf`, in the osync format: INI-style
section headers with plain `KEY=value` lines and `##` comments. `deploy.sh`
generates it from `sync.conf.example` and then overrides the keys that matter.
Those overrides are the interesting part of the configuration:

```ini
[GENERAL]
## Identifies this synchronisation job in the logs and the state directory.
INSTANCE_ID="futur-tech-osync-sysvol"

## The local side. Always the SYSVOL share of the controller running the job.
INITIATOR_SYNC_DIR="/var/lib/samba/sysvol"

## The remote side, reached over SSH as the dedicated replication user.
TARGET_SYNC_DIR="ssh://ft-osync-sysvol@dc2.example.com//var/lib/samba/sysvol"

## Transfers run as root on both ends, through the restricted sudoers fragment.
SUDO_EXEC=true
SSH_RSA_PRIVATE_KEY="/home/ft-osync-sysvol/.ssh/id_rsa"

LOGFILE="/var/log/futur-tech-osync-sysvol.log"

[REMOTE_OPTIONS]
## Accept the other controller's host key unseen, and require it to answer a
## ping before the pass starts.
SSH_IGNORE_KNOWN_HOSTS=true
REMOTE_HOST_PING=true
REMOTE_3RD_PARTY_HOSTS=""

[MISC_OPTIONS]
## Windows security descriptors live in the ACLs and the extended attributes.
## Losing either of them makes Group Policy stop applying while the files
## still look correct.
PRESERVE_ACL=true
PRESERVE_XATTR=true

## Compare by checksum rather than by size and timestamp. Slower, and the only
## way to catch a file edited in place without its size changing.
CHECKSUM=true
RSYNC_COMPRESS=false

[BACKUP_DELETE_OPTIONS]
## A deletion is held for 30 days before it becomes permanent.
SOFT_DELETE=true
SOFT_DELETE_DAYS=30

[EXECUTION_HOOKS]
## Reapply the SYSVOL security descriptors on both sides after every pass.
LOCAL_RUN_AFTER_CMD="/usr/bin/samba-tool ntacl sysvolreset"
REMOTE_RUN_AFTER_CMD="sudo /usr/bin/samba-tool ntacl sysvolreset"

[ALERT_OPTIONS]
DESTINATION_MAILS=""
```

The section headers matter: osync reads the file as a whole, but
`sync.conf.example` places each key under a fixed heading and `deploy.sh`
rewrites keys in place rather than moving them. `LOGFILE` lives in `[GENERAL]`
and the two SSH options live in `[REMOTE_OPTIONS]`, not where a reader might
expect them.

`sync.conf.example` in the repository root documents every remaining key,
including conflict handling (`CONFLICT_BACKUP`, `CONFLICT_BACKUP_DAYS`,
`CONFLICT_PREVALANCE`, `LOG_CONFLICTS`), execution timeouts and SMTP alerting.
Note that `CONFLICT_PREVALANCE` is spelled that way upstream. Its default,
`initiator`, means the PDC emulator's copy wins when the two sides differ and
carry the same timestamp. That is the closest thing to a conflict rule the
module has today, and it is not the documented rule the first working version
has to define.

## How it fits the ecosystem

This module declares no dependency on any other module, and it must never depend
on the `hardensamba` distribution. It does depend on a running Samba Active
Directory domain, which in this ecosystem is normally provisioned by
`samba-dc-role`.

| Relationship | Module | Nature |
|---|---|---|
| Consumes this module | `samba-domain-health` | Reads the replication metrics this module will publish: lag, last successful run, conflict count. |
| Depends on the behaviour | `samba-gpo-engine` | Writes policy files into SYSVOL and relies on them reaching every controller. |
| Depends on the behaviour | `gpo-agent-linux` | Linux clients read policy out of SYSVOL, so they read whatever this module propagated. |
| Overlapping surface | `samba-domain-backup` | Backs up the directory and SYSVOL together. It reads the same share, it does not replicate it. |
| Provides the platform | `samba-dc-role`, `hardensamba-roles`, `hardensamba-apt` | Own the controller role, unit enablement and the package archive respectively. |

Deliberately out of scope, because another module owns it:

- Directory replication itself. Samba's own DRS handles it, and
  `samba-domain-health` reports on its state.
- `/etc/samba/smb.conf`, owned exclusively by `samba-dc-role` under contract
  rule 3.1.
- Group Policy semantics, including keeping the directory version and the SYSVOL
  version of a policy in step. That belongs to `samba-gpo-engine`.
- Replication with a Windows domain controller, which would require the
  Microsoft file replication protocol. See [docs/strategy.md](docs/strategy.md),
  which names `[MS-FRS1]` and `[MS-FRS2]` as the rejected option.

## Development

```bash
git clone https://github.com/HardenSamba/samba-sysvol-replication.git
cd samba-sysvol-replication

sudo apt install python3 python3-pytest python3-mypy python3-yaml python3-jsonschema

python3 -m pytest tests -q
mypy --strict src
```

Both of those last two commands fail today, and for the same reason: there is
no `tests/` content and no `src/` directory for them to act on. They are here
because they are the commands the module will be developed with, not because
they do anything useful against the current tree.

The two contract checks, both of which must pass before a commit:

```bash
modulekit validate .
modulekit lint src tests
```

If `modulekit` is not installed:

```bash
git clone https://github.com/HardenSamba/hardensamba-modulekit /tmp/mk
PYTHONPATH=/tmp/mk/src python3 -m modulekit.cli validate .
PYTHONPATH=/tmp/mk/src python3 -m modulekit.cli lint src tests
```

`osync.sh` and `ft-util/` are vendored third-party bash. Contract rule 8.9
exempts vendored code, and it must be passed to the linter with `--exclude`
rather than skipped quietly.

CI is defined in `.github/workflows/ci.yml`. It has one job, `test`, on a
`debian:stable` container. It installs `python3`, `python3-pytest`, `mypy` and
`ca-certificates`, then runs `pytest` if `tests/` contains a Python file and
prints a line saying there is no suite if it does not. On this module it prints
that line: `tests/` is still a placeholder, so the job passes on every run
without checking anything. `mypy` is installed and never invoked, and there is
no type-checking step. Tests must never require a HardenSamba image.

A second job, `contract`, used to run `modulekit validate .`. It cloned
`hardensamba-modulekit` anonymously, and that repository is private while
`GITHUB_TOKEN` is scoped to the repository running the workflow, so the clone
had no credentials and the job died at that step on every run without executing
a single check. It has been removed rather than repaired; the tracking issue is
HardenSamba/hardensamba#5. The coding standard and the module contract are
still normative, but nothing on GitHub verifies them any more. They are checked
locally only, with `modulekit`: the `check-standard` skill in `.claude/skills/`
and the `code-style-auditor` agent in `.claude/agents/`. No check gated a merge
in any case: the organisation is on a free plan, where private repositories
cannot have branch protection or required status checks at all.

### Layout

| Path | Contents |
|---|---|
| `MODULE.yaml` | The manifest. Authoritative for dependencies, written paths and units. |
| `CLAUDE.md` | Project instructions, scope boundaries and non-negotiable rules. |
| `debian/` | Debian packaging. Placeholder only. |
| `docs/` | Documentation, English only. Placeholder only. |
| `tests/` | Tests, runnable on plain Debian without the rest of the ecosystem. Placeholder only. |
| `.github/workflows/` | CI: one test job on `debian:stable`. |
| `.claude/` | Agent and skill definitions, described below. |
| `ft-util/` | Vendored Futur-Tech shell helper library: logging, packages, SSH keys, sudoers, file deployment. |
| `etc.cron.d/`, `etc.logrotate/`, `etc.zabbix/` | Files the upstream `deploy.sh` copies into `/etc`. |
| `osync.sh` | Vendored osync 1.3.0, the bidirectional rsync engine. |
| `sync.conf.example` | The upstream osync configuration template, fully commented. |
| `deploy.sh`, `deploy-update.sh` | Upstream installation, and self-updating installation. |

### Agents and skills

Three agents and one skill live in `.claude/`, all read-only apart from the
tests one of them runs:

- `code-style-auditor` audits changed Python against contract section 8 and the
  runtime invariants. It runs the linter, then looks for what the linter cannot
  see: `Any` used to silence `mypy`, header comments that only restate the
  signature, inline comments inside a body.
- `doc-sync-auditor` decides whether a diff changes observable behaviour and, if
  it does, names the exact file and section of documentation that must change in
  the same commit.
- `test-runner` runs the test ladder in order and leads its report with
  regressions rather than raw counts.
- The `check-standard` skill runs the two `modulekit` checks above.

## Contributing

The coding standard is section 8 of the
[HardenSamba module contract](https://github.com/HardenSamba/hardensamba-modulekit).
It is checked by `modulekit lint`, which fails rather than files a comment. No
continuous integration job runs that check any more, as the Development section
explains, so today the standard rests entirely on running it yourself. It is not
a style suggestion either way.

Three rules surprise people, so they are worth stating here:

- **One class and five functions maximum per file.** A sixth function is the
  signal to ask what the file is for, at the cheapest moment to answer.
- **Functions of twenty lines or fewer**, blank lines excluded, with at most two
  levels of nesting.
- **A comment block of one to three lines above every class and every function**,
  above any decorator, saying what it does and why rather than how. No other
  inline comment inside a body: the names and the types carry the detail.

Everything is in English: code, identifiers, comments, documentation, commit
messages and issues. Verbatim client error messages keep their original
language.

Run `modulekit validate .` and `modulekit lint src tests` before opening a pull
request. A change in observable behaviour updates `docs/` in the same commit,
and a change to the written surface updates `MODULE.yaml` too, or validation
will fail.

## Licence

This is a fork of
[futur-tech-osync-sysvol](https://github.com/Futur-Tech/futur-tech-osync-sysvol),
recorded in `MODULE.yaml` as BSD-3-Clause.

State the tree rather than infer from it. The only licence file present is
`LICENCE.TXT`, a BSD-3-Clause notice copyright 2013-2020 Orsiris de Jong. That
notice covers the vendored [osync](https://github.com/deajan/osync) engine the
upstream is built on, and it must be retained in redistribution. The upstream
project carries no separate licence file of its own in this tree, so the
BSD-3-Clause attribution for the fork itself rests on the manifest entry, not on
a file you can read here. Confirming it against the upstream repository, and
adding `debian/copyright`, is packaging work still to be done.

Divergence from upstream, as declared in `MODULE.yaml`: conflict resolution,
consistency verification, Debian packaging and observability.
