import re
import tomllib
from pathlib import Path

import pytest
from typer.testing import CliRunner

import yvi_mcp
from yvi_mcp.cli import app


@pytest.mark.req("CON-10")
def test_package_imports_and_has_version():
    assert re.fullmatch(r"\d+\.\d+\.\d+", yvi_mcp.__version__)
    assert yvi_mcp.__version__ == "1.0.0"
    pyproject = tomllib.loads((Path(__file__).resolve().parents[2] / "pyproject.toml").read_text("utf-8"))
    assert pyproject["project"]["version"] == yvi_mcp.__version__  # one version for package and release


@pytest.mark.req("IR-5")
def test_version_command_prints_version():
    result = CliRunner().invoke(app, ["version"])
    assert result.exit_code == 0
    assert result.stdout.strip() == "1.0.0"
