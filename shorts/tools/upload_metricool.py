"""Publish a rendered Short publicly on TikTok through Metricool (an audited TikTok partner) via Composio.

python3 tools/upload_metricool.py video.mp4 meta.json [--draft]
Stages the video into the Composio workbench, gets a public download URL, and schedules a Metricool
post (autoPublish) a few minutes ahead, labelled AI-generated. Logs to out/tiktok_log.jsonl and never
posts the same file twice. --draft creates a Metricool draft only (for testing).
"""
import base64, datetime, hashlib, json, os, re, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from composio_mcp import MCP
from upload_youtube import wb, CHUNK
from upload_tiktok import caption_for

ACCOUNT = os.environ.get("METRICOOL_ACCOUNT", "metricool_mcp_torque-spad")
TZ = "Europe/Brussels"

def execute(c, slug, args):
    r = c.call("COMPOSIO_MULTI_EXECUTE_TOOL", {"tools": [{"tool_slug": slug, "arguments": args, "account": ACCOUNT}],
                                               "sync_response_to_workbench": False})
    return json.loads(r["content"][0]["text"])

def main(video, meta_path, draft=False):
    meta = json.load(open(meta_path))
    data = open(video, "rb").read(); md5 = hashlib.md5(data).hexdigest()
    log = os.path.join(os.path.dirname(os.path.abspath(video)), "tiktok_log.jsonl")
    if os.path.exists(log) and not draft:
        for line in open(log):
            e = json.loads(line)
            if e.get("md5") == md5 and e.get("status") in ("posted", "scheduled"):
                print("already posted:", e); return
    c = MCP(); name = os.path.basename(video); remote = f"/home/user/mc_{md5}.mp4"
    wb(c, f"open('{remote}','wb').close(); print('ok')", "STAGING_START")
    for i in range(0, len(data), CHUNK):
        b64 = base64.b64encode(data[i:i + CHUNK]).decode()
        wb(c, f"import base64\nwith open('{remote}','ab') as f: f.write(base64.b64decode('{b64}'))", "STAGING_CHUNKS")
    out = wb(c, f"""
import hashlib, json, os
assert hashlib.md5(open('{remote}','rb').read()).hexdigest() == '{md5}', 'checksum mismatch'
os.makedirs('/home/user/mc', exist_ok=True); dst = '/home/user/mc/{name}'; os.replace('{remote}', dst)
res, err = upload_local_file(dst)
print('S3URL', (res or {{}}).get('s3_url'), err)
""", "STAGE_URL")
    url = re.search(r"S3URL (https://\S+)", out)
    if not url: print(out[-1500:]); sys.exit("no public URL")
    url = url.group(1)
    brands = execute(c, "METRICOOL_MCP_GET_BRAND_SETTINGS", {})
    brand = brands["data"]["results"][0]["response"]["data"]["data"][0]
    from zoneinfo import ZoneInfo
    when = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(minutes=6)).astimezone(
        ZoneInfo(brand.get("timezone", TZ)))
    info = {"autoPublish": True, "draft": draft, "descendants": [], "firstCommentText": "", "hasNotReadNotes": False,
            "media": [url], "mediaAltText": [], "providers": [{"network": "tiktok"}],
            "publicationDate": {"dateTime": when.strftime("%Y-%m-%dT%H:%M:%S"), "timezone": brand.get("timezone", TZ)},
            "shortener": False, "smartLinkData": {"ids": []}, "text": caption_for(meta),
            "tiktokData": {"disableComment": False, "disableDuet": False, "disableStitch": False,
                           "privacyOption": "PUBLIC_TO_EVERYONE", "commercialContentThirdParty": False,
                           "commercialContentOwnBrand": False, "autoAddMusic": False, "isAigc": True,
                           "title": re.sub(r"\s*#shorts\b", "", meta["title"], flags=re.I).strip()[:90]}}
    r = execute(c, "METRICOOL_MCP_CREATE_SCHEDULED_POST",
                {"date": when.isoformat(timespec="seconds"), "blogId": str(brand["id"]), "info": json.dumps(info)})
    txt = json.dumps(r); print(txt[:2000])
    ok = r["data"].get("success_count") == 1 and bool(r["data"]["results"][0]["response"].get("successful"))
    status = ("draft" if draft else "scheduled") if ok else "failed"
    with open(log, "a") as f:
        f.write(json.dumps({"time": time.strftime("%Y-%m-%d %H:%M:%S"), "file": name, "md5": md5, "via": "metricool",
                            "status": status, "publish_at": when.isoformat()}) + "\n")
    print("METRICOOL_STATUS", status)

if __name__ == "__main__":
    a = [x for x in sys.argv[1:] if not x.startswith("--")]
    main(a[0], a[1], draft="--draft" in sys.argv)
