# InkBridge roadmap

## 1. Reliable placement and recovery

- [x] Support one-tap replacement on eligible middle and final pages with a verified backup.
- [x] Wrap text to the selection width and tolerate small pen tails.
- [ ] Recheck Add image, reopening and phone sync on the latest build.
- [ ] Explain failed preparation on the tablet. Distinguish blocked space, unsupported content, expired approval and connectivity failures.
- [ ] Find available space around handwriting and image attachments. Reject ambiguous placement.
- [ ] Verify long preview pagination. Design continuation pages with persistent duplicate protection and recovery from partial operations.
- [ ] Define retention and safe cleanup for staging notebooks and backups.

## 2. Broader document support

- [ ] Test more notebook templates and page counts before relaxing the disposable notebook restriction.
- [ ] Evaluate editable PDF annotation without disturbing the PDF background, native annotations or export.
- [ ] Add landscape selection and verify placement under rotation, zoom and pan.

## 3. Writing and research tools

- [ ] Improve stroke typography, mathematical notation, diagrams and spacing controls.
- [ ] Prototype native typed paragraphs with editable ink for equations. Compare reflow, storage, search, latency and sync.
- [ ] Offer moving selected handwriting to the InkBridge layer or replacing it with reviewed transcription. Preserve unrelated ink and provide recovery.
- [ ] Support visual inspection of PDF pages when extraction loses equations or figures.
- [ ] Explore follow-up actions, conversation branches and AI-only export.

## 4. Daily operation

- [ ] Recover pending previews across restarts without repeating insertions.
- [ ] Measure response latency and simplify manual start, stop and status checks.
- [ ] Add model and response preferences. Keep device recovery and sync checks in release testing.
