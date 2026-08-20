# Audit of the imported base

This repository began as a fork of
[futur-tech-osync-sysvol](https://github.com/Futur-Tech/futur-tech-osync-sysvol),
a BSD-3-Clause project that automates the bidirectional rsync SYSVOL workaround
the Samba wiki describes. This document records what was imported, what survives
the reshaping, and why, so that nobody has to reconstruct the reasoning from a
diff.

It closes issue #2. Issues #3, #4, #5 and #6 build on what it leaves standing.

## The import

| | |
|---|---|
| Upstream commit imported | `40a08f769f3987a9176a1a246912c244374ed932` (`40a08f7`) |
| Scaffolding added on top | `45dcf26` (`MODULE.yaml`, `CLAUDE.md`, CI, `docs/`, `tests/`, `debian/`) |
| Replication decision recorded | `4d6da4f` (the PowerShell entry in `MODULE.yaml` and the README) |
| Engine version imported | osync 1.3.0, build 2023061401, 6773 lines (`osync.sh:9-10`) |

`40a08f7` is the last commit before HardenSamba touched the tree. Its twelve
top-level entries are the subject of the three lists below. `README.upstream.md`
is upstream's own `README.md`, renamed by the scaffolding commit; its content is
unchanged.

## How to read the three lists

- **Kept** — the file stays in the repository, unchanged.
- **Ported** — the file goes, but a decision it encoded survives in something
  written for this module. The entry says where.
- **Dropped** — the file goes and nothing replaces it. The entry says why the
  need disappeared.

Every top-level entry of `40a08f7` appears in exactly one list.

## Kept

| Entry | Why it stays |
|---|---|
| `LICENCE.TXT` | The BSD-3-Clause notice of the osync engine, copyright 2013-2020 Orsiris de Jong. Clause 1 binds redistribution of source, and the published git history redistributes `osync.sh`, so the notice is retained even though the engine no longer ships. `debian/copyright` in #6 has to state that position exactly, and note that the shipped engine header claims 2013-2023 (`osync.sh:7`) while this file says 2013-2020. |
| `README.upstream.md` | Upstream's own README, kept as the provenance record of what was forked, and as the only in-tree statement of the two assumptions this ticket had to rule on: exactly two controllers (line 10) and SYSVOL at `/var/lib/samba/sysvol` on both (line 11). It documents an installation flow this module no longer has; the root `README.md` says so, rather than this file being edited. |

## Ported

| Entry | Where the decision went |
|---|---|
| `deploy.sh` | Split by concern. The checks that this is a domain controller, and the installation of files, account and privilege, became `install.sh`. The domain knowledge — finding the peers, finding the PDC emulator — became `src/samba_sysvol_replication/{sambatool,parsing,topology}.py`, where it is covered by tests instead of by string surgery. Four defects it carried are listed under *Defects recorded* and are fixed by that move. |
| `deploy-update.sh` | Only its intent survives, and only as an anti-requirement: a module must not update itself. Upgrades are `apt`. See *Defects recorded* for why this file could not be carried in any form. |
| `sync.conf.example` | Roughly sixty of its seventy-five assignments describe osync internals. The ones that state a real replication decision — the local SYSVOL path, the peer, the ssh identity, whether ACLs and extended attributes travel — are now `etc/replication.conf`, in the directory `MODULE.yaml` declares. The rest go with the engine. |
| `etc.cron.d/` | The schedule survives as `systemd/samba-sysvol-replication.timer`; the file does not. See *The replication interval*. |
| `ft-util/` | Three of its thirteen files encoded a capability this module still needs — generating the transport key pair (`ft_util_sshkey`), giving the peer a place to put the initiator's public key (`ft_util_sshauth`) and delegating the inbound transfer (`ft_util_sudoersd`). All three are reimplemented in `install.sh`, in about fifteen readable lines, without the defects listed below. The rest of the library is dropped; the table further down decides each file. |
| `.gitignore` | Replaced by the scaffolding commit. Upstream's two patterns, `*.log` and `*.bak`, existed only for artefacts the shell tree wrote into its own checkout; with that tree gone they have nothing to match. |

## Dropped

| Entry | Why nothing replaces it |
|---|---|
| `osync.sh` | See *The osync engine* below. This is the decision the ticket exists to take. |
| `etc.logrotate/` | It rotated `/var/log/futur-tech-osync-sysvol.log`. The module now runs under a systemd unit, so its output is the journal, which rotates, rate-limits and access-controls itself. There is no file to rotate and no `/etc/logrotate.d/` entry to install. |
| `etc.zabbix/` | Three `UserParameter` lines binding the module's observability to one monitoring product, installed into `/etc/zabbix/`, and depending on the sudo grants examined below. Contract 4.3 asks for health in the unit's exit state, which is product-neutral. The three measurements are recorded below so that #5 does not have to rediscover them. |
| `zbx_template_app_futur-tech-osync-sysvol_active_agent.yaml` | A Zabbix 6.0 template, never installed by any script in the tree. Its items and triggers are summarised below for #5. |

### What the Zabbix surface measured, for #5

Recorded here because the files go and the questions they answered remain.

1. **Does this controller hold the PDC emulator role.** A topology fact, not a
   metric. It existed only so that the passive controller would not alarm on a
   staleness trigger it could never satisfy.
2. **When did the last clean pass finish.** Read as the mtime of the log file,
   but only when its last line matched `TIME: .* - osync finished\.`. The engine
   logs that exact string only on the fully clean path; a pass that transferred
   everything but raised a warning logs a different string, so a warning made
   the timestamp go stale as though replication had stopped. A metric for #5
   must separate *did it run*, *did it succeed* and *did it warn*.
3. **Does `samba-tool ntacl sysvolcheck` pass.** The right question, asked
   through a command that cannot answer it: the shipped line uses `&>`, which
   the shell Zabbix runs `UserParameter` commands under does not parse that way,
   so the check returns success unconditionally and the matching trigger can
   never fire. #4 should ask this question directly.

Two further properties worth not repeating. The staleness threshold was six
hours against a thirty-minute schedule, so a stopped replica looked healthy for
a quarter of a working day; a threshold should be a small multiple of the run
interval. And the recovery expression on the log-based triggers required a
successful run in the last fifteen minutes, which a thirty-minute schedule can
satisfy at best half the time, so an alarm could not clear itself.

## The `ft-util/` library, script by script

The ticket asks for a decision on each. `ft-util/README.md` is included, which
makes thirteen.

| File | Decision | Reason |
|---|---|---|
| `README.md` | dropped | Documents the library, and documents two scripts that are not in the directory. |
| `deploy_ft_util` | dropped | Deletes the library and re-downloads it from a mutable branch with no checksum, signature or pinned revision, then marks it executable. A packaged module does not rewrite its own installed files. |
| `ft_util_bak-cleaner` | dropped | Garbage-collects the timestamped backups the other helpers leave behind. With `dpkg` conffile handling there are no such backups. |
| `ft_util_conf-update` | dropped | A hand-rolled reimplementation of conffile merging, which contract 3.4 requires `dpkg` to do. It truncates the target before rebuilding it, treats a deliberately empty value as unset, and can block on an interactive editor — none of which is usable from a maintainer script. |
| `ft_util_file-deploy` | dropped | Every call site installs a file that Debian packaging places at build time. It also deletes every non-backup file under a target directory before copying, and its directory-creation test is inverted. |
| `ft_util_inc_func` | dropped | Gives bash a subprocess, logging and backup vocabulary that Python has natively. Its command runners pass their arguments through `eval`. |
| `ft_util_inc_var` | dropped | Bootstraps the other bash scripts. Its one real decision, the default log path, writes a log file into the program's own directory. |
| `ft_util_log` | dropped | Replaced by the journal. It sets no mode on the files it creates. |
| `ft_util_pkg` | dropped | Replaced exactly by `apt` dependency resolution. Calling `apt-get` from inside an installation path is wrong in a package: the `dpkg` lock is already held. |
| `ft_util_sshauth` | **ported** | The capability is needed — the peer must trust the initiator's key. The implementation is not: it assembles `authorized_keys` by concatenating files without ensuring a trailing newline, and on first run leaves the drop-in directory root-owned and world-readable. `install.sh` creates the account's `authorized_keys` once, with an explicit mode, and never rewrites it. |
| `ft_util_sshkey` | **ported** | Key generation is needed and the permissions it lands on are right. `install.sh` generates an ed25519 key in the module's own configuration directory rather than an RSA key of unstated size in a home directory, and the key is declared in `MODULE.yaml`. |
| `ft_util_sudoersd` | **ported** | Delegating the inbound transfer is needed. `install.sh` writes one `/etc/sudoers.d/samba-sysvol-replication` rule, validates it with `visudo -c` before moving it into place, and declares the path in `MODULE.yaml`. What it must not reproduce is the grant it wrote; see below. |
| `ft_util_usrmgmt` | dropped | Its only call site protects the application log file, which the journal replaces. Build-time permissions belong to `dh_fixperms`. |

## Decisions this audit had to take

### The osync engine

**Decision: `osync.sh` is dropped. The PowerShell driver runs `rsync` directly.**

Issue #1 recorded that replication is driven by a PowerShell script. If the
engine stayed, the driver would be 6773 lines of bash and the recorded decision
would be a fiction; the manifest would also need a second language exception for
shell, which contract 7.5 does not recognise for this component.

That is the reason of principle. The audit looked for a technical reason to
overrule it, on the grounds that the engine is where the hard state machine
lives, and found the state machine thinner than its size suggests:

- Conflict resolution, the module's stated deliverable, is not implemented.
  `CONFLICT_PREVALANCE` does not resolve a conflict: the whole of the engine's
  content-conflict handling is the single rsync flag at `osync.sh:6231`,
  `SYNC_OPTS="-u"`, and `CONFLICT_PREVALANCE` only chooses which of the two
  passes runs first. The losing side survives because `-u` refuses to move
  backwards, not because anything decided.
- The conflict list is advisory. `conflictList` (`osync.sh:4057`) computes it as
  a `comm` between this run's and the previous run's `path;ctime;mtime` records
  on each side, joined on the file name. Every use of the resulting file is
  inside `LogConflicts` (`osync.sh:6005`-`6025`), which runs once at the end
  (`osync.sh:6770`) and only when `LOG_CONFLICTS` is true — shipped `false` at
  `sync.conf.example:149`. No file is quarantined, no pass is skipped, no exit
  code changes.
- The genuinely valuable ideas are small. File inventory is one
  `rsync --list-only` through a filter. Deletion detection — the one thing rsync
  cannot do alone — is one `comm` between the previous and the current inventory.
  Retrying a deletion that failed last time is about fifteen lines. #3 inherits
  those ideas from this document rather than 6773 lines of bash.
- Its state directory defaults to `$INITIATOR_SYNC_DIR/.osync_workdir`
  (`osync.sh:6181`, `osync.sh:2470`) — inside `/var/lib/samba/sysvol`, which is
  an exported SMB share. So do the soft-delete graveyard and the backup tree. It
  excludes them from replication, but not from Samba.

**What is lost, and where it comes back.** Soft delete, resume after
interruption and locking go with the engine. Deletion needed more care than
dropping it: see *Deletions* below, which is the one idea from the engine that
had to be ported rather than deferred.

### The replication interval

**Decision: ten minutes.**

The imported cron entry disagreed with itself: the comment says every ten
minutes, the schedule is `*/30` (`etc.cron.d/futur-tech-osync-sysvol:1-2`). Ten
minutes is the defensible figure. The directory objects of a Group Policy
replicate over Samba's own DRS within seconds inside a site, while the files
under `gPCFileSysPath` move only when this module moves them; the interval is
exactly the window in which a client authenticating against another controller
can read a policy whose files have not arrived. Thirty minutes was also the
figure that made the shipped monitoring incoherent, as noted above.

Ten minutes is affordable because the pass no longer compares by checksum. The
imported configuration set `CHECKSUM=true` (`deploy.sh:183`), which reads and
hashes the whole share on both sides on every run. The shipped flags use rsync's
default size-and-time check; the exhaustive comparison belongs to the
verification mode of #4, on its own schedule. The timer carries
`RandomizedDelaySec=60` so that a run does not always land on the same second, and
`Persistent=true` so that a controller which was down catches up once rather
than not at all. The jitter is a minute, not five: exactly one controller runs
this job, so there is no fleet to de-synchronise and jitter only widens the
window below.

The number an operator experiences is not the interval. Replication is
star-shaped, so a change made on a controller that does not hold the PDC emulator
role needs two runs to reach the other passive controllers. The worst case is
therefore **two intervals plus two jitters, about twenty-two minutes**, and half
that from the PDC emulator. `systemctl edit samba-sysvol-replication.timer` is
the supported way to change it; editing the shipped unit loses the change at the
next upgrade.

### Deletions

**Decision: a deletion is neither undone nor propagated. It stops replicating,
and the divergence is recorded.**

This is the correction the audit forced. A bidirectional copy with no memory does
not leave a deletion alone — it reverses it. The pass sees a file on one side and
not on the other, cannot tell *deleted here* from *created there*, and copies it
back. An administrator who removes a logon script on one controller would watch
it return within the next run, on the machine where they deleted it, for as long
as the timer runs. That is worse than not replicating at all, and it is exactly
what the engine's state directory existed to prevent.

So the one genuinely valuable idea in `osync.sh` is ported rather than deferred,
in the half that is safe:

- Before each pass, both sides are listed with `rsync --list-only`, which
  transfers nothing.
- A path that was recorded on the previous pass and is now present on only one
  side, or on neither, is written to `state/exclude-<peer>.txt` and passed to
  both rsync invocations with `--exclude-from`.
- Everything either side holds is then recorded for the next pass, so an
  exclusion stays in force instead of being rediscovered as new content and
  resurrected.

The property this gives, stated for an operator: **a deleted file stays deleted
where it was deleted, stays present where it was not, and stops replicating in
either direction until #3 decides which side wins.** New files are unaffected —
they are not in the previous recording, so they replicate normally.

What is deliberately left to #3: applying the deletion to the other side, the
ledger that retries a deletion which failed, and the conflict rule proper. This
document is where #3 should start: the engine computed the same thing with one
`comm` between the previous and the current inventory.

**The hole this leaves, named rather than hidden.** The record lives in the state
directory of the controller that drove the pass, and nowhere else. A controller
that has never held the PDC emulator role therefore has no record, so its first
pass after the role moves to it starts from an empty one and can put back a
deletion nobody propagated. A run says so in the journal when it happens, and
`docs/replication.md` gives the operator two ways round it. The clean fix is for
the record to live on both ends, or for #3 to propagate the deletion so that
there is nothing left to resurrect; the second is the one already scheduled.

### `samba-tool ntacl sysvolreset` after every pass

**Decision: it is not run. What replaces it is `sysvolcheck`, and its failure
fails the run.**

The imported configuration ran `samba-tool ntacl sysvolreset` on both sides after
every pass (`deploy.sh:187-188`). That command rewrites the SYSVOL security
descriptors from what the directory says they should be, so any deliberately
customised ACL on a policy folder was flattened every thirty minutes, silently.

A replication tool should carry what it is given and change nothing else. The
security descriptors travel instead: the pass preserves POSIX ACLs (`--acls`) and
extended attributes (`--xattrs`), which is where Samba keeps the NT security
descriptor, in `security.NTACL`. Both must travel, because carrying one without
the other is what makes Group Policy stop applying while the files still look
correct.

That reasoning has a hole, and the hole is the reason for the second half of this
decision. Upstream already set both flags (`deploy.sh:181-182`) **and** ran the
reset, so the people who ran this against real domains evidently did not accept
that copying alone was sufficient. Removing the reset and putting nothing in its
place would remove the safety net before #4 builds the net that would detect its
absence, and the first symptom would be Group Policy quietly not applying.

So the module does not rewrite, and it does not assume either. After each pass it
runs `samba-tool ntacl sysvolcheck` on both sides — read-only, and the check
Samba itself offers — and a controller Samba is not satisfied with fails the run.
That is the health signal contract 4.3 asks for, it is what #4 grows into a
verification report, and it turns an unverified assumption into something that
announces itself on the first timer run instead of months later. It can be turned
off with `ntacl_check = false`, and the shipped configuration says what turning it
off costs.

Repairing SYSVOL security descriptors stays available to an administrator, as an
explicit act:

```bash
sudo samba-tool ntacl sysvolreset
```

### More than two controllers

**Decision: the limit is lifted.**

The imported installer refused to run on a domain with anything other than
exactly two controllers (`deploy.sh:47-55`) and derived the peer's name by string
surgery on the group listing (`deploy.sh:68`).

The controller holding the PDC emulator role drives the pass, as before, and now
replicates with every other controller in turn, one subprocess per peer. Peers
come from the `Domain Controllers` group, qualified with the realm that
`samba-tool testparm` reports, rather than with whatever `hostname` happens to
return.

The consequence to state plainly: a change made on a controller that does not
hold the PDC emulator role reaches the other passive controllers **after at most
two runs** — one to reach the initiator, one to leave it again. With a ten-minute
timer that is twenty minutes in the worst case. Replication is star-shaped, not a
mesh.

Two related defects disappear with this. The imported installer decided who was
the initiator with an unanchored substring match of the short host name against
the FSMO listing (`deploy.sh:58`), so a controller named `dc1` in a domain
containing `dc10` could believe it held the role; the module now reads the role
holder out of the distinguished name. And because the imported installer wrote
the cron entry only where the role sat at install time (`deploy.sh:210-213`),
transferring the PDC emulator role silently stopped replication until someone
re-ran the installer; the timer now runs on every controller and each run asks
who holds the role, so a role transfer is picked up by the next pass.

### The transport account and its privilege

**Decision: a dedicated system account, granted `rsync` and nothing else.**

The imported installer created `ft-osync-sysvol` as an interactive account with
`/bin/bash` and a home directory (`deploy.sh:91`), gave it a passphrase-less RSA
key, and wrote this rule on the peer (`deploy.sh:129`):

```
ft-osync-sysvol ALL=(root) NOPASSWD:SETENV:/usr/bin/rsync,/usr/bin/bash
```

Passwordless `sudo bash` is passwordless root. The narrower rule on the next line
conferred nothing, and the account was reachable over the network with a key held
unencrypted on the other controller. Anyone reaching that account was root on a
domain controller.

What is installed now, on every controller, is a system account
`samba-sysvol-repl` with home `/var/lib/samba-sysvol-repl`, and two rules — the
transfer, and the read-only check that replaced the reset:

```
samba-sysvol-repl ALL=(root) NOPASSWD: /usr/bin/rsync
samba-sysvol-repl ALL=(root) NOPASSWD: /usr/bin/samba-tool ntacl sysvolcheck
```

**What that does and does not buy, stated honestly.** It removes the interactive
root shell and the `SETENV` tag. It does not make the account unprivileged:
`rsync` running as root can read and write anywhere, so a stolen key still means
root within rsync's reach. Root is genuinely required — `security.NTACL` cannot
be written otherwise. The next step is a forced command in the peer's
`authorized_keys` pinning the transfer to the SYSVOL subtree, for which `rrsync`,
shipped with rsync, is the usual tool. That is left to #6: whether `rrsync` is
present at a stable path in Debian stable, and whether it tolerates being reached
through `sudo`, are questions this ticket cannot answer without the laboratory.
The key line printed by `install.sh` already carries OpenSSH's `restrict` option,
which removes port, agent and X11 forwarding and pty allocation.

### Host keys

**Decision: an unknown or changed peer key fails the pass.**

The imported base disabled server authentication in two places: the connectivity
probe at `deploy.sh:103` used `StrictHostKeyChecking=no` with
`UserKnownHostsFile=/dev/null`, and `deploy.sh:174` wrote
`SSH_IGNORE_KNOWN_HOSTS=true` into the runtime configuration, so every scheduled
pass ran with no server authentication at all. Because the pass is bidirectional
and root-level on both ends, anyone able to answer for the peer's name could both
read the domain's Group Policy and write to it.

Every transfer now runs with `StrictHostKeyChecking=yes`, a `known_hosts` file
inside the module's own configuration directory, and
`GlobalKnownHostsFile=/dev/null` so that nothing outside that file can authorise
a peer. Keys get there through one command, which shows the fingerprints before
it writes anything and refuses outright when a recorded key has changed:

```bash
samba-sysvol-replication trust dc2.example.com
```

The fingerprints it prints are the ones `ssh-keygen -lf` prints; a test asserts
that against output OpenSSH itself produced.

### Where configuration, state and logs live

**Decision: nothing under `/usr/local`, nothing under `/var/log`.**

The imported installer wrote the engine to `/usr/local/bin/`, its configuration
to `/usr/local/etc/` (`deploy.sh:13-14`) and its log to `/var/log/`. None of it
was declared. Configuration is now
`/etc/hardensamba/samba-sysvol-replication/replication.conf`, which contract 3.3
makes the module's own; run state is `/var/lib/samba-sysvol-replication`; output
goes to the journal through the unit.

## What the reshaped module writes

`MODULE.yaml` declares every path below, so that a reader can check `install.sh`
against the manifest line by line. Paths belonging to the package itself are
declared too, even though they are not writes into another module's territory,
because that is what makes the check mechanical.

| Path | Written by | Contents |
|---|---|---|
| `/etc/hardensamba/samba-sysvol-replication/replication.conf` | install, never overwritten | The settings, as a conffile |
| `/etc/hardensamba/samba-sysvol-replication/id_ed25519{,.pub}` | install, once | The transport key |
| `/etc/hardensamba/samba-sysvol-replication/known_hosts` | `trust` | The peer keys this controller accepts |
| `/etc/sudoers.d/samba-sysvol-replication` | install | The inbound `rsync` grant |
| `/var/lib/samba/sysvol` | each pass | The share being replicated |
| `/var/lib/samba-sysvol-replication` | each pass | One plan file per peer, mode 0600 |
| `/var/lib/samba-sysvol-repl` | install | The service account's home and `authorized_keys` |
| `/usr/sbin/samba-sysvol-replication` | install | The entry point |
| `/usr/share/samba-sysvol-replication` | install | The PowerShell driver |
| `/usr/lib/python3/dist-packages/samba_sysvol_replication` | install | The module |
| `/lib/systemd/system/samba-sysvol-replication.{service,timer}` | install | The pass and its schedule |

The timer is not enabled by `install.sh`. Contract 4.2 makes that an
administrator's act, or `hardensamba-roles`'.

## Defects recorded from the imported base

Kept here so that nobody reintroduces them, and so that the reasons above are
checkable. Each was read in the file at the line given.

| Where | What |
|---|---|
| `deploy.sh:129` | Passwordless `sudo` to `bash` for the replication account: unrestricted root, reachable with a passphrase-less key. |
| `deploy.sh:103`, `deploy.sh:174` | Server authentication disabled, at install time and in every scheduled pass. |
| `deploy.sh:134` | Passwordless `sudo` for the `zabbix` account to `deploy-update.sh`, which checks out a branch and re-runs the installer as root. |
| `deploy.sh:133` | `visudo --file=$sudoers_etc` where `$sudoers_etc` is never assigned anywhere in the tree, with the outcome discarded. The one attempted write to the master sudoers file. |
| `deploy.sh:68` | The peer name is built by stripping the local short name out of the group listing and appending the output of `hostname` past its first dot. On a host whose `hostname` is short, the suffix becomes the short name itself; the filter is an unanchored substring match, so `dc1` also removes `dc10`. |
| `deploy.sh:58` | The same unanchored match decides who holds the PDC emulator role, so either both controllers or neither can believe they do. |
| `deploy.sh:47-55` | The controller count comes from `wc -l` on the group listing with no error handling: a `samba-tool` failure reads as "this is the only controller", and any nested group inflates the count past the refusal threshold. |
| `deploy.sh:30,36,43,51,54,75,113` | Every refusal path leaves with a bare `exit`, which returns the status of the preceding log call. The installer reports success when it has refused to install. |
| `deploy.sh:1` | No `set -e`, no `set -u`, no `set -o pipefail`, and no check that it runs as root. |
| `deploy-update.sh:61-62` | The only check on `git pull` tests `$?` after a pipeline, so it reads the logger's status, never git's. The error branch is unreachable. |
| `deploy-update.sh:69` | Combined with the above, the self re-exec can loop indefinitely as root while the working tree keeps differing from the remote. |
| `deploy-update.sh:36` | It writes its own log inside the git working tree before checking that the tree is clean, so the safe path always refuses on first run and the operator is pushed to `-f`, which is `git reset --hard` as root. |
| `ft_util_sshauth:38` | On first run the key drop-in directory is created root-owned with the caller's umask, and the script exits before the `chown` and `chmod` that would have fixed it. |
| `ft_util_inc_func:203` | A freshly generated secret is written verbatim into a log file created with no mode. |
| `ft_util_file-deploy:67,78` | The destination directory is created only when it already exists; every non-backup file under a target directory is deleted before copying. |
| `etc.zabbix/futur-tech-osync-sysvol.conf:3` | The `sysvolcheck` item always reports success, so its trigger can never fire. |

Two things the audit checked and did **not** confirm, recorded so that they are
not re-reported: the `$S_LOG -s $? ... "returned EXIT_CODE=$?"` idiom is fragile
but not wrong in a simple command, since both expansions happen at the same
moment; and `$(which zabbix_agent2 >/dev/null)` does work, by an obscure rule
about the status of a command with no words.

## What is not verified

The laboratory belongs to another agent, so nothing in this reshaping has been
run against a live domain. Specifically unverified, and worth verifying first:

1. That extended attributes in the `security.` namespace, `security.NTACL` above
   all, survive the transfer, and that `samba-tool ntacl sysvolcheck` still
   passes on the receiving controller afterwards. This is the assumption that
   dropping the post-pass reset rests on.
2. That `samba-tool testparm --suppress-prompt --parameter-name=realm`,
   `samba-tool group listmembers 'Domain Controllers'` and `samba-tool fsmo show`
   produce the shapes the parsers expect. The parsers are tested against recorded
   output in `tests/fixtures/`; the recordings are the thing to confirm.
3. That `pwsh` is present at `/usr/bin/pwsh` on a Debian controller, which is the
   open question of #1 and of `hardensamba-modulekit#6`.
4. That a domain of three or more controllers converges as described.
5. How tightly the service unit can be sandboxed. `ProtectSystem=strict` was
   tried and withdrawn: it leaves everything outside `ReadWritePaths` read-only,
   including `/var/lib/samba`, and `samba-tool` opens the directory databases
   there even to answer a question. A unit that cannot run is worse than a unit
   that is less confined, so the shipped unit uses `ProtectSystem=full`, which
   protects `/usr`, `/boot` and `/etc` and leaves `/var` alone. Tightening it
   again means measuring what `samba-tool` actually writes, on a live controller.

The driver has been checked with PSScriptAnalyzer, which reports nothing, and
has been executed against eight recorded plans under Windows PowerShell 5.1 —
with the `#Requires -Version 7.2` line removed from a scratch copy, since 5.1 is
the only interpreter on the development machine. Those runs cover the exit codes
the plan tolerates, the stop at the first it does not, the allow-list refusal, a
program that cannot be started, a plan version it does not read, and a tolerated
exit code whose step wrote to stderr first — which is what rsync exit 24 does in
production, and which is why the error preference is `Continue` around the
invocation. **It has never been run under PowerShell 7.2**, the version it
requires and the one a Debian controller would use; that interpreter wraps
native stderr differently from 5.1, and confirming the same eight behaviours
under it belongs with the live verification above.
