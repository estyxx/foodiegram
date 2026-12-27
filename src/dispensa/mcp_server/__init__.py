from dispensa.mcp_server import food_tools, pantry_tools, server, write_tools
from dispensa.mcp_server.runtime import mcp

# Importing the tool modules registers their tools on `mcp`.
__all__ = ["food_tools", "mcp", "pantry_tools", "server", "write_tools"]
