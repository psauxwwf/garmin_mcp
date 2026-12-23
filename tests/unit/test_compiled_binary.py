"""Optional offline protocol smoke test for the Nuitka executable."""

import json
import os
from pathlib import Path
import select
import subprocess
import time

import pytest


@pytest.mark.skipif(
    not os.environ.get("GARMIN_MCP_TEST_BINARY"),
    reason="Run task test:binary after building the executable",
)
@pytest.mark.parametrize("args", [["--help"], ["serve", "--help"], ["auth", "--help"]])
def test_compiled_binary_help_is_offline(tmp_path, args):
    binary = Path(os.environ["GARMIN_MCP_TEST_BINARY"]).resolve()
    result = subprocess.run(
        [str(binary), *args],
        env={"HOME": str(tmp_path), "PATH": os.defpath, "LANG": "C.UTF-8"},
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    assert "usage:" in result.stdout
    assert "Trying to login" not in result.stderr


@pytest.mark.skipif(
    not os.environ.get("GARMIN_MCP_TEST_BINARY"),
    reason="Run task test:binary after building the executable",
)
def test_compiled_binary_serves_mcp_without_credentials(tmp_path):
    binary = Path(os.environ["GARMIN_MCP_TEST_BINARY"]).resolve()
    process = subprocess.Popen(
        [str(binary)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        env={"HOME": str(tmp_path), "PATH": os.defpath, "LANG": "C.UTF-8"},
        bufsize=0,
    )
    pending = b""

    def send(message):
        process.stdin.write(json.dumps(message).encode() + b"\n")

    def receive(request_id):
        nonlocal pending
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            if b"\n" not in pending:
                ready, _, _ = select.select(
                    [process.stdout], [], [], max(0, deadline - time.monotonic())
                )
                assert ready, "Timed out waiting for the compiled server"
                chunk = os.read(process.stdout.fileno(), 65536)
                assert chunk, f"Compiled server exited: {process.poll()}"
                pending += chunk
                continue
            line, pending = pending.split(b"\n", 1)
            message = json.loads(line)
            if message.get("id") == request_id:
                assert "error" not in message, message
                return message["result"]
        pytest.fail("Timed out waiting for the compiled server")

    try:
        send(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-03-26",
                    "capabilities": {},
                    "clientInfo": {"name": "offline-smoke-test", "version": "1"},
                },
            }
        )
        assert receive(1)["serverInfo"]["name"]
        send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        send({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
        tools = receive(2)["tools"]
        assert any(tool["name"] == "preview_cycling_workout" for tool in tools)
        send(
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {
                    "name": "preview_cycling_workout",
                    "arguments": {
                        "name": "Offline",
                        "steps": [{"duration_seconds": 60}],
                    },
                },
            }
        )
        result = receive(3)
        assert not result.get("isError", False), result
        assert "Offline" in json.dumps(result)
    finally:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
        process.stdin.close()
        process.stdout.close()
