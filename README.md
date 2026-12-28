# InkBridge

InkBridge connects a reMarkable 2 to a Windows computer running Codex CLI. Select handwriting or a PDF excerpt with the pen, send it, and preview the answer on the tablet. Each document has its own conversation.

| Action | Result |
| --- | --- |
| Add image | Places a single rendered response on the InkBridge layer. |
| Replace current page | Creates a copy with editable pen strokes, verifies it, then removes the original using native controls. One tap authorizes the operation. |

Replacement is experimental and restricted to a disposable notebook named **IB Copy 7429**. This name is a shared test fixture in the helper and tablet code. Use a unique notebook with that exact name and no valuable content. Replacement changes the page ID and may lose undo history. Use the image path for PDFs.

## Start here

1. Follow the [Windows setup and recovery guide](docs/SETUP.md).
2. Read [how data and page replacement work](docs/ARCHITECTURE.md).
3. Check the [verified baseline](HANDOFF.md) and [development plan](ROADMAP.md).

## Source map

| Location | Responsibility |
| --- | --- |
| `inkbridge_auto.py`, `inkbridge_receive_context.py` | Windows session, SSH transfer and document context |
| `inkbridge_agent.py` | Codex conversations, PDF text extraction and request tracking |
| `inkbridge_publish.py`, `inkbridge_render.cjs` | Preview delivery, Markdown and KaTeX rendering |
| `inkbridge-capture-auto-layers.qmd` | Pinned tablet patch used as build input |
| `vector-study/build_choices.py` | Generates the current two-action tablet patch |
| `vector-study/integrated_trial.py` | Editable reply watcher and replacement verification |
| `vector-study/` | Layout, stroke generation, notebook export and reconstruction, tests |

The repository contains the active implementation and synthetic tests. Device resources, historical experiments, notebook backups and runtime data stay outside Git. Running the watcher sends selected content to Codex. Review the [privacy notes](docs/ARCHITECTURE.md) before use.
