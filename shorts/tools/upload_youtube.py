"""Upload a rendered Short to the connected YouTube channel via Composio Connect.

python3 tools/upload_youtube.py video.mp4 meta.json
meta.json: {"title": ..., "description": ..., "tags": [...], "categoryId": "27", "privacyStatus": "public"}

Steps: stream the file in base64 chunks into Composio's remote workbench, stage it with
upload_local_file (-> s3key), then call YOUTUBE_MULTIPART_UPLOAD_VIDEO once.
Appends the outcome to uploads_log.jsonl next to the video. Never re-run for a video that
already has a logged upload: a second run posts a duplicate.
"""
import base64, hashlib, json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from composio_mcp import MCP

CHUNK = 1_500_000

def text_of(r):
    return "\n".join(x.get("text", "") for x in (r or {}).get("content", []))

def wb(c, code, step):
    for attempt in range(3):
        try:
            return text_of(c.call("COMPOSIO_REMOTE_WORKBENCH", {"code_to_execute": code, "thought": step,
                                                                "current_step": step}))
        except Exception as e:
            if attempt == 2: raise
            print("retry", step, e); time.sleep(5)

def main(video, meta_path):
    meta = json.load(open(meta_path))
    data = open(video, "rb").read()
    md5 = hashlib.md5(data).hexdigest()
    log = os.path.join(os.path.dirname(os.path.abspath(video)), "uploads_log.jsonl")  # lives in out/
    if os.path.exists(log):
        for line in open(log):
            e = json.loads(line)
            if e.get("md5") == md5 and e.get("status") == "uploaded":
                print("already uploaded:", e.get("video_id")); return
    c = MCP()
    name = os.path.basename(video)
    remote = f"/home/user/{md5}.mp4"
    print(wb(c, f"open('{remote}','wb').close(); print('ok')", "STAGING_START")[:200])
    for i in range(0, len(data), CHUNK):
        b64 = base64.b64encode(data[i:i + CHUNK]).decode()
        out = wb(c, f"import base64\nwith open('{remote}','ab') as f: f.write(base64.b64decode('{b64}'))\n"
                    f"import os; print(os.path.getsize('{remote}'))", "STAGING_CHUNKS")
        print(f"chunk {i // CHUNK + 1}/{(len(data) + CHUNK - 1) // CHUNK}", out[-200:].replace("\n", " "))
    args = {"title": meta["title"][:100], "description": meta["description"], "tags": meta.get("tags", []),
            "categoryId": str(meta.get("categoryId", "27")), "privacyStatus": meta.get("privacyStatus", "public")}
    code = f"""
import hashlib, json, os
assert hashlib.md5(open('{remote}','rb').read()).hexdigest() == '{md5}', 'checksum mismatch'
os.makedirs('/home/user/up', exist_ok=True)
dst = '/home/user/up/{name}'
os.replace('{remote}', dst)
res, err = upload_local_file(dst)
if err: print('STAGE_ERROR', err)
else:
    d = res.get('data', res)
    s3key = d.get('s3key') or (d.get('uploaded_file') or {{}}).get('s3key')
    args = json.loads({json.dumps(json.dumps(args))})
    args['videoFile'] = {{'name': '{name}', 'mimetype': 'video/mp4', 's3key': s3key}}
    r, e = run_composio_tool('YOUTUBE_MULTIPART_UPLOAD_VIDEO', args, account='youtube_peaked-papist')
    print('UPLOAD_RESULT', json.dumps({{'error': e, 'result': r}})[:3000])
"""
    out = wb(c, code, "UPLOADING_VIDEO")
    print(out[:3000])
    vid = None
    try:
        j = json.loads(out.split("UPLOAD_RESULT", 1)[1].strip().split("\n")[0].rstrip('",}\\'))
    except Exception:
        j = None
    import re
    m = re.search(r'\\?"id\\?":\s*\\?"([A-Za-z0-9_-]{11})\\?"', out)
    if m: vid = m.group(1)
    status = "uploaded" if vid else "unknown"
    with open(log, "a") as f:
        f.write(json.dumps({"time": time.strftime("%Y-%m-%d %H:%M:%S"), "file": name, "md5": md5,
                            "title": args["title"], "status": status, "video_id": vid}) + "\n")
    print("STATUS", status, vid and f"https://youtube.com/shorts/{vid}")

if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
