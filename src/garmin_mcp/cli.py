"""Command-line entry point for the server and authentication."""

import argparse
import sys


def main(argv: list[str] | None = None) -> None:
    args = sys.argv[1:] if argv is None else argv

    # Let the existing authentication CLI parse its own options and help.
    if args and args[0] == "auth":
        from garmin_mcp.auth_cli import main as auth_main

        auth_main(args[1:], prog="garmin-mcp auth")
        return

    parser = argparse.ArgumentParser(
        prog="garmin-mcp",
        description="Garmin Connect MCP server and authentication.",
    )
    commands = parser.add_subparsers(dest="command", metavar="COMMAND")
    commands.add_parser("serve", help="Run the MCP server (default)")
    commands.add_parser("auth", add_help=False, help="Authenticate or inspect tokens")
    parser.parse_args(args)

    from garmin_mcp import main as server_main

    try:
        server_main()
    except KeyboardInterrupt:
        pass
