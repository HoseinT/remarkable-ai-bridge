#!/usr/bin/env python3
"""Receive PNG snippets from a reMarkable over SSH. Python 3.9+, OpenSSH.
Document-aware capture receiver for InkBridge 0.4. The producer saves PNGs here:
    /home/root/inkbridge-outbox
The receiver never deletes tablet files.
"""
import argparse
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
import time
import zlib

OUTBOX = "/home/root/inkbridge-outbox"
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,180}\.png\Z")
MAX_BYTES = 32 * 1024 * 1024
MAX_PDF_BYTES = 100 * 1024 * 1024
UUID = r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
CONTEXT_NAME = re.compile(
    rf"ib-(?P<request>[0-9]{{10,16}})-d(?P<doc>{UUID}|unknown)"
    rf"-p(?P<page>{UUID}|unknown)-P-(?P<l>[0-9]+)_(?P<t>[0-9]+)"
    r"_(?P<r>[0-9]+)_(?P<b>[0-9]+)\.png\Z"
)
DOCSTORE = "/home/root/.local/share/remarkable/xochitl"


def capture_metadata(name, png):
    match = CONTEXT_NAME.fullmatch(name)
    if not match:
        return None
    d = match.groupdict()
    l, t, r, b = [int(d[k]) for k in ("l", "t", "r", "b")]
    if not (0 <= l < r <= 1404 and 0 <= t < b <= 1872):
        raise ValueError("invalid portrait crop coordinates")
    w, h = struct.unpack_from(">II", png, 16)
    return {
        "request_id": d["request"],
        "document_id": None if d["doc"] == "unknown" else d["doc"],
        "page_id": None if d["page"] == "unknown" else d["page"],
        "identity_status": "provisional; verify against tablet",
        "orientation": "portrait",
        "coordinate_space": "native screen pixels, not document coordinates",
        "screen_size": [1404, 1872],
        "selection": {"x": l, "y": t, "width": r-l, "height": b-t},
        "image_size": [w, h],
        "crop_size_matches_image": (w, h) == (r-l, b-t),
    }


def atomic_write(path, data):
    tmp = path.with_name(path.name + ".part")
    try:
        with tmp.open("wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def cache_pdf(host, document_id, destination):
    if not re.fullmatch(UUID, document_id):
        raise ValueError("invalid document UUID")
    folder = destination / "documents" / document_id
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / "original.pdf"
    if target.exists():
        return target
    source = f"{DOCSTORE}/{document_id}.pdf"
    try:
        data = ssh(host, f"if [ ! -f {source} ] || [ -L {source} ]; then exit 3; fi; "
                   f"[ $(wc -c < {source}) -le {MAX_PDF_BYTES} ] || exit 4; cat {source}",
                   timeout=120)
    except subprocess.CalledProcessError as e:
        if e.returncode == 3:
            print("No original PDF found for this document (possibly a notebook).", flush=True)
            return None
        raise
    if not data.startswith(b"%PDF-") or len(data) > MAX_PDF_BYTES or b"%%EOF" not in data[-2048:]:
        raise ValueError("download did not look like a complete PDF")
    atomic_write(target, data)
    print(f"Cached original PDF: {target}", flush=True)
    return target


def ssh(host, command, timeout=30):
    return subprocess.run(
        ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=5",
         "-o", "ServerAliveInterval=5", "-o", "ServerAliveCountMax=2",
         "--", host, command],
        check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout
    ).stdout


def complete_png(data):
    """Check signature, chunk boundaries/CRCs, header and final IEND.
    This checks transfer integrity, not full image decodability.
    """
    if not data.startswith(b"\x89PNG\r\n\x1a\n") or len(data) > MAX_BYTES:
        return False
    pos = 8
    first = True
    seen_idat = False
    while pos + 12 <= len(data):
        size = struct.unpack_from(">I", data, pos)[0]
        end = pos + 12 + size
        if end > len(data):
            return False
        kind = data[pos+4:pos+8]
        payload = data[pos+8:pos+8+size]
        crc = struct.unpack_from(">I", data, pos+8+size)[0]
        if zlib.crc32(kind + payload) != crc:
            return False
        if first:
            if kind != b"IHDR" or size != 13:
                return False
            w, h = struct.unpack_from(">II", payload)
            if not (0 < w <= 10000 and 0 < h <= 10000):
                return False
            first = False
        if kind == b"IDAT":
            seen_idat = True
        if kind == b"IEND":
            return seen_idat and size == 0 and end == len(data)
        pos = end
    return False


