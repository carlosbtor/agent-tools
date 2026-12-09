# /// script
# requires-python = ">=3.10"
# dependencies = ["mcp>=1.2,<2"]
# ///
"""Smoke test: start server.py over stdio and call read-only tools.
Usage: uv run test_client.py [YYYY-MM-DD]   (day for my_timesheets, default today)"""
import asyncio, sys
from datetime import date
from pathlib import Path
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

SERVER = str(Path(__file__).with_name("server.py"))
DAY = sys.argv[1] if len(sys.argv) > 1 else date.today().isoformat()


async def main():
    params = StdioServerParameters(command="uv", args=["run", SERVER])
    async with stdio_client(params) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()
            tools = await s.list_tools()
            print("tools:", [t.name for t in tools.tools])
            for name, args in [("whoami", {}),
                               ("my_timesheets", {"date_from": DAY, "date_to": DAY})]:
                res = await s.call_tool(name, args)
                text = "".join(c.text for c in res.content if hasattr(c, "text"))
                print(f"{name}: error={res.isError} -> {text[:400]}")

asyncio.run(main())
