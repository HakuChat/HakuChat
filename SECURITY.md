# Security

## Reporting a problem

Please **don't open a public issue** for security problems. Report them privately instead:
**Security** tab → **Report a vulnerability** (GitHub private vulnerability reporting).

Include what you found, how to reproduce it, and what someone could do with it. You'll get a reply as soon as a maintainer sees it. This is a volunteer project, so please allow a little time.

## What's in scope

- The gateway (`server.py`): its host, origin and content-type checks, the file allowlist, and the WebSocket relay.
- Anything that could expose audio, transcripts or chats beyond the user's own devices.
- Anything that lets a web page the user visits reach the gateway or the engines behind it.

## How Haku Chat is meant to be run

The gateway has **no login**. Its protection is that only the user's own devices can reach it. Run it as the README describes:

- Gateway, Ollama and speech.cpp listen on `127.0.0.1` only.
- Phones connect through `tailscale serve` (private to your tailnet). **Never** use `tailscale funnel`, router port-forwarding or `0.0.0.0`, because that puts it on the open internet.

A problem that only exists when it's exposed against this advice is still worth reporting if the app could warn about or prevent it.
