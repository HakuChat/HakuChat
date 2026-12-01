# Backup & restore — spec

Status: **implemented in this branch** — the Settings screen exports/imports in this format. This document is the contract it follows: no new dependencies, no server
changes, everything in the phone's browser.

Pattern: the shape is taken from Zoned's full backup (MIT, see
ATTRIBUTIONS.md) — one dated JSON file holding all local data, import with
validation, a merge/replace choice, and automatic rollback if the import
fails — and from LibreChat's per-conversation JSON export (MIT), which is
the model for the file being plain, readable JSON a user can inspect.
No code was copied from either project; only the pattern.

## What is backed up

Everything the app stores in the phone's browser, under these `localStorage`
keys (all current as of this branch — verify against `app.js` /
`index.html` before wiring):

| Key | Contents |
| --- | --- |
| `haru.characters` | Array of character objects: `id`, `name`, `role`, `trait`, `greet`, `pitch`, `rate`, `color`, `voice`, `callerName`. |
| `haru.identity` | Object: `app`, `owner`, `mascot`, `interviewer` (character id). |
| `haru.threads` | Object keyed by thread key (`mode/characterId/sceneId`, e.g. `chat/alex/`), each value an array of `{role, content}` messages (`role` is `user` or `assistant`). The app caps each thread at 160 messages. |
| `haru.brief` | Work-mode brief text (string). |
| `haru.jobBrief` | Interview job brief text (string). |
| `haru.transcribeOpt` | Boolean: interview "write down my answers" opt-in. |
| `haru.sound` | Boolean: read-aloud / sound on. |

What is **not** in a backup, by design: call audio (never recorded), live
interview transcripts that were never saved, and anything on the PC
(models, `.haru/` logs, `phone-host.txt`). A backup moves *your side* of
the app to another phone; the PC side is set up separately.

## Export format

One JSON file, downloaded to the phone. Filename:

```
haku-chat-backup-YYYY-MM-DD.json        e.g. haku-chat-backup-2026-12-01.json
```

File contents:

```json
{
  "format": "haku-chat-backup",
  "formatVersion": 1,
  "app": "Haku Chat",
  "exportedAt": "2026-12-01T19:00:00.000Z",
  "data": {
    "characters": [ { "id": "alex", "name": "Companion", "...": "..." } ],
    "identity": { "app": "Haku Chat", "owner": "", "mascot": "Agent", "interviewer": "max" },
    "threads": { "chat/alex/": [ { "role": "user", "content": "hi" } ] },
    "brief": "",
    "jobBrief": "",
    "transcribeOpt": false,
    "sound": true
  }
}
```

Rules for the exporter:

- `format` must be exactly `"haku-chat-backup"` and `formatVersion` an
  integer. Bump `formatVersion` (and keep the importer accepting the old
  one) if the shape ever changes — never silently change the shape.
- `exportedAt` is an ISO 8601 UTC timestamp, taken at export time.
- Every section in `data` is optional in the file, but the exporter always
  writes all seven (empty array / object / string / `false` when there is
  nothing to save), so a backup is always a complete picture.
- Export reads the live `localStorage` values at the moment the button is
  pressed. It does not re-serialise in-memory state that hasn't been saved
  yet — so export *after* any pending save, or save first.
- The file is plain, unencrypted JSON. Anyone holding it can read your
  chats and character notes. The UI text below says so in plain words.
- Suggested size guard: refuse to export if the serialised file would be
  over 10 MB (that means something unexpected is in storage — say so
  instead of writing a file the importer will choke on).

## Import

### Steps (in this order — the order is the safety)

1. **Pick a file.** A file input accepting `.json` only. Read it as text.
   Refuse files over 10 MB before parsing.
2. **Parse.** `JSON.parse` in a `try/catch`. Unparseable → error, nothing
   touched (see error cases).
3. **Validate.** Check, and reject the whole file if any check fails —
   never import half a file:
   - Top level is an object, `format === "haku-chat-backup"`,
     `formatVersion` is a number and `<=` the version this build
     understands (a newer version → "made by a newer Haku Chat" error).
   - `data` is an object.
   - If present, `characters` is an array; every character is an object
     with a non-empty string `id` and `name`. Unknown extra fields are
     kept as-is (forward-compatible). Duplicate ids → reject.
   - If present, `identity` is an object; `interviewer`, when present,
     must be a string.
   - If present, `threads` is an object; every value is an array of
     objects with string `role` (`user` or `assistant`) and string
     `content`. Cap each thread at 160 messages on import (drop the
     oldest, same as the app does live). Thread keys must match
     `mode/characterId/sceneId` (two slashes, non-empty first part).
   - If present, `brief` / `jobBrief` are strings, `transcribeOpt` /
     `sound` are booleans.
   - Any section missing from `data` is treated as "not in this backup"
     and left alone in merge mode (see below).
