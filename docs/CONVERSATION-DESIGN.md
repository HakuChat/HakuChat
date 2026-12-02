# A phone companion you can come back to

Opening Haku on a phone should answer three questions at a glance. Who am I talking to? Is this personal or work? If my connection dropped, where did we leave off? The first release in this design addresses the text conversation. The next milestone applies the same clarity to voice calls.

## Comparable projects

| Project | Frontend | Backend | Decision for Haku |
| --- | --- | --- | --- |
| SillyTavern | A local character-chat interface with detailed prompt and persona controls | A Node.js application connects to separately configured generation APIs | Put a character’s name and last message in the conversation picker. Keep personality editing in Settings so choosing someone takes one tap from the list. [Project](https://github.com/SillyTavern/SillyTavern) · [API connections](https://docs.sillytavern.app/usage/api-connections/) |
| Open WebUI | A Svelte web interface for self-hosted model conversations | A Python/FastAPI server connects to Ollama and other model providers | Keep the model connection behind Haku’s gateway. The phone owns the question and can retry it after the connection drops. [Project](https://github.com/open-webui/open-webui) · [Server entry point](https://github.com/open-webui/open-webui/blob/main/backend/open_webui/main.py) |
| Moshi | A browser voice client with echo cancellation and buffering | Streaming inference implementations in PyTorch, MLX and Rust | Keep live audio on its own duplex connection. A text retry should touch only Ollama. [Architecture and clients](https://github.com/kyutai-labs/moshi#organisation-of-the-repository) |

These projects were reviewed as design references. The implementation uses Haku’s own HTML, JavaScript, Python gateway and icon artwork.

## Implemented conversation flow

**Find someone.** Open Conversations beside Personal and Work. Each row names the character and context. The second line shows the last saved message, or the character’s role for a new conversation. Search by character, mode or scene. A saved scene opens at its last turn. Starting the scene from Fun still begins a fresh run.

**Keep your place.** Drafts stay in memory for the lifetime of the tab, keyed by character, mode and scene. Send saves the user’s message to the existing phone history immediately. During generation, the composer offers Stop reply. Users can type their next thought while a reply arrives or visit another character and return.

**Recover.** A successful terminal event commits the assistant reply. Until then, streamed text is provisional. A stopped or interrupted reply leaves the original question with a Retry reply action, including after a reload. Retry resends the existing turn once. Closing the browser connection releases the gateway’s upstream model request.

## Next voice milestone

Make the **Call** screen open on the selected person, with their name, microphone state and one primary call action. During a call, give captions the largest readable area and keep Mute and End within thumb reach. Offer the mascot as a secondary view. Show the difference between connecting, listening, muted and disconnected in words. On a disconnect, offer a deliberate Call again action and start a fresh audio session.

Keep Haru’s live audio relay independent of text generation. Reuse the existing caption events. Use Whisper only for the existing opt-in transcription paths. Test the design on the project owner’s phone and PC before choosing buffering or model changes.

| Release check | Pass condition |
| --- | --- |
| Call with the screen reader on | The person can identify the callee, hear connection changes, mute and hang up without moving focus for every caption. |
| Interrupt a speaking character | The caller can speak over Haru. Record perceived delay and compare with the same device and model on main. |
| Drop Wi-Fi during a call | The disconnected state is visible, audio capture ends and starting another call requires a tap. |
| Local text and voice readiness | A working text model can answer even when Haru is unavailable. A failed text request leaves the original question available to retry. |
