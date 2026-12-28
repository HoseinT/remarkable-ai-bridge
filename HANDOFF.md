# Development baseline

The current build supports manual startup, automatic previews for fresh captures, a persistent conversation per document and two preview actions. Editable replacement is restricted to the disposable test notebook. The project is experimental.

The reference tablet patch has SHA-256 `e2b7e1568336b6fc7102c4e1952036b64ba3f0752924c6ab962647b039841f23`. The generator reproduces it from the pinned base. The last wrapping and stroke-tail fixes were Windows helper changes.

## Verified on the reference installation

- Image insertion, layer management, delayed previews after reopening during a session, annotated PDF export and phone sync have been observed in prior trials.
- Editable replacement succeeded on the last page and on a middle page. A seven-page export after one-tap replacement matched the expected merged scene. The six other pages and their attachments were unchanged.
- The latest one-tap build still needs a dedicated reopening, phone sync and image fallback check. The repository copy has its own offline tests. It has not been used to replace the running installation.

## Next test

Use the [setup guide](docs/SETUP.md) and a disposable notebook. Check the wrapped replacement after reopening on the tablet and phone. Test Add image with a separate request. Compare the exported page sequence and unaffected files before broadening notebook eligibility. Continue with the [roadmap](ROADMAP.md).
