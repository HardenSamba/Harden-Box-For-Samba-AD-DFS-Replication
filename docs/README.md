Documentation for samba-sysvol-replication. English only.

- [strategy.md](strategy.md) — why replication is a script over a file transport
  rather than an implementation of the Microsoft file replication protocols,
  what that costs, and what is still open. Closes issue #1.
- [upstream-audit.md](upstream-audit.md) — what was imported from
  futur-tech-osync-sysvol, what survived the reshaping, and why. Closes issue #2.
- [replication.md](replication.md) — the operator's document: what a pass does,
  what it guarantees, what it does not do yet, and what to do before enabling
  the timer.
