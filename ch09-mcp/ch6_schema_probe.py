"""Ch 6 probe: what channels feed a description onto a property?

Four variants of the same one-arg tool, registered on one MCPServer, then
read back through the server's own tool listing. No network.
"""
import asyncio, json
from typing import Annotated
from pydantic import Field
from mcp.server.mcpserver import MCPServer

server = MCPServer("ch6-probe")

# A: exactly what ch6_server.py does today -- decorator description, bare arg.
@server.tool(description="Return the stock record for one product. "
                         "Accepts a SKU or a product name.")
def variant_a(query: str) -> str:
    return query

# B: docstring only, including an Args: section naming the param.
@server.tool()
def variant_b(query: str) -> str:
    """Return the stock record for one product.

    Args:
        query: SKU or product name, e.g. KB-01 or keyboard
    """
    return query

# C: Annotated + Field(description=...)
@server.tool(description="Return the stock record for one product. "
                         "Accepts a SKU or a product name.")
def variant_c(
    query: Annotated[str, Field(description="SKU or product name, e.g. KB-01 or keyboard")]
) -> str:
    return query

# D: default-value Field(description=...)
@server.tool(description="Return the stock record for one product. "
                         "Accepts a SKU or a product name.")
def variant_d(
    query: str = Field(description="SKU or product name, e.g. KB-01 or keyboard")
) -> str:
    return query


async def main():
    tools = await server.list_tools()
    for t in sorted(tools, key=lambda x: x.name):
        prop = t.input_schema.get("properties", {}).get("query", {})
        print(f"--- {t.name} ---")
        print("  tool.description :", json.dumps(t.description))
        print("  query property   :", json.dumps(prop, sort_keys=True))
        print("  has description  :", "description" in prop)
        print()

asyncio.run(main())
