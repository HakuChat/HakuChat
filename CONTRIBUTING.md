# Contributing

Thanks for helping. Small contributions are welcome: a new scene, a character, a fixed typo, or a benchmark from your GPU.

## Good first contributions

- **Share your numbers.** Open an issue with your GPU, Haru version and quant, and how calls felt (lag, stutter, echo).
- **Characters and scenes** live in `index.html` (`characters`, `SCENES`). They're plain data.
- **Anything on the [roadmap](ROADMAP.md).** Comment on or open an issue first so work isn't duplicated.

## Ground rules

- **Local only.** No cloud APIs, analytics, trackers or accounts. External network calls are only for downloading models the user asked for.
- **Privacy by default.** Audio isn't recorded unless the user explicitly opts in for that call. Nothing personal is written to disk on the server.
- **No build step.** Keep the front end as plain HTML, CSS and JavaScript the browser runs directly.
- **Keep the gateway locked down.** New static files go into the allowlist in `server.py` `asset()`. New endpoints go through the `guard` middleware.
- **PWA: shell only, and bump the cache name.** The service worker (`sw.js`) precaches only the app shell — never `/api/*`, `/v1/*` or audio. If you change a shell file, bump the `CACHE` name in `sw.js` (e.g. `haku-chat-v1` → `haku-chat-v2`) in the same change, or phones keep serving the old shell. New static files go in the allowlist *and* the `SHELL` list in `sw.js`.
- **Backup format: don't change it silently.** Import/export follow [docs/BACKUP.md](docs/BACKUP.md). If the format has to change, bump `formatVersion` and keep the importer accepting the old version.
- **Icons come from the SVG.** The PWA icons (`media/icon-192.png`, `media/icon-512.png`) are generated from `media/icon.svg` on a PC (any SVG-to-PNG export at 192×192 and 512×512). Don't commit placeholder or guessed PNGs.
- **Plain words in the interface.** Name things by what the user does ("Call", "Ring me later"), not by how they work.

## Before opening a pull request

1. `python -m unittest tests.test_gateway tests.test_transcript -v` passes.
2. Try your change at phone width (about 375 px), in light and dark mode, with no console errors.
3. If it touches calls, test a real call and say what you tested and on what device.
4. If it touches the PWA, test install on a real phone: add to home screen, open it, then update a shell file, bump the cache name, and confirm the phone gets the new version.
5. If it touches backup/restore, test the round trip in [docs/BACKUP.md](docs/BACKUP.md) (export → clear site data → import → undo).
6. Describe what changed and why, and what you couldn't test.

Everyone taking part is expected to follow the [Code of Conduct](CODE_OF_CONDUCT.md). By contributing you agree your work is released under the MIT licence.
