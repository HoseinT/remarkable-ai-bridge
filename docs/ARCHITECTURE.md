# Architecture and privacy

## Capture to preview

1. The QMD patch records the selected rectangle and document and page identifiers. The tablet writes a capture to its outbox.
2. The Windows watcher skips preexisting captures at startup. It receives new captures over SSH, stores metadata and caches the original PDF when available.
3. The agent tracks requests and document-specific Codex conversations in SQLite. It can extract page-labelled text from a cached PDF. A separate conversation is used for project development.
4. The renderer uses Marked, KaTeX and Playwright to create a paginated image preview. The publisher transfers the images and signals the tablet through the XOVI broker. A multi-image preview does not imply multi-page insertion support.

## Editable replacement

The helper offers replacement only for matching fresh requests in the disposable notebook. A tap produces an approval event tied to the current preview. The helper checks the exported page sequence, creates a reconstructed scene and saves a verified full notebook backup before uploading a temporary single-page notebook. The tablet requests a native copy after the captured page and navigates to it.

Before any removal, the helper checks a fresh export against the backup, including order, original page files, merged scene and JPEG attachments. The tablet rechecks the visible document, page, layer, stroke count and deadline. It requests removal once and checks the resulting page mapping. If pre-removal checks fail after copying, both pages may remain. An interruption after requesting removal requires inspection.

Editable rendering supports a limited stroke alphabet and math syntax. It wraps to the selected width. A crossing stroke can extend up to eight pixels below the box. Placement starts 32 pixels below the lower of the selection edge and the lowest stroke. Unrelated ink below the box can block preparation. Unsupported templates, native text, tags, covers, insufficient space or unsupported assets may prevent replacement.

## Data boundaries

- The Windows runtime directory is `~/remarkable-captures`. It can contain captures, original PDFs, extracted text, prompts, answers, conversation identifiers, registry files, logs and notebook backups. Keep the entire tree outside the repository.
- Backups are stored under the document's private attempt directory. Temporary notebooks and changes to the destination can sync to other devices. Retain backups until the result has been checked.
- Codex receives the selection and can access document context. Only process material approved for this use. A private Git repository does not change what the running application sends to Codex or reMarkable sync.
- Use local SSH and Codex credentials. Never commit keys, tokens, raw logs, firmware dumps, real document identifiers or screenshots. Review staged diffs before publishing.
