# How replication works, and what it does not do yet

This is the operator's document. It says what a pass does, what it guarantees,
and — at least as important at version 0.1.0 — what it does not. The reasoning
behind each decision is in [upstream-audit.md](upstream-audit.md).

**Nothing here has been run against a live domain.** The module is offline-tested
only. Read *Before you enable the timer* before you enable the timer.

## The shape of a pass

The controller holding the **PDC emulator** FSMO role drives replication. Every
controller runs the same timer; a controller that does not hold the role logs one
line saying so and exits successfully, so transferring the role moves replication
with it on the next run and needs no reinstallation.

A run begins by **discovering** the domain, once: `samba-tool testparm` for the
realm, `samba-tool fsmo show` for the role holder, and
`samba-tool group listmembers 'Domain Controllers'` for the controllers. If this
machine is not among them, the run fails loudly rather than deciding it has
nothing to do.

Then, for each peer in turn, one peer at a time:

1. **Inventory.** Both sides are listed with `rsync --list-only`, which transfers
   nothing, and compared with what they held on the previous pass.
2. **Exclude.** Anything that was there last time and is now on one side only is
   a deletion nobody has propagated. It is written to
   `/var/lib/samba-sysvol-replication/exclude-<peer>.txt`.
3. **Transfer.** The PowerShell driver, in a process of its own, runs two `rsync`
   invocations: this controller to the peer, then the peer back to this
   controller. Both honour the exclusions. Both preserve POSIX ACLs and extended
   attributes. Neither deletes.
4. **Check the peer.** `samba-tool ntacl sysvolcheck` runs on the peer. A peer
   Samba is not satisfied with fails the run.

After every peer, `samba-tool ntacl sysvolcheck` runs once on this controller.

`samba-sysvol-replication plan` prints exactly what step 3 would run, and starts
nothing.

## What it guarantees

- **A change made anywhere reaches everywhere.** A file created or edited on any
  controller reaches the PDC emulator on the next run, and the other controllers
  on the run after that. Worst case with the shipped ten-minute timer is about
  **twenty-two minutes** peer to peer, and about eleven from the PDC emulator.
- **The security descriptors travel.** POSIX ACLs and extended attributes,
  including `security.NTACL`, are carried. Copying the files without them is what
  makes Group Policy stop applying while every file is present.
- **A tie goes to the PDC emulator.** The pass writes before it reads, so on two
  copies with the same timestamp the role holder's wins.
- **An unknown peer is not talked to.** See *Host keys*.

## What it does not do yet

Read this list before deciding the module is finished.

- **Deletions do not propagate.** A file deleted on one controller stays deleted
  there and stays present on the others. It is not resurrected — that is the
  point of steps 1 and 2 — but nothing removes it elsewhere either. It simply
  stops replicating, in both directions, until ticket #3 lands. `sysvolcheck`
  will not notice; nothing reports the divergence yet.
- **Conflicts are not resolved.** Two controllers editing the same file between
  passes is settled by modification time, and nothing records that it happened.
  Ticket #3 owns the rule.
- **There is no verification mode.** The ordinary pass compares by size and
  timestamp, not by checksum, which is what makes a ten-minute interval
  affordable. A file edited in place without its size or timestamp changing is
  not detected. Ticket #4 owns the exhaustive comparison.
- **There are no metrics.** The journal is the record. Ticket #5 owns this.
- **A controller that has never driven a pass has no memory of one.** The record
  of what both sides held lives in `state_dir` on the controller that drove, and
  nowhere else. So when the PDC emulator role moves to a controller that has
  never held it, its first pass with each peer starts from an empty record: it
  cannot tell a deletion nobody propagated from new content, and such a deletion
  can come back. The run logs a warning naming the peer when this happens.

  Two ways to avoid it, until ticket #3 propagates deletions and the situation
  stops existing: copy `/var/lib/samba-sysvol-replication/seen-*.txt` to the new
  role holder before transferring the role, or transfer the role only when you
  know no deletion is outstanding.
- **There is no lock.** systemd will not start a second run while one is active,
  which covers the timer firing over a long pass. It does not stop an operator
  running `samba-sysvol-replication replicate` by hand at the same time. Do not.
- **A run in flight delays the next.** The timer interval is a floor, not a
  guarantee.

## Host keys

Every transfer runs with `StrictHostKeyChecking=yes` against
`/etc/hardensamba/samba-sysvol-replication/known_hosts`, and with
`GlobalKnownHostsFile=/dev/null` so that nothing outside that file can authorise
a peer. A peer whose key is unknown, or whose key has changed, fails the pass.

