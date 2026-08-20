"""The manifest, the packaging and the strategy document, checked against each other."""

from __future__ import annotations

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


# The manifest, as the validator reads it.
def manifest() -> dict[str, object]:
    loaded = yaml.safe_load((ROOT / "MODULE.yaml").read_text(encoding="utf-8"))
    assert isinstance(loaded, dict)
    return loaded


# The Debian source package name and the runtime dependencies control declares.
def control() -> tuple[str, str]:
    text = (ROOT / "debian" / "control").read_text(encoding="utf-8")
    source = re.search(r"^Source:\s*(\S+)", text, re.MULTILINE)
    depends = re.search(r"^Depends:\s*(.+)$", text, re.MULTILINE)
    assert source is not None and depends is not None
    return source.group(1), depends.group(1)


# Contract 12.2: the repository name, the module name and the source package
# name are one name, and the validator checks the last two against each other.
def test_the_source_package_is_the_module() -> None:
    assert control()[0] == manifest()["name"]


# A dependency the manifest declares but the package does not is a controller
# that installs the module and cannot run it.
def test_every_declared_dependency_is_a_package_dependency() -> None:
    requires = manifest()["requires"]
    assert isinstance(requires, dict)
    declared = requires.get("debian_packages", [])
    assert isinstance(declared, list) and declared
    missing = [name for name in declared if name not in control()[1]]
    assert missing == []


# The decision that puts a non-Python component in a Python module is recorded
# where the contract requires it, with a reason rather than a bare entry.
def test_the_language_exception_carries_its_reason() -> None:
    language = manifest()["language"]
    assert isinstance(language, dict)
    assert language["primary"] == "python"
    exceptions = language["exceptions"]
    assert isinstance(exceptions, list)
    powershell = [entry for entry in exceptions if entry["language"] == "powershell"]
    assert powershell and powershell[0]["reason"].strip()


# The reasoning behind that exception has somewhere to live, and says what it
# rejected: a reader must be able to answer why FRS and DFS-R were not built.
def test_the_strategy_document_names_the_rejected_option() -> None:
    strategy = (ROOT / "docs" / "strategy.md").read_text(encoding="utf-8")
    assert "[MS-FRS1]" in strategy and "[MS-FRS2]" in strategy
    assert "powershell" in strategy.lower()


# PowerShell is declared as a runtime dependency, so the document that explains
# it has to be reachable from the front door rather than only from docs/.
def test_the_readme_points_at_the_strategy() -> None:
    assert "docs/strategy.md" in (ROOT / "README.md").read_text(encoding="utf-8")
