# InkBridge contributor instructions

Read HANDOFF.md and docs/SETUP.md first. Use native Windows PowerShell, Python, Node and OpenSSH. Check paths, firmware and deployed versions using read-only operations first. Test locally and explain changes before asking for approval to deploy or restart Xochitl.

Verify a fresh backup outside the loader before each deployment. Keep one active InkBridge QMD and a stock recovery route. Preserve sync. Do not edit live native document storage, change firmware or boot configuration, disable sync or modify unrelated extensions.

Use native UI and controller operations. Test on disposable content first. Fail closed on unknown targets, prevent duplicate insertion and report failures. Distinguish mock results from human verification of gestures and visible changes.

Keep credentials, captures, documents, registry databases, session IDs, firmware dumps and raw logs outside Git. Keep development separate from document conversations. Record confirmed outcomes in HANDOFF.md and next steps in ROADMAP.md without personal details.
