# The replication strategy, and the option that was rejected

This document exists so that the question is not reopened. It records what was
decided, what it costs, and what it forecloses. The decision itself was taken in
issue #1; commit `4d6da4f` put it into `MODULE.yaml` and the README before this
document existed, which is why the reasoning had to be written down afterwards.

## The decision

**Replication is driven by a script over a file transport. Neither `[MS-FRS1]`
nor `[MS-FRS2]` is implemented, and neither will be.**

A pass moves the contents of `/var/lib/samba/sysvol` between controllers over
SSH, with `rsync` as the transport, driven by a PowerShell script. That is the
whole of the mechanism. There is no replication protocol on the wire that a
Windows domain controller would recognise.

## What was rejected, and what it would have been

Windows replicates SYSVOL with one of two protocols, and Samba implements
neither.

- **`[MS-FRS1]`**, the File Replication Service, is the NTFRS protocol used by
  domains at the Windows 2000 and 2003 functional levels. It is an RPC protocol
  with its own staging area and change orders.
- **`[MS-FRS2]`**, Distributed File System Replication, replaced it from Windows
  Server 2008 and is what a modern domain uses. It is an RPC protocol carrying
  version vectors, update sequence numbers and Remote Differential Compression,
  and it maintains a replicated database of file metadata alongside the files.

Implementing either means implementing a protocol, a database and a conflict
model, and then interoperating with Microsoft's implementation of the same,
which is the part that cannot be checked against a specification alone. That is
why the Samba project documents a manual `rsync` procedure instead, and why the
project this module was forked from exists at all: it automates that documented
workaround.

The rejected option is therefore not a smaller version of what was built. It is
a different, much larger piece of work, whose only justification would be
interoperating with a Windows domain controller.

## The three consequences to carry

1. **Scope.** SYSVOL will not replicate with a Windows domain controller. This
   module replicates between Samba controllers that run it, and nowhere else. A
   mixed Samba and Windows domain has to solve SYSVOL another way. The README
   states this without hedging, in the Status section.
2. **Runtime dependency.** PowerShell becomes a dependency of every domain
   controller that runs this module, not of a workstation or of an
   administrator's laptop. It is declared in `MODULE.yaml` under
   `requires.debian_packages` and belongs in `debian/control` as a `Depends`.
   See *How PowerShell reaches a Debian controller* below, which is the part of
   this decision that is not yet settled.
3. **A declared exception to the Python-only rule.** Contract 7.1 makes Python
   the language. The driver is not Python, so `MODULE.yaml` carries a
   `language.exceptions` entry naming the component, the language and the reason.
   Contract 7.5 recognises three exceptions — PowerShell cmdlet surfaces, browser
   front-ends and Windows-side test scripts — and a replication driver is none of
   them. That gap is real and is discussed below.

## How PowerShell reaches a Debian controller

**This is the open part of the decision, and it is not this module's to close.**

Contract 7.2 requires runtime dependencies to be available as Debian packages in
stable. PowerShell is not in the Debian archive; Microsoft publishes it from its
own repository. Two routes were named in issue #1:

| Route | What it costs |
|---|---|
| Microsoft's APT repository | Every domain controller in every deployment trusts a third-party archive and its signing key, for a large runtime, on the machine that holds the directory. Updates arrive on a schedule nobody in this ecosystem controls. The package becomes installable, and contract 7.2 is bent rather than met. |
| A `.deb` carried in the ecosystem's own archive | The ecosystem takes on redistribution, and with it the duty to ship security updates for a runtime it does not maintain. This is the heavier of the two, not the lighter one: it converts a trust problem into a maintenance obligation. |

There is a third route that issue #1 did not name and that is worth naming here,
because the reshaping in issue #2 changed the stakes: **write the driver in
Python and drop the exception.** Until #2, the exception described a component
that did not exist, and the engine doing the work was vendored shell. After #2
the driver is the only execution path a pass has, so the dependency is now load
bearing. Python would satisfy contract 7.2 with nothing added to any controller.
Recording this is not the same as reopening the decision: the decision stands
until its owner changes it.

**Evidence not gathered.** Issue #1 asks for the output of
`apt-cache policy powershell` on Debian stable as the evidence that justifies the
chosen route. It is not in this document, because no Debian system is available
to this work: the laboratory belongs to another agent and nothing here may start
it. That one command is what remains before the route can be chosen on evidence
rather than on recollection, and it should be run before this question is
answered. Everything else issue #1 asks for is in this document.

The route also cannot be chosen here for a second reason: it is a decision about
what the ecosystem asks its operators to trust, which belongs to the owner and to
`hardensamba-modulekit#6`, not to a module.

Note that depending on the `samba-powershell` module does not answer the question
either. That module declares the same `powershell` package rather than providing
it, so the dependency would simply move.

## The contract gap

Contract 7.5 lists three recognised non-Python exceptions. A replication driver
is not one of them, so the entry in `MODULE.yaml` records a component the
contract does not currently allow. Either 7.5 grows a fourth category, or this
component is waived explicitly, or the driver becomes Python. This has to be
settled in `hardensamba-modulekit`, which cannot be changed from here; the
request is written into the pull request that adds this document.

## The transport, and what issue #2 decided

Issue #1 deliberately left one question open: whether the driver calls the
vendored `osync.sh` engine or drives `rsync` directly and owns its own state.
The criteria recorded for that choice were:

- whether the engine's state machine holds anything genuinely hard to rebuild;
- whether keeping it would mean carrying a second, undeclared implementation
  language;
- whether the tickets that follow — conflicts, verification, metrics — can be
  built on top of it, or only on top of parsing its log.

Issue #2 made the call: the engine is dropped and the driver runs `rsync`
directly. `docs/upstream-audit.md` records that decision with the evidence that
settled it, including that the engine's conflict handling turned out to be a
single `rsync` flag and an advisory list that is disabled by default.

## What a reader should be able to answer after this

- Why FRS and DFS-R were rejected: they are RPC protocols with their own
  databases and conflict models, Samba implements neither, and implementing one
  is a project rather than a feature.
- What is lost by rejecting them: interoperability with a Windows domain
  controller, permanently.
- What is gained: something installable, schedulable and monitorable, built on
  the workaround the Samba project already documents.
- What is still open: how PowerShell is to reach a Debian controller, and
  whether the contract admits a replication driver as a non-Python component.
