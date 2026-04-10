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

import mcp_knowledgehelper.server as server_module


class GraphOnlyToolSurfaceTests(unittest.TestCase):
    def test_operational_tools_remain_available(self) -> None:
        self.assertTrue(callable(server_module.kb_project_status))
        self.assertTrue(callable(server_module.kb_get_project_state))
        self.assertTrue(callable(server_module.kb_get_graph_projection))


if __name__ == "__main__":
    unittest.main()
