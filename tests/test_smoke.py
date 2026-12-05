"""Smoke tests for the installed ``miles`` package."""

import tomllib
from importlib.metadata import version
from pathlib import Path

import miles

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_version_comes_from_package_metadata() -> None:
    assert miles.__version__ == version("miles")


def test_version_matches_pyproject() -> None:
    with (REPO_ROOT / "pyproject.toml").open("rb") as f:
        project_version = tomllib.load(f)["project"]["version"]
    assert miles.__version__ == project_version


def test_package_loads_from_src_layout() -> None:
    package_dir = Path(miles.__file__).resolve().parent
    assert package_dir == REPO_ROOT / "src" / "miles"
