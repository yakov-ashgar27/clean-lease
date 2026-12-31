# מגיש: יעקב א.
"""שרת MCP: חושף את הכלים בפרוטוקול פתוח. הסוכן מתחבר אליו כלקוח, וגם לקוח MCP או כל לקוח MCP אחר יכול.

הרצה עצמאית:  python -m cleanlease.mcp_server
"""
import json

from mcp import Client
from mcp.server.mcpserver import MCPServer

from .tools import TOOLS

server = MCPServer("clean-lease")
for fn in TOOLS:
    server.add_tool(fn)


class ToolBox:
    """לקוח MCP שהסוכן משתמש בו. כל קריאה לכלי עוברת בפרוטוקול ונרשמת."""

    def __init__(self):
        self.calls = []

    async def __aenter__(self):
        self._client = Client(server)
        self.session = await self._client.__aenter__()
        self.specs = (await self.session.list_tools()).tools
        return self

    async def __aexit__(self, *a):
        return await self._client.__aexit__(*a)

    async def call(self, name, **args):
        res = await self.session.call_tool(name, args)
        text = "".join(getattr(c, "text", "") for c in res.content)
        try:
            out = json.loads(text)
        except ValueError:
            out = {"ok": False, "error": text[:300]}
        self.calls.append((name, args, out))
        return out

    def openai_specs(self):
        return [{"type": "function", "function": {"name": t.name, "description": t.description, "parameters": t.input_schema}} for t in self.specs]


if __name__ == "__main__":
    server.run()
