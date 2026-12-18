"""Minimal streamable-HTTP MCP client for Composio Connect (key injected by the network proxy)."""
import json, sys, urllib.request

URL = "https://connect.composio.dev/mcp"

class MCP:
    def __init__(self):
        self.sid = None; self.n = 0
        r = self.rpc("initialize", {"protocolVersion": "2025-03-26", "capabilities": {},
                                    "clientInfo": {"name": "video-uploader", "version": "1.0"}})
        self.notify("notifications/initialized")
        self.info = r

    def _post(self, payload):
        h = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream",
             "x-consumer-api-key": "proxy-injected"}
        if self.sid: h["Mcp-Session-Id"] = self.sid
        req = urllib.request.Request(URL, data=json.dumps(payload).encode(), headers=h, method="POST")
        with urllib.request.urlopen(req, timeout=300) as resp:
            self.sid = resp.headers.get("Mcp-Session-Id") or self.sid
            body = resp.read().decode()
            ctype = resp.headers.get("Content-Type", "")
        if not body.strip(): return None
        if "event-stream" in ctype:
            msgs = [json.loads(l[5:]) for l in body.splitlines() if l.startswith("data:") and l[5:].strip()]
            for m in msgs:
                if "id" in m: return m
            return msgs[-1] if msgs else None
        return json.loads(body)

    def notify(self, method, params=None):
        self._post({"jsonrpc": "2.0", "method": method, **({"params": params} if params else {})})

    def rpc(self, method, params=None):
        self.n += 1
        m = self._post({"jsonrpc": "2.0", "id": self.n, "method": method, "params": params or {}})
        if m and "error" in m: raise RuntimeError(m["error"])
        return m["result"] if m else None

    def call(self, name, args):
        return self.rpc("tools/call", {"name": name, "arguments": args})

if __name__ == "__main__":
    c = MCP()
    tools = c.rpc("tools/list")["tools"]
    for t in tools:
        print("-", t["name"], ":", (t.get("description") or "")[:150].replace("\n", " "))
