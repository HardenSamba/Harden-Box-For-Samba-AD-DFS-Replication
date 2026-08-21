"""The plan a run hands to the driver, one peer at a time."""

from __future__ import annotations

import json

from samba_sysvol_replication import outcomes, plan, snapshots, transfer
from samba_sysvol_replication.config import Settings
from samba_sysvol_replication.topology import Topology

SETTINGS = Settings()
THREE = ("dc1", "dc2", "dc3")
DOMAIN = Topology(realm="example.com", initiator="dc1", local="dc1", controllers=THREE)


# Every peer gets its own plan, so each runs in a process of its own.
def test_one_plan_per_peer() -> None:
    assert [item.peer for item in plan.build(SETTINGS, DOMAIN)] == ["dc2", "dc3"]


# A peer is named by the directory and reached at an address, and the plan carries both.
def test_a_plan_carries_the_name_and_the_address() -> None:
    first = plan.build(SETTINGS, DOMAIN)[0]
    assert (first.peer, first.address) == ("dc2", "dc2.example.com")


# The plan is the same on every run, so a failure can be reproduced from the journal.
def test_the_plan_is_stable() -> None:
    assert plan.build(SETTINGS, DOMAIN) == plan.build(SETTINGS, DOMAIN)


# A controller with no peer plans nothing rather than planning an empty transfer.
def test_a_lone_controller_plans_nothing() -> None:
    alone = Topology(realm="example.com", initiator="dc1", local="dc1", controllers=("dc1",))
    assert plan.build(SETTINGS, alone) == ()


# Each peer's plan is one write followed by one read back.
def test_each_plan_holds_both_directions() -> None:
    assert all(len(item.steps) == 2 for item in plan.build(SETTINGS, DOMAIN))


# The driver reads the plan as JSON, so nothing in it may resist serialisation.
def test_the_plan_survives_json() -> None:
    first = plan.build(SETTINGS, DOMAIN)[0]
    restored = json.loads(json.dumps(first.as_dict()))
    assert restored["peer"] == first.peer
    assert restored["steps"] == [list(step) for step in first.steps]


# Tickets 3, 4 and 5 read this shape, so it says which version it is.
def test_the_plan_is_versioned() -> None:
    assert plan.build(SETTINGS, DOMAIN)[0].as_dict()["schemaVersion"] == plan.SCHEMA_VERSION


# The driver refuses anything not on the list, so the plan cannot name a shell.
def test_the_plan_names_what_the_driver_may_run() -> None:
    allowed = plan.build(SETTINGS, DOMAIN)[0].as_dict()["allowed"]
    assert allowed == [transfer.RSYNC]


# Which exit codes are tolerable is a decision, so it travels with the plan
# rather than being reinvented in the driver.
def test_the_plan_carries_the_tolerated_exit_codes() -> None:
    assert plan.build(SETTINGS, DOMAIN)[0].as_dict()["tolerated"] == sorted(outcomes.TOLERATED)


# The exclusions a run prepares are the ones the plan tells rsync to read.
def test_the_plan_points_at_this_peer_s_exclusions() -> None:
    first = plan.build(SETTINGS, DOMAIN)[0]
    expected = str(snapshots.exclude_path(SETTINGS, "dc2"))
    assert all(expected in step for step in first.steps)
