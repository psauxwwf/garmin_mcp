"""Project metadata regression tests."""

from pathlib import Path

from packaging.requirements import Requirement
from packaging.specifiers import Specifier

import tomllib


def test_project_caps_mcp_to_v2_series() -> None:
    """The server implements the MCP v2 API."""
    repo_root = Path(__file__).resolve().parents[2]
    with (repo_root / "pyproject.toml").open("rb") as pyproject_file:
        project = tomllib.load(pyproject_file)["project"]

    requirements = [Requirement(dependency) for dependency in project["dependencies"]]
    mcp_requirement = next(
        (req for req in requirements if req.name.lower() == "mcp"), None
    )

    assert mcp_requirement is not None
    assert Specifier("<3") in set(mcp_requirement.specifier)
    assert Specifier(">=2.4.1") in set(mcp_requirement.specifier)
