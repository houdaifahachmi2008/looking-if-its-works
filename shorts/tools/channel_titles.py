"""Print the titles of recent videos on the connected YouTube channel (to avoid repeating topics)."""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from composio_mcp import MCP

CHANNEL_ID = "UCu4Q_3jYCog14cWmM-TYNXg"

c = MCP()
r = c.call("COMPOSIO_MULTI_EXECUTE_TOOL", {"tools": [{"tool_slug": "YOUTUBE_LIST_CHANNEL_VIDEOS",
            "arguments": {"channelId": CHANNEL_ID, "maxResults": 50, "part": "snippet"}}],
            "thought": "list recent channel videos"})
txt = "\n".join(x.get("text", "") for x in r["content"])
titles = []
def walk(o):
    if isinstance(o, dict):
        sn = o.get("snippet")
        if isinstance(sn, dict) and sn.get("title"):
            titles.append((sn.get("publishedAt", ""), sn["title"]))
        for v in o.values(): walk(v)
    elif isinstance(o, list):
        for v in o: walk(v)
try:
    walk(json.loads(txt))
except Exception:
    print(txt[:3000]); sys.exit(0)
for p, t in sorted(set(titles), reverse=True): print(p[:10], t)
