"""Manual Windows session for automatic, new-capture-only InkBridge previews."""
import argparse
import contextlib
import msvcrt
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

import inkbridge_agent as agent
import inkbridge_receive_context as receiver

ROOT = Path.home() / "remarkable-captures"
STOP = ROOT / "auto.stop"


def report(message):
    line = time.strftime("%Y-%m-%d %H:%M:%S ") + message
    print(line, flush=True)
    with (ROOT / "auto.log").open("a", encoding="utf-8") as log:
        log.write(line + "\n")


def watch(host, publisher, exe):
    baseline = receiver.outbox_names(host)
    seen = set(agent.captures(ROOT))
    db = agent.open_registry(ROOT)
    report(f"Ready. Skipping {len(baseline)} existing tablet files.")
    offline = False
    try:
        while not STOP.exists():
            received = []
            try:
                receiver.receive(host, ROOT, baseline=baseline, received=received)
                if offline:
                    report("Tablet reconnected")
                offline = False
            except (OSError, subprocess.SubprocessError) as exc:
                if not offline:
                    report(f"Transfer unavailable ({type(exc).__name__}), retrying")
                offline = True
            for meta in received:
                if STOP.exists():
                    break
                if meta in seen:
                    continue
                seen.add(meta)
                name = meta.with_suffix(".png").name
                match = receiver.CONTEXT_NAME.fullmatch(name)
                if not match or name in baseline or "unknown" in (match["doc"], match["page"]):
                    continue
                if db.execute("SELECT 1 FROM requests WHERE capture=?", (meta.stem,)).fetchone():
                    continue
                stage = "Codex"
                try:
                    report("Processing new capture")
                    agent.process(meta, ROOT, db, exe)
                    stage = "Preview"
                    if (meta.stem, match["doc"]) in publisher.ready(ROOT):
                        publisher.publish(host, ROOT, meta.stem, match["doc"])
                        report("Preview sent")
                except Exception as exc:
                    report(f"{stage} failed ({type(exc).__name__}). No automatic replay.")
            time.sleep(2)
    finally:
        db.close()
        report("Stopped")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("host", nargs="?", default="root@192.168.1.118")
    parser.add_argument("--stop", action="store_true")
    args = parser.parse_args()
    ROOT.mkdir(exist_ok=True)
    if args.stop:
        STOP.touch()
        return
    with (ROOT / "auto.lock").open("a+b") as lock:
        lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            sys.exit("InkBridge automatic processing is already running")
        STOP.unlink(missing_ok=True)
        import inkbridge_publish as publisher
        subprocess.run(["node", "-e", "require('katex');require('playwright');import('marked')"],
                       cwd=Path(publisher.__file__).parent, check=True)
        exe = shutil.which("codex.exe") or shutil.which("codex.cmd") or shutil.which("codex")
        if not exe:
            sys.exit("Codex CLI unavailable")
        # Keep document identifiers, thread IDs and raw diagnostics out of logs.
        with open(os.devnull, "w") as sink, contextlib.redirect_stdout(sink):
            watch(args.host, publisher, exe)


if __name__ == "__main__":
    main()
