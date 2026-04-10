from __future__ import annotations

import sys
import types
import unittest

if "mcp.server.fastmcp" not in sys.modules:
    mcp_module = types.ModuleType("mcp")
    server_package = types.ModuleType("mcp.server")
    fastmcp_module = types.ModuleType("mcp.server.fastmcp")

    class FastMCP:
        def __init__(self, name: str) -> None:
            self.name = name

        def tool(self):
            def decorator(func):
                return func

            return decorator

        def run(self, transport: str = "stdio") -> None:
            return None

    fastmcp_module.FastMCP = FastMCP
    sys.modules["mcp"] = mcp_module
    sys.modules["mcp.server"] = server_package
    sys.modules["mcp.server.fastmcp"] = fastmcp_module

import mcp_lightrag.server as server_module


class GraphOnlyToolSurfaceTests(unittest.TestCase):
    def test_query_tools_are_removed_from_server_surface(self) -> None:
        self.assertFalse(hasattr(server_module, "lightrag_query"))
        self.assertFalse(hasattr(server_module, "lightrag_query_context"))
        self.assertFalse(hasattr(server_module, "lightrag_query_compact"))

    def test_operational_tools_remain_available(self) -> None:
        self.assertTrue(callable(server_module.kb_project_status))
        self.assertTrue(callable(server_module.kb_get_project_state))
        self.assertFalse(hasattr(server_module, "lightrag_health"))
        self.assertFalse(hasattr(server_module, "lightrag_ingest_project"))
        self.assertFalse(hasattr(server_module, "lightrag_sync_changed_project"))
        self.assertFalse(hasattr(server_module, "lightrag_pipeline_status"))
        self.assertFalse(hasattr(server_module, "lightrag_track_status"))


if __name__ == "__main__":
    unittest.main()
