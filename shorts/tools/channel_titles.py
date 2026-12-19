"""Print the titles of ALL videos on the connected YouTube channel (to avoid repeating topics).
Runs the listing inside Composio's workbench, because direct tool calls truncate long responses."""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from composio_mcp import MCP
from stats import REMOTE

c = MCP()
r = c.call("COMPOSIO_REMOTE_WORKBENCH", {"code_to_execute": REMOTE, "thought": "channel titles",
                                         "current_step": "FETCHING_TITLES"})
stdout = json.loads("\n".join(x.get("text", "") for x in r["content"]))["data"]["stdout"]
rows = json.loads(stdout.split("ROWS", 1)[1].strip())
for vid, title, published, views, likes, comments in sorted(rows, key=lambda r: r[2], reverse=True):
    print(published[:10], f"{views:>6} views ", title)