def outbox_names(host):
    command = (
        f"cd {OUTBOX} || exit 1; "
        'for f in *.png; do [ -f "$f" ] && [ ! -L "$f" ] && printf "%s\\n" "$f"; done; exit 0'
    )
    names = ssh(host, command).decode("utf-8", errors="replace").splitlines()
    return set(names)


def receive(host, destination, cache=False, baseline=None, received=None):
    for name in sorted(outbox_names(host)):
        if baseline is not None:
            match = CONTEXT_NAME.fullmatch(name)
            if name in baseline or not match or "unknown" in (match["doc"], match["page"]):
                continue
        if not NAME.fullmatch(name):
            continue
        target = destination / name
        if target.exists():
            continue
        # The validated basename contains no shell metacharacters.
        data = ssh(host, f"cd {OUTBOX} && [ -f {name} ] && [ ! -L {name} ] && [ $(wc -c < {name}) -le {MAX_BYTES} ] && cat {name}")
        if not complete_png(data):
            print(f"Waiting for complete PNG: {name}", file=sys.stderr)
            continue
        atomic_write(target, data)
        print(f"Received: {target}", flush=True)
        try:
            info = capture_metadata(name, data)
            if info is None:
                continue  # older capture, no document metadata
            if cache and info["document_id"]:
                try:
                    pdf = cache_pdf(host, info["document_id"], destination)
                    info["cached_pdf"] = str(pdf.resolve()) if pdf else None
                except (OSError, ValueError, subprocess.SubprocessError) as exc:
                    info["cache_error"] = str(exc)
                    print(f"PDF caching failed: {exc}", file=sys.stderr)
            atomic_write(target.with_suffix(".json"),
                         (json.dumps(info, indent=2) + "\n").encode("utf-8"))
            if received is not None:
                received.append(target.with_suffix('.json'))
            print(json.dumps(info, indent=2), flush=True)
        except (ValueError, OSError) as exc:
            print(f"Metadata error (PNG retained): {exc}", file=sys.stderr)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("host", help="SSH host or alias, e.g. root@192.168.1.118")
    parser.add_argument("--output", type=Path, default=Path.home() / "remarkable-captures")
    parser.add_argument("--interval", type=float, default=2.0)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--probe", action="store_true", help="Read-only firmware and XOVI checks")
    mode.add_argument("--init", action="store_true", help="Create private tablet export directory")
    mode.add_argument("--once", action="store_true", help="Download available images once")
    mode.add_argument("--new-only", action="store_true", help="Watch only new captures with known document and page")
    parser.add_argument("--cache-pdf", action="store_true", help="Download and retain the original PDF once per resolved document UUID")
    args = parser.parse_args()
    if args.interval <= 0:
        parser.error("--interval must be positive")
    try:
        if args.probe:
            print(ssh(args.host, "uname -m; cat /etc/os-release; cat /etc/version 2>/dev/null; ls -l /run/xovi-mb /run/xovi-mb-out /home/root/xovi/extensions.d 2>/dev/null; exit 0").decode(errors="replace"))
            return 0
        if args.init:
            ssh(args.host, f"umask 077; mkdir -p {OUTBOX} && chmod 700 {OUTBOX}")
            print(f"Ready: {OUTBOX}")
            return 0
        args.output.mkdir(parents=True, exist_ok=True)
        if args.once:
            receive(args.host, args.output, args.cache_pdf)
            return 0
        baseline = outbox_names(args.host) if args.new_only else None
        print(f"Watching {args.host}:{OUTBOX} -> {args.output}", flush=True)
        while True:
            try:
                receive(args.host, args.output, args.cache_pdf, baseline)
            except (subprocess.SubprocessError, OSError) as exc:
                print(f"Transfer unavailable, will retry: {exc}", file=sys.stderr)
            time.sleep(args.interval)
    except KeyboardInterrupt:
        return 0
    except (subprocess.SubprocessError, OSError) as exc:
        print(f"Failed: {exc}", file=sys.stderr)
        if isinstance(exc, subprocess.CalledProcessError) and exc.stderr:
            print(exc.stderr.decode(errors="replace"), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