Record a key by confirming an expectation, not by accepting what answers. On the
peer's own console:

```bash
ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub
```

Then, on this controller:

```bash
samba-sysvol-replication trust dc2 --expect SHA256:....
```

The command prints the fingerprint of every key it is about to record and asks
before writing. `--yes` skips the question but requires `--expect`: recording a
key unseen is the failure this command exists to prevent.

If a peer is rebuilt, its host key changes and the pass will fail. That is
correct behaviour. Remove the old line from `known_hosts` deliberately, having
read the new fingerprint on the rebuilt controller's console, and record it
again. A machine-in-the-middle looks exactly like a rebuilt controller, and the
fingerprint is the only thing that tells them apart.

## Privilege, stated plainly

The inbound half of a pass must run as root on the receiving controller, because
`security.NTACL` is not writable otherwise. `install.sh` therefore creates a
system account `samba-sysvol-repl` and one `sudo` grant for `rsync`, plus one for
the read-only `samba-tool ntacl sysvolcheck`.

**`rsync` as root can read and write anywhere.** The grant is narrower than the
one the imported base wrote — that one included `bash`, which is simply root —
but it is not unprivileged. Two consequences follow:

- The private key at `/etc/hardensamba/samba-sysvol-replication/id_ed25519` is a
  domain credential, not a file-sync convenience: write access to SYSVOL is code
  execution on every domain member. Treat it as you would a Domain Admin
  password. A cloned controller must be given a new one.
- Pinning the grant to the SYSVOL subtree with a forced command in the peer's
  `authorized_keys` is the next step. It needs verification against a live
  domain, so it belongs to the packaging ticket rather than to this one.

## Files

| Path | What |
|---|---|
| `/etc/hardensamba/samba-sysvol-replication/replication.conf` | Settings. `install.sh` writes it once and never overwrites it; it becomes a Debian conffile, so that upgrades keep your edits, when ticket #6 builds the package. |
| `/etc/hardensamba/samba-sysvol-replication/known_hosts` | The peer keys this controller accepts. |
| `/etc/hardensamba/samba-sysvol-replication/id_ed25519` | The transport key. |
| `/var/lib/samba-sysvol-replication/seen-<peer>.txt` | What both sides held at the last pass. |
| `/var/lib/samba-sysvol-replication/exclude-<peer>.txt` | What this pass must leave alone. |
| `/var/lib/samba-sysvol-replication/plan-<peer>.json` | What the driver was asked to run. |

Nothing the module writes is ever placed inside the share it replicates. The
module refuses to start if configuration puts it there — that mistake is how the
imported engine ended up keeping its state, its backups and thirty days of
deleted files inside an exported SMB share.

## Before you enable the timer

1. Install on **every** controller. A controller without the account and the
   `sudo` grant cannot receive.
2. Exchange keys and record host keys in both directions.
3. Read what a run would do, and confirm the peer list is the one you expect:

   ```bash
   samba-sysvol-replication status
   samba-sysvol-replication plan
   ```

4. Run one pass by hand, on the PDC emulator, and read the result:

   ```bash
   samba-sysvol-replication replicate
   ```

5. Only then enable the timer, on every controller:

   ```bash
   systemctl enable --now samba-sysvol-replication.timer
   ```

To change the interval, use a drop-in rather than editing the shipped unit:

```bash
systemctl edit samba-sysvol-replication.timer
```

## Reading a run

```bash
systemctl status samba-sysvol-replication.service
journalctl -u samba-sysvol-replication.service -n 50
```

The unit fails when a transfer failed, when a peer could not be reached, or when
`samba-tool ntacl sysvolcheck` was not satisfied on either side. It succeeds when
this controller does not hold the PDC emulator role, which is the normal state of
every controller but one.

`rsync` exit 24 — files vanished while the share was being read — is expected on
a live SYSVOL and does not fail a run. Exit 23, a partial transfer, does: it
means SYSVOL is not consistent, which is the thing this module exists to report.

## The interface tickets #3, #4 and #5 build on

The plan the driver reads, and the report it prints, both carry `schemaVersion`.
Treat them as an interface: a plan names the peer, the programs the driver is
allowed to run, the exit codes that are tolerable, and the command lines. The
report names the same version, the peer, one record per step attempted, and the
exit code of the step that failed. Change the shape, change the version.
