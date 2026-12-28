# Windows setup and recovery

Use native Windows PowerShell, Python 3.12, Node.js 22.12 or newer, npm, OpenSSH and an authenticated Codex CLI. Start in the repository root. The following commands use an isolated Python environment.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
npm ci
npx playwright install chromium
```

## Build and test offline

```powershell
.\.venv\Scripts\python.exe -B vector-study/build_choices.py
.\.venv\Scripts\python.exe -B -m unittest discover
.\.venv\Scripts\python.exe -B -m unittest discover -s vector-study
node auto-layers.test.cjs
node vector-study/direct.test.cjs
Get-FileHash vector-study/inkbridge-direct.qmd
```

The generator checks the original bytes of the base patch. Preserve its line endings. Only the generated `vector-study/inkbridge-direct.qmd` is intended for deployment. These tests use synthetic data and mocked controllers. Visible behavior requires tablet testing.

## Tablet prerequisites

The tested combination is reMarkable 2 firmware 3.29.1.0 with XOVI, qt-resource-rebuilder, xovi-message-broker, framebuffer-spy and rm-shot. This repository does not install firmware or XOVI. Use an existing supported installation and verified SSH host key. The default SSH destination is `root@192.168.1.118`. If it changes, update `vector-study/tablet.py` and pass the same host to the automatic watcher. The internal tablet USB web endpoint at 10.11.99.1 is separate.

```powershell
ssh -o BatchMode=yes -o StrictHostKeyChecking=yes root@192.168.1.118 'grep IMG_VERSION /etc/os-release; systemctl is-active xochitl rm-sync; ls -l /run/xovi-mb /home/root/inkbridge-outbox /home/root/inkbridge-inbox; sha256sum /home/root/xovi/exthome/qt-resource-rebuilder/*.qmd'
```

Stop on a firmware mismatch or unexpected loader contents. Verify the inbox, outbox, broker and recovery route before use. Editable replies need the USB web interface accessible through an SSH tunnel. The helper uses a loopback port and the tablet's native export and import service.

## Deployment and rollback

1. Save pending previews. Compare local and installed versions. Get approval for deployment and any Xochitl restart.
2. Back up the active patch in a unique directory under `/home/root/inkbridge-backup/` outside the loader. Verify it byte for byte before replacing anything.
3. Stage the generated file outside the loader and compare its SHA-256 with the build. Replace only `/home/root/xovi/exthome/qt-resource-rebuilder/inkbridge-capture-pen.qmd`. Keep one active InkBridge patch. Duplicate patches can prevent startup.
4. On an already managed XOVI installation, restart Xochitl after approval. Verify XOVI is loaded, Xochitl and rm-sync are active, and the patch loaded without errors. Keep startup manual.
5. To roll back, preserve the current patch first. Restore the verified backup to the same active filename and verify its hash. Restart with approval and recheck both services. If needed, use the installation's verified stock launch route. Avoid debug launch modes that stop sync.

## Manual session

Use two PowerShell windows at the repository root. Stop any previous watchers before switching installations. The read-only check expects one disposable **IB Copy 7429** notebook with 5–30 pages.

```powershell
.\.venv\Scripts\python.exe -B vector-study/integrated_trial.py
.\.venv\Scripts\python.exe -B inkbridge_auto.py
```

In the second window run the editable reply helper.

```powershell
.\.venv\Scripts\python.exe -B -u vector-study/integrated_trial.py --watch
```

Wait for both watchers before sending a fresh question. Use portrait, default zoom, a Blank page, a visible selected InkBridge layer and clear space below the selection. Keep the toolbar visible. Avoid writing or navigating during replacement. Check neighboring pages, reopen the notebook and check phone sync. If the result is uncertain, inspect both pages before retrying.

Stop the automatic watcher with `python inkbridge_auto.py --stop` from the same environment. Stop the editable helper with Ctrl+C while idle. No boot changes are needed.
