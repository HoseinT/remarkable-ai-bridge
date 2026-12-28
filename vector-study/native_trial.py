"""Native notebook export, verification and staging utilities."""
import argparse
from contextlib import contextmanager
import hashlib
import http.client
import io
import json
import re
from pathlib import Path
import shlex
import socket
import subprocess
import sys
import time
from uuid import UUID, uuid4
from zipfile import ZipFile

from native_sample import build
from tablet import SSH
sys.path.append(str(Path(__file__).resolve().parents[1]))
import inkbridge_publish as publisher

ROOT = Path.home() / "remarkable-captures"
TARGET = "IB Copy 7429"
HOST = "10.11.99.1"


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


@contextmanager
def bridge():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    proc = subprocess.Popen(SSH[:-2] + ["-o", "ExitOnForwardFailure=yes", "-N",
        "-L", f"127.0.0.1:{port}:{HOST}:80", SSH[-2]], stdin=subprocess.DEVNULL)
    try:
        time.sleep(1.5)
        def request(path, payload=None):
            require(proc.poll() is None, "tunnel closed")
            headers = {"Host": HOST}
            body = None
            if payload is not None:
                title, data = payload
                boundary = uuid4().hex
                body = (f'--{boundary}\r\nContent-Disposition: form-data; name="file"; '
                        f'filename="{title}.rmdoc"\r\nContent-Type: application/octet-stream\r\n\r\n').encode()
                body += data + f"\r\n--{boundary}--\r\n".encode()
                headers.update({"Origin": "http://"+HOST, "Referer": "http://"+HOST+"/",
                                "Content-Type": "multipart/form-data; boundary="+boundary})
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=20)
            try:
                conn.request("POST" if body else "GET", path, body, headers)
                res = conn.getresponse()
                require(res.status == (201 if body else 200), f"HTTP {res.status}")
                result = res.read(16000001)
                require(len(result)<=16000000, "response too large")
                return result
            finally:
                conn.close()
        yield request
    finally:
        proc.terminate()
        proc.wait(timeout=5)


def lookup(request, title):
    rows = json.loads(request("/documents/"))
    hits = [x for x in rows if x.get("VisibleName")==title]
    require(len(hits)==1 and hits[0]["fileType"]=="notebook", "missing or ambiguous notebook")
    uid = UUID(hits[0]["ID"])
    require(uid.int, "invalid notebook ID")
    return str(uid)


def pages(data):
    with ZipFile(io.BytesIO(data)) as z:
        require(sum(i.file_size for i in z.infolist())<32000000, "archive too large")
        [file] = [n for n in z.namelist() if n.endswith(".content")]
        c = json.loads(z.read(file))
        require(c["fileType"]=="notebook", "wrong type")
        rows = c["cPages"]["pages"]
        # A synchronized deletion retains its page ID and old sort position.
        all_ids = [UUID(p["id"]) for p in rows]
        require(len(set(all_ids))==len(rows) and all(u.int for u in all_ids), "ambiguous page IDs")
        live = []
        for p in rows:
            deleted = p["deleted"]["value"] if "deleted" in p else 0
            require(type(deleted) in (bool,int) and deleted in (0,1), "unknown deletion state")
            if not deleted:
                live.append(p)
        if len(live)!=len(rows):
            require(c.get("pageCount")==len(live), "inconsistent live page count")
        rows = live
        keys = [p["idx"]["value"] for p in rows]
        require(len(set(keys))==len(rows), "ambiguous page order")
        ids = []
        for p in sorted(rows,key=lambda x:x["idx"]["value"]):
            uid = str(UUID(p["id"]))
            require(uid not in ids, "duplicate page")
            ids.append(uid)
        return ids


def target(request):
    doc = lookup(request,TARGET)
    ids = pages(request("/download/"+doc+"/rmdoc"))
    require(len(ids)==3, "expected exactly three test pages")
    return doc, ids


def single_page(data):
    with ZipFile(io.BytesIO(data)) as z:
        [file] = [n for n in z.namelist() if n.endswith(".rm")]
        require(z.getinfo(file).file_size<4000000, "oversized scene")
        return z.read(file)


def prepare(key, text, dest, *, any_page=False):
    doc, ids = dest
    m = publisher.KEY.fullmatch(key)
    require(m and m["doc"]==doc and m["page"] in (ids if any_page else ids[-1:]), "capture mismatch")
    require(0<len(text)<=12000, "answer length")
    token = hashlib.sha256(key.encode()+b"\x00"+text).hexdigest()[:24]
    title = "IB Reply "+token[:12]
    packet = dict(token=token, request=m["request"], doc=doc, page=m["page"], original=ids)
    # Keep the original Markdown bytes for the preview token. Only simplify
    # paired emphasis in prose, leaving multiplication inside math intact.
    parts = re.split(r'(\$\$.*?\$\$|\$[^$\n]+\$|\\\(.*?\\\)|\\\[.*?\\\])',
                     text.decode("utf-8"), flags=re.S)
    for i in range(0,len(parts),2):
        parts[i] = re.sub(r'(?<!\w)\*\*(?!\s)([^*\n]+?)(?<!\s)\*\*(?!\w)',r'\1',parts[i])
    width = min(1180, min(int(m["r"]),1382)-int(m["x"])) if any_page else None
    return title, build("".join(parts),title,width=width), packet


def stage(request, dest, prepared, claim):
    title, data, packet = prepared
    require(target(request)==dest, "destination changed")
    require(not any(x.get("VisibleName")==title for x in json.loads(request("/documents/"))),
            "stage already exists")
    claim.mkdir()
    request("/upload",(title,data))
    time.sleep(2)
    source = lookup(request,title)
    require(source!=dest[0], "source equals target")
    returned = request("/download/"+source+"/rmdoc")
    require(len(pages(returned))==1 and single_page(returned)==single_page(data),
            "import verification failed")
    require(target(request)==dest, "destination changed after import")
    return dict(packet,source=source)


def notify(packet):
    msg = "uinkbridgeNative:"+json.dumps(packet,separators=(",",":"))
    cmd = "test -p /run/xovi-mb && timeout 8 sh -c "+shlex.quote(
        'printf "%s\\n" "$1" > /run/xovi-mb')+" sh "+shlex.quote(msg)
    subprocess.run(SSH[:-1]+[cmd],check=True,timeout=15)
