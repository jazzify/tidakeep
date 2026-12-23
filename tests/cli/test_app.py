from importlib.metadata import version as package_version

from typer.testing import CliRunner

from tidakeep.cli.app import app

runner = CliRunner()


def test_version_option_reports_installed_version():
    """`--version` prints only the version line and exits before app startup."""
    result = runner.invoke(app, ["--version"])

    assert result.exit_code == 0
    assert result.output.strip() == f"tidakeep v{package_version('tidakeep')}"
