"""Compatibility helpers for existing direct-call integration tests."""

from unittest.mock import MagicMock

from mcp.server import MCPServer
from mcp.types import CallToolResult

from garmin_mcp import (
    activity_analysis,
    activity_management,
    calendar_events,
    challenges,
    courses,
    data_management,
    devices,
    gear_management,
    health_wellness,
    nutrition,
    training,
    user_profile,
    weight_management,
    womens_health,
    workout_builders,
    workouts,
)

# Keep aligned with the module registrations in garmin_mcp.main.
MODULES = [
    activity_management,
    health_wellness,
    user_profile,
    devices,
    gear_management,
    weight_management,
    challenges,
    training,
    workouts,
    data_management,
    womens_health,
    nutrition,
    workout_builders,
    courses,
    activity_analysis,
    calendar_events,
]


async def registered_tools():
    """Collect tool definitions without authenticating or contacting Garmin."""
    app = MCPServer("Garmin test")
    client = MagicMock()
    for module in MODULES:
        module.configure(client)
        module.register_tools(app)
    return await app.list_tools()


class FastMCP(MCPServer):
    """Expose the v1 direct-call shape while exercising the v2 server."""

    async def call_tool(self, name, arguments, context=None):
        result = await super().call_tool(name, arguments, context)
        if not isinstance(result, CallToolResult):
            raise AssertionError("Unexpected interactive tool result")
        return result.content, result.structured_content
