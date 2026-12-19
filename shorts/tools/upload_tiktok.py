"""Publish a rendered Short publicly on the connected TikTok account via Composio Connect.

python3 tools/upload_tiktok.py video.mp4 meta.json
Uses meta.json's "tiktok_caption" if present, else title + description hashtags.
Labels the post as AI-generated (is_aigc). Never re-run for a video already logged as posted.
While Composio's TikTok app is unaudited, TikTok refuses direct public posts; the script then sends the
video to the TikTok inbox as a draft and prints the caption, which the user pastes when tapping Post.
"""
import base64, hashlib, json, os, re, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from composio_mcp import MCP
from upload_youtube import wb, CHUNK

def caption_for(meta):
    if meta.get("tiktok_caption"): return meta["tiktok_caption"][:2200]
    title = re.sub(r"\s*#shorts\b", "", meta["title"], flags=re.I).strip()
    tags = " ".join(sorted(set(re.findall(r"#\w+", meta.get("description", ""))) - {"#shorts"}))
    first = meta.get("description", "").split("\n\n")[0]
    return f"{title}\n\n{first}\n\n{tags} #fyp"[:2200]

def main(video, meta_path):
    meta = json.load(open(meta_path))
    data = open(video, "rb").read(); md5 = hashlib.md5(data).hexdigest()
    log = os.path.join(os.path.dirname(os.path.abspath(video)), "tiktok_log.jsonl")
    if os.path.exists(log):
        for line in open(log):
            e = json.loads(line)
            if e.get("md5") == md5 and e.get("status") in ("posted", "inbox"):
                print("already posted:", e.get("publish_id")); return
    c = MCP(); name = os.path.basename(video); remote = f"/home/user/tt_{md5}.mp4"
    wb(c, f"open('{remote}','wb').close(); print('ok')", "STAGING_START")
    for i in range(0, len(data), CHUNK):
        b64 = base64.b64encode(data[i:i + CHUNK]).decode()
        wb(c, f"import base64\nwith open('{remote}','ab') as f: f.write(base64.b64decode('{b64}'))", "STAGING_CHUNKS")
    args = {"caption": caption_for(meta), "privacy_level": "PUBLIC_TO_EVERYONE", "publish": True, "is_aigc": True}
    code = f"""
import hashlib, json, os, time
assert hashlib.md5(open('{remote}','rb').read()).hexdigest() == '{md5}', 'checksum mismatch'
os.makedirs('/home/user/tt', exist_ok=True); dst = '/home/user/tt/{name}'; os.replace('{remote}', dst)
res, err = upload_local_file(dst)
d = res.get('data', res) if not err else {{}}
s3key = d.get('s3key') or (d.get('uploaded_file') or {{}}).get('s3key')
args = json.loads({json.dumps(json.dumps(args))})
args['file_to_upload'] = {{'name': '{name}', 'mimetype': 'video/mp4', 's3key': s3key}}
r, e = run_composio_tool('TIKTOK_UPLOAD_VIDEO', args)
print('UPLOAD', json.dumps({{'error': e, 'result': r}})[:1500])
if e and 'unaudited_client' in str(e):
    # Composio's TikTok app is not audited: direct public posting is refused, so send it to the
    # creator's TikTok inbox as a draft instead (the user taps Post in the app)
    args2 = {{'file_to_upload': args['file_to_upload'], 'publish': False}}
    r, e = run_composio_tool('TIKTOK_UPLOAD_VIDEO', args2)
    print('INBOX_UPLOAD', json.dumps({{'error': e, 'result': r}})[:800])
pid = None
def find(o):
    global pid
    if isinstance(o, dict):
        if o.get('publish_id'): pid = o['publish_id']
        for v in o.values(): find(v)
    elif isinstance(o, list):
        for v in o: find(v)
find(r)
print('PUBLISH_ID', pid)
st = None
for wait in (5, 10, 20, 30, 40):
    if not pid: break
    time.sleep(wait)
    s, e2 = run_composio_tool('TIKTOK_FETCH_PUBLISH_STATUS', {{'publish_id': pid}})
    st = json.dumps(s)
    if any(k in st for k in ('PUBLISH_COMPLETE', 'FAILED', 'SEND_TO_USER_INBOX')): break
print('STATUS', (st or '')[:800])
"""
    out = wb(c, code, "TIKTOK_PUBLISH")
    stdout = json.loads(out)["data"]["stdout"] if out.strip().startswith("{") else out
    print(stdout[-2500:])
    pid = re.search(r"PUBLISH_ID (\S+)", stdout); pid = pid.group(1) if pid else None
    status = ("posted" if "PUBLISH_COMPLETE" in stdout else "inbox" if "SEND_TO_USER_INBOX" in stdout
              else "pending" if pid and pid != "None" else "failed")
    with open(log, "a") as f:
        f.write(json.dumps({"time": time.strftime("%Y-%m-%d %H:%M:%S"), "file": name, "md5": md5,
                            "status": status, "publish_id": pid}) + "\n")
    print("TIKTOK", status, pid)
    if status == "inbox":
        print("TIKTOK_CAPTION_FOR_USER:\n" + caption_for(meta))

if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
