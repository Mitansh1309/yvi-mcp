import re

import pytest
from typer.testing import CliRunner

import yvi_mcp
from yvi_mcp.cli import app


@pytest.mark.req("CON-10")
def test_package_imports_and_has_version():
    assert re.fullmatch(r"\d+\.\d+\.\d+", yvi_mcp.__version__)
    assert yvi_mcp.__version__ == "0.1.0"


@pytest.mark.req("IR-5")
def test_version_command_prints_version():
    result = CliRunner().invoke(app, ["version"])
    assert result.exit_code == 0
    assert result.stdout.strip() == "0.1.0"


@pytest.mark.req("IR-5")
@pytest.mark.parametrize(
    "args", [["auth", "status"], ["auth", "login"], ["cache", "clear"], ["quota", "status"]]
)
def test_sub_commands_are_stubs_until_implemented(args):
    result = CliRunner().invoke(app, args)
    assert result.exit_code == 2
    assert "not implemented yet" in result.output
