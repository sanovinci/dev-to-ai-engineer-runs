"""Ch 6 run: the MCP server side.

Wraps Chapter 3's lookup_stock without changing it. The point of the run is
that the capability is identical on both paths, so the only variable is who
authored the schema and how the call travels.

Requires: mcp (2.x). Run indirectly, via ch6_run.py.
"""

import json

from mcp.server.mcpserver import MCPServer

# --- verbatim from Chapter 3 ---------------------------------------------

INVENTORY = {
    "KB-01": {"name": "keyboard",  "on_hand": 12, "unit_price": 45.00},
    "MS-02": {"name": "mouse",     "on_hand": 0,  "unit_price": 19.50},
    "HS-03": {"name": "headset",   "on_hand": 7,  "unit_price": 89.00},
    "WC-04": {"name": "webcam",    "on_hand": 3,  "unit_price": 62.00},
}


def lookup_stock(query: str) -> str:
    q = query.strip().upper()
    if q in INVENTORY:
        return json.dumps({"sku": q, **INVENTORY[q]})
    for sku, row in INVENTORY.items():
        if row["name"].upper() == q.rstrip("S"):
            return json.dumps({"sku": sku, **row})
    return f"no record for {query}"


# --- the only new code ----------------------------------------------------

server = MCPServer("ch6-inventory")


@server.tool(
    description="Return the stock record for one product. "
                "Accepts a SKU or a product name.",
)
def lookup_stock_tool(query: str) -> str:
    return lookup_stock(query)


if __name__ == "__main__":
    server.run()