4. **Snapshot (rollback).** Before writing anything, save the *current*
   values of all seven keys as one JSON string under
   `haru.backup.beforeImport`, plus `haru.backup.beforeImportAt` (ISO
   timestamp). This is the automatic rollback: if anything below throws,
   or the user presses **Undo import**, the snapshot is written back.
   Only one snapshot is kept — a new import overwrites the old one.
5. **Ask merge or replace.** Two buttons, no default action until the
   user picks:
   - **Merge (keep what I have):** characters with an id already on the
     phone are *kept as they are* (the phone wins); characters with a new
     id are added. Threads: a thread key already on the phone keeps the
     phone's messages and *appends* the backup's messages after them
     (deduped by exact `role`+`content` match, oldest first, then capped
     at 160); a new thread key is added whole. `identity`, `brief`,
     `jobBrief`, `transcribeOpt`, `sound`: the phone's current values win
     — the backup's are ignored — because silently overwriting the user's
     name and settings on a merge would be a nasty surprise. The result
     screen says exactly that.
   - **Replace (start from this backup):** every section present in the
     backup overwrites the phone's value wholesale. Sections *missing*
     from the backup are left alone (a partial backup must not wipe a
     section it never contained). The result screen lists what was
     replaced.
6. **Write.** Write the seven keys, then re-read them back and compare
   with what was intended. If the write or the read-back fails, restore
   the snapshot and report the failure. On success, reload the Settings
   and chat views from storage (same path as a fresh page load — do not
   try to patch the live UI piecemeal).
7. **Report.** One plain-language line: how many characters, threads and
   messages were imported, in which mode, and that the previous data can
   be undone. Keep the **Undo import** button visible until the user
   leaves Settings or imports again.

### Error cases

| Problem | What the user sees | What happens to their data |
| --- | --- | --- |
| File isn't JSON | "That file isn't a Haku Chat backup." | Nothing touched. |
| Wrong `format` / missing `data` | "That file isn't a Haku Chat backup — it looks like something else." | Nothing touched. |
| `formatVersion` newer than this build | "This backup was made by a newer Haku Chat. Update the app, then try again." | Nothing touched. |
| A character has no id/name, duplicate ids, a thread message has no text | "This backup is damaged: [first problem found]. Nothing was imported." | Nothing touched. |
| File over 10 MB | "That backup is too large to import (over 10 MB)." | Nothing touched. |
| Write/read-back fails mid-import | "The import failed halfway. Your previous chats and characters were put back." | Snapshot restored automatically. |
| Import succeeds but looks wrong | User presses **Undo import** | Snapshot written back; the undo button disappears after use. |

All error strings go through the app's existing `toast()` path. Never
show a stack trace or raw JSON to the user.

## Settings UI text (draft for the frontend worker)

Place a **Backup & restore** section in Settings, after the character
editor and the "Profiles and settings are saved in this browser." note.
Use these exact words unless the frontend worker finds a clearer phrasing
— the privacy warning in particular must not be softened:

> **Backup & restore**
>
> Your chats, characters and settings live only in this browser. If you
> clear site data or switch phones, they are gone. Back up before you do
> either.
>
> [Export backup] — downloads `haku-chat-backup-YYYY-MM-DD.json`.
>
> *This file is not encrypted. It contains your chats and character
> notes. Keep it somewhere private, and don't send it to anyone you
> wouldn't show your chats to.*
>
> [Import backup…] — pick a backup file, then choose **Merge** (keep what
> I have, add what's new) or **Replace** (start from this backup). Your
> current data is kept aside first, so you can undo an import.
>
> [Undo import] *(only shown after an import)* — puts back the chats and
> characters you had before the last import.

## Implementation checklist (for the integrator, ~1 hour)

- [ ] `exportBackup()` in `app.js`: read the seven keys, build the file
      object above, `Blob` + `a.download` with the dated filename.
- [ ] `validateBackup(data)` in `app.js`: returns `{ok: true}` or
      `{ok: false, reason: "<one plain sentence>"}`. No writes inside it.
- [ ] `importBackup(file, mode)` in `app.js`: parse → validate → snapshot
      to `haru.backup.beforeImport` → apply merge/replace → write →
      read-back → report. Wrap the write phase in try/catch with snapshot
      restore on failure.
- [ ] `undoImport()` in `app.js`: write the snapshot back, clear the
      snapshot keys, reload views.
- [ ] Settings markup in `index.html` (the text above) with the three
      buttons; wire them in `app.js`. No server change, no new endpoint.
- [ ] Manual test: export → clear site data → import (replace) → chats
      and characters are back. Then: change a character name → import the
      same file (merge) → the changed name survives. Then: import a
      hand-corrupted file → nothing changes. Then: undo → previous data
      returns.
