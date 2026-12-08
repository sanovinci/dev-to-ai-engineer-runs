"""Re-time only the connect phase (spawn + initialize) and tools/list, n=5,
with the OS page cache warm. Compared against the run's single cold 5.9986s,
this bounds how much of that was cold import rather than protocol."""
import asyncio, statistics, sys, time
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

async def main():
    params = StdioServerParameters(command=sys.executable, args=["ch6_server.py"])
    inits, lists = [], []
    for _ in range(5):
        t0 = time.perf_counter()
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                inits.append(time.perf_counter() - t0)
                t1 = time.perf_counter()
                await session.list_tools()
                lists.append(time.perf_counter() - t1)
    for name, ts in (("init_seconds", inits), ("list_seconds", lists)):
        print(f"{name:14s} n=5 mean={statistics.mean(ts):.4f} "
              f"median={statistics.median(ts):.4f} "
              f"min={min(ts):.4f} max={max(ts):.4f}")
    print("samples init:", [round(x, 4) for x in inits])

asyncio.run(main())
