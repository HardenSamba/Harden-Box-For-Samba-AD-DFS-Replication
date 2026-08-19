"""The samba-tool output parsers, against recorded output."""

from __future__ import annotations

import pytest

from conftest import fixture
from samba_sysvol_replication import parsing
from samba_sysvol_replication.errors import ReplicationError


# The realm is the last value printed, whatever samba-tool logged before it.
def test_testparm_value_takes_the_printed_value() -> None:
    assert parsing.testparm_value(fixture("testparm-realm.txt")) == "example.com"


# A parameter query that printed nothing is an error, not an empty realm.
def test_testparm_value_rejects_empty_output() -> None:
    with pytest.raises(ReplicationError):
        parsing.testparm_value("   \n\n")


# Group membership arrives as computer accounts; the trailing dollar is not a name.
def test_controller_names_strips_the_account_suffix() -> None:
    assert parsing.controller_names(fixture("dc-listmembers.txt")) == ["dc1", "dc2", "dc3"]


# Duplicate and blank lines must not become duplicate or empty peers.
def test_controller_names_deduplicates_and_drops_blanks() -> None:
    assert parsing.controller_names("DC1$\n\ndc1$\n  \nDC2$\n") == ["dc1", "dc2"]


# The PDC emulator is read from its own line, not from whichever role comes first.
def test_pdc_emulator_name_reads_its_own_role_line() -> None:
    assert parsing.pdc_emulator_name(fixture("fsmo-show.txt")) == "dc2"


# An fsmo listing without the role is a failure the operator has to see.
def test_pdc_emulator_name_rejects_a_listing_without_the_role() -> None:
    with pytest.raises(ReplicationError):
        parsing.pdc_emulator_name("SchemaMasterRole owner: CN=NTDS Settings,CN=DC1,DC=example\n")


# An owner value that names no server is reported rather than silently accepted.
def test_pdc_emulator_name_rejects_an_owner_without_a_server() -> None:
    with pytest.raises(ReplicationError):
        parsing.pdc_emulator_name("PdcEmulationMasterRole owner: DC=example,DC=com\n")


# A computer account, a fully qualified name and a short name are the same controller.
def test_short_name_reduces_every_spelling_to_one() -> None:
    assert parsing.short_name("DC1$") == "dc1"
    assert parsing.short_name("DC1.ad.example.com") == "dc1"
    assert parsing.short_name("  dc1  ") == "dc1"


# The role holder is read from the distinguished name, so dc1 is not dc10.
def test_a_longer_name_is_not_mistaken_for_a_shorter_one() -> None:
    listing = "PdcEmulationMasterRole owner: CN=NTDS Settings,CN=DC10,CN=Servers,DC=example\n"
    assert parsing.pdc_emulator_name(listing) == "dc10"
