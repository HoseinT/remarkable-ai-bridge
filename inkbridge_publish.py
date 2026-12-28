#!/usr/bin/env python3
"""Render completed InkBridge answers and send read-only previews to the tablet."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shlex
import sqlite3
import struct
import subprocess
import sys
import time

UUID = r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
KEY = re.compile(rf"ib-(?P<request>[0-9]{{10,16}})-d(?P<doc>{UUID})-p(?P<page>{UUID}|unknown)-P-(?P<x>[0-9]+)_(?P<y>[0-9]+)_(?P<r>[0-9]+)_(?P<b>[0-9]+)\Z")
INBOX = "/home/root/inkbridge-inbox"


def ssh(host, command, payload=None):
    return subprocess.run(
        ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=5",
         "-o", "ServerAliveInterval=5", "-o", "ServerAliveCountMax=2",
         "--", host, command],
        input=payload, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        check=True, timeout=30
    )


def ready(root):
    dbpath = root / "inkbridge_registry.sqlite"
    if not dbpath.is_file():
        return []
    with sqlite3.connect(dbpath.as_uri()+"?mode=ro", uri=True, timeout=10) as db:
        rows = db.execute("SELECT capture,document_id FROM requests WHERE status='done'").fetchall()
    return sorted(((key, doc) for key, doc in rows if (m := KEY.fullmatch(key)) and m["doc"] == doc),
                  key=lambda p: int(KEY.fullmatch(p[0])["request"]))


def prepare(root, key, doc):
    m = KEY.fullmatch(key)
    if not m or m["doc"] != doc:
        raise ValueError("Invalid capture identity")
    x, y, r, b = [int(m[k]) for k in ("x", "y", "r", "b")]
    if not (0 <= x < r <= 1404 and 0 <= y < b <= 1872):
        raise ValueError("Invalid screen box")
    folder = root / "documents" / doc
    md = folder / "responses" / (key+".md")
    if not md.is_file() or md.stat().st_size > 600000:
        raise ValueError("Answer absent or too large")
    token = hashlib.sha256(key.encode()+b"\x00"+md.read_bytes()).hexdigest()[:24]
    output = folder / "previews" / token
    output.mkdir(parents=True, exist_ok=True)
    width = max(500, min(1320, r-x))
    remaining = 1872-b-180
    first = min(1450, remaining) if remaining >= 350 else 1450
    renderer = Path(__file__).with_name("inkbridge_render.cjs")
    print(f"Rendering {key} at {width}px", flush=True)
    subprocess.run(["node", str(renderer), str(md), str(output), str(width), str(first)],
                   check=True, timeout=180)
    pages = json.loads((output/"pages.json").read_text(encoding="utf-8"))
    if not isinstance(pages, list) or not 1 <= len(pages) <= 80:
        raise ValueError("Invalid renderer output")
    validated = []
    for i, p in enumerate(pages, 1):
        name = f"page-{i}.png"
        if p["name"] != name or p["width"] != width or not 1 <= p["height"] <= 1450:
            raise ValueError("Invalid render page metadata")
        data = (output/name).read_bytes()
        if len(data) < 24 or len(data)>20*1024*1024 or data[:8] != b"\x89PNG\r\n\x1a\n" or struct.unpack_from(">II",data,16)!=(p["width"],p["height"]):
            raise ValueError("Invalid rendered PNG")
        validated.append((data,[p["width"],p["height"]]))
    return {"token":token,"request":m["request"],"doc":doc,"page":m["page"],
            "box":[x,y,r-x,b-y],"pages":[s for _,s in validated]}, validated


def publish(host, root, key, doc):
    packet, pages = prepare(root,key,doc)
    ssh(host, f"umask 077; mkdir -p {INBOX} && chmod 700 {INBOX}")
    token = packet["token"]
    for i,(data,_) in enumerate(pages,1):
        path = f"{INBOX}/{token}-{i}.png"
        ssh(host, f"umask 077; cat > {path}.part && mv {path}.part {path}", data)
    message = "uinkbridgeAnswer:"+json.dumps(packet,separators=(",",":"))
    # Request no FIFO reply. A missing/stopped listener must not block indefinitely.
    command = ("test -p /run/xovi-mb && timeout 8 sh -c "
               + shlex.quote('printf "%s\\n" "$1" > /run/xovi-mb')
               + " sh " + shlex.quote(message))
    ssh(host, command)
    print(f"Sent {len(pages)} preview page(s), request {packet['request']}. "
          "The tablet UI must acknowledge visually.", flush=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("host")
    parser.add_argument("--root",type=Path,default=Path.home()/"remarkable-captures")
    mode=parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--latest",action="store_true",help="Render and send newest completed answer")
    mode.add_argument("--watch",action="store_true",help="Send only newly completed answers")
    a=parser.parse_args()
    root=a.root.resolve()
    try:
        initial=ready(root)
        if a.latest:
            if not initial:
                parser.error("No completed Codex answers yet")
            publish(a.host,root,*initial[-1])
        else:
            seen=set(initial)
            print("Ready for newly completed answers. Existing answers are not replayed.",flush=True)
            while True:
                for key,doc in ready(root):
                    item=(key,doc)
                    if item in seen:continue
                    seen.add(item)
                    try:publish(a.host,root,*item)
                    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError) as e:
                        print(f"Preview failed: {e}. Original Markdown retained; use --latest to retry.",file=sys.stderr,flush=True)
                time.sleep(2)
    except KeyboardInterrupt:return 0
    except (OSError,ValueError,RuntimeError,sqlite3.Error,subprocess.SubprocessError) as e:
        print(f"Failed: {e}",file=sys.stderr)
        if isinstance(e,subprocess.CalledProcessError) and e.stderr:print(e.stderr.decode(errors="replace"),file=sys.stderr)
        return 1
    return 0

if __name__=="__main__":
    raise SystemExit(main())
