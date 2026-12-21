"""Performance report for the channel's videos, joined with each video's STYLE tags.

python3 tools/stats.py   -> prints a markdown table (best first) and writes out/stats.json
Metrics (YouTube Analytics lags ~2 days, so watched % is blank for new videos): views, views per hour since publish (first 48h matter most for Shorts), like rate, comment rate.
"""
import datetime as dt, glob, importlib.util, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from composio_mcp import MCP

def _unused_run(c, slug, args):
    r = c.call("COMPOSIO_MULTI_EXECUTE_TOOL", {"tools": [{"tool_slug": slug, "arguments": args}], "thought": slug})
    j = json.loads("\n".join(x.get("text", "") for x in r["content"]))
    res = j["data"]["results"][0]["response"]
    if not res.get("successful", True): raise RuntimeError(res)
    return res["data"]

def styles():
    out = {}
    for p in glob.glob(os.path.join(HERE, "..", "videos", "*.py")):
        try:
            src = open(p).read()
            spec = importlib.util.spec_from_file_location("m", p)
            # read META/STYLE without importing the engine: exec only the dict literals
            ns = {}
            for name in ("META", "STYLE"):
                i = src.find(f"\n{name} = {{")
                if i < 0: continue
                depth, j = 0, src.index("{", i)
                for k in range(j, len(src)):
                    depth += src[k] == "{"; depth -= src[k] == "}"
                    if depth == 0: break
                exec(f"{name} = " + src[j:k + 1], {}, ns)
            if "META" in ns:
                out[ns["META"]["title"].strip()] = dict(ns.get("STYLE", {}), slug=os.path.basename(p)[:-3])
        except Exception as e:
            print("skip", p, e, file=sys.stderr)
    return out

REMOTE = r"""
import json
ids, token = [], None
for _ in range(10):
    a = {"mine": True, "maxResults": 50, "part": "snippet"}
    if token: a["pageToken"] = token
    r, e = run_composio_tool("YOUTUBE_LIST_CHANNEL_VIDEOS", a, account="youtube_peaked-papist")
    if e: raise RuntimeError(e)
    d = r.get("data", r)
    for it in d.get("items", []):
        v = (it.get("snippet", {}).get("resourceId") or {}).get("videoId") or (it.get("contentDetails") or {}).get("videoId")
        if v: ids.append(v)
    token = d.get("nextPageToken")
    if not token: break
ids = list(dict.fromkeys(ids)); rows = []
for i in range(0, len(ids), 50):
    r, e = run_composio_tool("YOUTUBE_GET_VIDEO_DETAILS_BATCH", {"id": ids[i:i+50], "parts": ["snippet", "statistics"]}, account="youtube_peaked-papist")
    if e: raise RuntimeError(e)
    for it in r.get("data", r).get("items", []):
        s = it.get("statistics", {})
        rows.append([it["id"], it["snippet"]["title"], it["snippet"]["publishedAt"], int(s.get("viewCount", 0)),
                     int(s.get("likeCount", 0)), int(s.get("commentCount", 0))])
import datetime as _dt
ret = {}
r, e = run_composio_tool("YOUTUBE_QUERY_ANALYTICS", {"ids": "channel==MINE", "startDate": "2026-12-01",
    "endDate": _dt.date.today().isoformat(), "metrics": "views,averageViewDuration,averageViewPercentage",
    "dimensions": "video", "sort": "-views", "maxResults": 200}, account="youtube_peaked-papist")
if not e:
    for row in (r.get("data", r).get("rows") or []): ret[row[0]] = [row[2], row[3]]
print("RET" + json.dumps(ret))
print("ROWS" + json.dumps(rows, ensure_ascii=False))
"""

def main():
    c = MCP()
    r = c.call("COMPOSIO_REMOTE_WORKBENCH", {"code_to_execute": REMOTE, "thought": "channel stats",
                                             "current_step": "FETCHING_STATS"})
    txt = "\n".join(x.get("text", "") for x in r["content"])
    stdout = json.loads(txt)["data"]["stdout"]
    raw = json.loads(stdout.split("ROWS", 1)[1].strip())
    ret = json.loads(stdout.split("RET", 1)[1].split("\n", 1)[0]) if "RET" in stdout else {}
    now = dt.datetime.now(dt.timezone.utc)
    st = styles(); rows = []
    for vid, title, published, v, l, cm in raw:
        pub = dt.datetime.fromisoformat(published.replace("Z", "+00:00"))
        age = max(1.0, (now - pub).total_seconds() / 3600)
        rows.append({"id": vid, "title": title, "published": published[:16], "age_h": round(age, 1),
                     "views": v, "views_per_h": round(v / age, 2), "like_rate": round(l / v, 4) if v else 0,
                     "comment_rate": round(cm / v, 4) if v else 0, "likes": l, "comments": cm,
                     "avg_view_s": (ret.get(vid) or [None, None])[0], "avg_view_pct": (ret.get(vid) or [None, None])[1],
                     "style": st.get(title.strip(), {"slug": "(not made by the engine)"})})
    rows.sort(key=lambda r: r["views_per_h"], reverse=True)
    os.makedirs(os.path.join(HERE, "..", "out"), exist_ok=True)
    json.dump(rows, open(os.path.join(HERE, "..", "out", "stats.json"), "w"), indent=1, ensure_ascii=False)
    print("| title | age h | views | views/h | watched % (avg s) | like % | comment % | style |\n|---|---|---|---|---|---|---|---|")
    for r in rows:
        sty = ", ".join(f"{k}={v}" for k, v in r["style"].items())
        print(f"| {r['title'][:60]} | {r['age_h']} | {r['views']} | {r['views_per_h']} | {r['avg_view_pct'] if r['avg_view_pct'] is not None else '-'} ({r['avg_view_s'] if r['avg_view_s'] is not None else '-'}s) | {r['like_rate']*100:.1f} | "
              f"{r['comment_rate']*100:.2f} | {sty} |")

if __name__ == "__main__":
    main()
