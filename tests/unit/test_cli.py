"""Test CLI dispatch without starting the server or contacting Garmin."""

from unittest.mock import Mock

import pytest

import garmin_mcp
from garmin_mcp import auth_cli, cli


@pytest.mark.parametrize("args", [[], ["serve"]])
def test_server_dispatch(monkeypatch, args):
    server = Mock()
    monkeypatch.setattr(garmin_mcp, "main", server)
    cli.main(args)
    server.assert_called_once_with()


def test_auth_dispatch(monkeypatch):
    auth = Mock()
    monkeypatch.setattr(auth_cli, "main", auth)
    cli.main(["auth", "--verify", "--token-path", "/example"])
    auth.assert_called_once_with(
        ["--verify", "--token-path", "/example"], prog="garmin-mcp auth"
    )


@pytest.mark.parametrize("args", [["--help"], ["serve", "--help"], ["auth", "--help"]])
def test_help_exits_without_starting_server_or_auth(monkeypatch, capsys, args):
    monkeypatch.setattr(
        garmin_mcp, "main", Mock(side_effect=AssertionError("server started"))
    )
    monkeypatch.setattr(
        auth_cli, "authenticate", Mock(side_effect=AssertionError("login started"))
    )
    with pytest.raises(SystemExit) as exit_info:
        cli.main(args)
    assert exit_info.value.code == 0
    assert "usage:" in capsys.readouterr().out


def test_unknown_command_does_not_start_server(monkeypatch):
    server = Mock()
    monkeypatch.setattr(garmin_mcp, "main", server)
    with pytest.raises(SystemExit) as exit_info:
        cli.main(["unknown"])
    assert exit_info.value.code == 2
    server.assert_not_called()


def test_keyboard_interrupt_does_not_print_traceback(monkeypatch):
    monkeypatch.setattr(garmin_mcp, "main", Mock(side_effect=KeyboardInterrupt))
    cli.main([])
