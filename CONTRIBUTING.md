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
- **Plain words in the interface.** Name things by what the user does ("Call", "Ring me later"), not by how they work.

## Before opening a pull request

1. `python -m unittest tests.test_gateway tests.test_transcript -v` passes.
2. Try your change at phone width (about 375 px), in light and dark mode, with no console errors.
3. If it touches calls, test a real call and say what you tested and on what device.
4. Describe what changed and why, and what you couldn't test.

Everyone taking part is expected to follow the [Code of Conduct](CODE_OF_CONDUCT.md). By contributing you agree your work is released under the MIT licence.
