"use strict";
function readSaved(key, fallback) {
  try { return JSON.parse(localStorage.getItem(key)) ?? fallback; }
  catch { return fallback; }
}
characters = readSaved("haru.characters", characters);
/* N1: first-run defaults are person names now, not role labels. Saved characters
   keep whatever the user called them — except an untouched default label, which
   is renamed to its new person name. Exact match only, so a user's own rename
   or own character is never touched. */
const _oldDefaultNames = {alex:"Companion", emma:"Friend", liam:"Mate", sofia:"Coach", noah:"Storyteller", grace:"Family", max:"Interviewer", olivia:"Debater"};
const _newDefaultNames = {alex:"Alex", emma:"Emma", liam:"Liam", sofia:"Sofia", noah:"Noah", grace:"Grace", max:"Max", olivia:"Olivia"};
let _renamedDefaults = false;
for (const c of characters) {
  if (_oldDefaultNames[c.id] && c.name === _oldDefaultNames[c.id]) { c.name = _newDefaultNames[c.id]; _renamedDefaults = true; }
}
if (_renamedDefaults) localStorage.setItem("haru.characters", JSON.stringify(characters));
state.sound = readSaved("haru.sound", true) !== false;
$("soundBtn").setAttribute("aria-pressed", String(state.sound));
for (const c of characters) {
  c.callerName ??= defaultCallerNames[c.id] || "";
}
const identity = Object.assign({app:"Haku Chat", owner:"", mascot:"Haku", interviewer:"max"}, readSaved("haru.identity", {}));
function interviewer() { return charById(identity.interviewer); }
function refreshIdentity() {
  document.title = identity.app;
  $("brandName").textContent = identity.app;
  $("mascotName").textContent = identity.mascot;
  applyAppearance();
  $("appNameInput").value = identity.app;
  $("ownerInput").value = identity.owner;
  $("mascotInput").value = identity.mascot;
  $("interviewerSelect").replaceChildren(...characters.map(c => new Option(c.name, c.id)));
  $("interviewerSelect").value = interviewer().id;
  $("interviewBtn").textContent = "Interview with " + interviewer().name;
  renderLiveWho();
}
$("identityForm").onsubmit = e => {
  e.preventDefault();
  const app = $("appNameInput").value.trim(), mascot = $("mascotInput").value.trim();
  if (!app || !mascot) return toast("Enter an app name and a mascot name.");
  Object.assign(identity,{app, mascot, owner:$("ownerInput").value.trim(), interviewer:$("interviewerSelect").value});
  localStorage.setItem("haru.identity", JSON.stringify(identity));
  refreshIdentity(); toast("Settings saved");
};
$("briefText").value = readSaved("haru.brief", "");
$("briefText").oninput = () => localStorage.setItem("haru.brief", JSON.stringify($("briefText").value));
const threads = readSaved("haru.threads", {});
const pending = new Map();
function threadKey() { return [state.mode, state.activeId, state.scene || ""].join("/"); }
const drafts = new Map();
const replyErrors = new Map();
let composerKey = null;

function restoreDraft() {
  const key = threadKey();
  if (composerKey === key) return;
  if (composerKey && inputEl.value) drafts.set(composerKey, inputEl.value);
  else drafts.delete(composerKey);
  composerKey = key;
  inputEl.value = drafts.get(key) || "";
  inputEl.dispatchEvent(new Event("input"));
}
function appendDictation(key, text) {
  const current = key === threadKey();
  const draft = current ? inputEl.value : drafts.get(key) || "";
  const next = [draft.trim(), text].filter(Boolean).join(" ").slice(0, 6000);
  if (current) {
    inputEl.value = next;
    inputEl.dispatchEvent(new Event("input"));
    inputEl.focus();
  } else drafts.set(key, next);
}
function syncReplyControls() {
  const busy = pending.has(threadKey());
  $("sendMessage").hidden = busy;
  $("stopReply").hidden = !busy;
  drawAgent();
}
$("stopReply").onclick = () => pending.get(threadKey())?.controller.abort();

function showRetry(key) {
  const card = document.createElement("div");
  card.className = "reply-recovery";
  const note = document.createElement("p");
  note.setAttribute("role", "status");
  note.textContent = replyErrors.get(key) || "This message is waiting for a reply.";
  const retry = document.createElement("button");
  retry.className = "reply-action";
  retry.textContent = "Retry reply";
  retry.onclick = () => sendUser(threads[key].at(-1).content, true);
  card.append(note, retry);
  messagesEl.append(card);
  messagesEl.scrollTop = messagesEl.scrollHeight;
}
function resetSceneReply() {
  const key = threadKey();
  pending.get(key)?.controller.abort();
  pending.delete(key);
  replyErrors.delete(key);
}
function restoreChat() {
  restoreDraft();
  messagesEl.replaceChildren();
  const key = threadKey();
  const items = threads[key] || [];
  setWelcome(!items.length);
  $("contextName").textContent = SCENES.find(s => s.id === state.scene)?.name || "Conversation";
  inputEl.placeholder = "Message " + active().name + "…";
  for (const item of items) addMsg(item.content, item.role === "user" ? "me" : "them");
  const turn = pending.get(key);
  if (turn) messagesEl.append(turn.progress);
  else if (items.at(-1)?.role === "user") showRetry(key);
  syncReplyControls();
}

function renderConversations() {
  const list = $("conversationList");
  list.replaceChildren();
  const query = $("threadSearch").value.trim().toLowerCase();
  for (const c of characters) {
    const scenes = SCENES.filter(scene => scene.charId === c.id && threads["chat/" + c.id + "/" + scene.id]?.length);
    const choices = [{mode:"chat", label:"Personal"}, {mode:"work", label:"Work"}, ...scenes.map(scene => ({mode:"chat", label:scene.name, scene:scene.id}))];
    for (const choice of choices) {
      const key = [choice.mode, c.id, choice.scene || ""].join("/");
      const items = threads[key] || [];
      // Offer a fresh chat for each character in the selected mode, plus every saved conversation.
      if (!items.length && choice.mode !== state.mode) continue;
      const name = c.name + " · " + choice.label;
      let snippet = items.at(-1)?.content || c.role;
      if (query && !name.toLowerCase().includes(query)) {
        const match = items.slice().reverse().find(item => item.content.toLowerCase().includes(query));
        if (!match) continue;
        const start = Math.max(0, match.content.toLowerCase().indexOf(query) - 24);
        snippet = (start ? "…" : "") + match.content.slice(start);
      }
      const row = document.createElement("button");
      row.className = "thread-row";
      row.setAttribute("aria-current", String(key === threadKey()));
      const avatar = document.createElement("span");
      avatar.className = "avatar";
      characterBadge(avatar, c);
      avatar.setAttribute("aria-hidden", "true");

      const body = document.createElement("span");
      const title = document.createElement("strong");
      title.textContent = name;
      const preview = document.createElement("small");
      preview.textContent = snippet;
      body.append(title, preview);
      row.append(avatar, body);
      row.onclick = () => {
        $("conversationPicker").close();
        if (live) hangup();
        showView("chat");
        if (key === threadKey()) return;
        state.activeId = c.id;
        setMode(choice.mode, choice.scene);
        renderBar();
        renderChars();
      };
      list.append(row);
    }
  }
  if (!list.childElementCount) list.textContent = "No matching conversations.";
}
$("openConversations").onclick = () => {
  $("threadSearch").value = "";
  renderConversations();
  $("conversationPicker").showModal();
  $("threadSearch").focus();
};
$("conversationPicker").onkeydown = event => {
  if (event.key === "Escape") {
    event.preventDefault();
    $("conversationPicker").close();
  }
};
$("conversationPicker").onclose = () => searchButton().focus();
$("threadSearch").oninput = renderConversations;
async function post(path, data) {
  const response = await fetch("/api/" + path, {
    method: "POST", headers: {"Content-Type":"application/json"},
    body: JSON.stringify(data), cache:"no-store"
  });
  if (!response.ok) throw Error((await response.text()).slice(0, 160));
  return response.json();
}
async function streamReply(data, onText, signal) {
  const response = await fetch("/api/chat", {method:"POST", headers:{"Content-Type":"application/json"},
    signal, body:JSON.stringify({...data, stream:true})});
  if (!response.ok) throw Error((await response.text()).slice(0,160));
  // The previous gateway can still serve the page during an upgrade.
  if (response.headers.get("content-type")?.includes("application/json")) return (await response.json()).reply;
  const reader = response.body.getReader(), decoder = new TextDecoder();
  let tail = "", reply = "";
  try {
    while (true) {
      const {value, done} = await reader.read();
      if (done) throw Error("Reply interrupted. Please retry.");
      const lines = (tail + decoder.decode(value, {stream:true})).split("\n");
      tail = lines.pop();
      for (const line of lines) {
        const event = JSON.parse(line);
        if (event.error) throw Error(event.error);
        if (event.text) { reply += event.text; onText(reply); }
        if (event.done) return reply.trim();
      }
    }
  } finally { reader.releaseLock(); }
}
function saveChat() {
  try { localStorage.setItem("haru.threads", JSON.stringify(threads)); }
  catch { toast("Phone storage is full or unavailable. Recent changes are only saved in this tab."); }
}
async function sendUser(value, retry = false) {
  const text = value.trim().slice(0, 6000);
  const key = threadKey();
  if (!text) return;
  if (pending.has(key)) return toast("Wait for the current reply or press Stop reply.");
  const items = threads[key] ||= [];
  const scene = SCENES.find(s => s.id === state.scene);
  const persona = [identity.owner && "You are talking to " + identity.owner, active().name, active().role, active().trait, scene?.open,
    state.storyTurn && "Co-write a story one line at a time."].filter(Boolean).join(". ");
  messagesEl.querySelector(".reply-recovery")?.remove();
  replyErrors.delete(key);
  if (!retry) {
    items.push({role:"user", content:text});
    if (items.length > 160) items.shift();
    saveChat();
    addMsg(text, "me");
    if (inputEl.value.trim() === text) {
      inputEl.value = "";
      inputEl.dispatchEvent(new Event("input"));
    }
  }
  const progress = document.createElement("div");
  progress.className = "typing";
  progress.textContent = active().name + " is replying…";
  messagesEl.append(progress);
  const controller = new AbortController();
  const turn = {progress, controller};
  pending.set(key, turn);
  syncReplyControls();
  messagesEl.scrollTop = messagesEl.scrollHeight;
  try {
    const reply = state.mode === "chat" && state.quizStep >= 0 ? funReply(text) :
      await streamReply({mode:state.mode, persona, brief:state.mode === "work" ? $("briefText").value : "", messages:items.slice(-16)}, partial => {
        const bottom = messagesEl.scrollHeight - messagesEl.scrollTop - messagesEl.clientHeight < 64;
        progress.className = "msg them";
        progress.textContent = partial;
        if (key === threadKey() && bottom) messagesEl.scrollTop = messagesEl.scrollHeight;
      }, controller.signal);
    if (pending.get(key) !== turn || controller.signal.aborted) return;
    if (!reply?.trim()) throw Error("The model returned an empty reply.");
    items.push({role:"assistant", content:reply});
    if (items.length > 160) items.shift();
    saveChat();
    if (key === threadKey()) addMsg(reply, "them", !live && !document.hidden && $("view-chat").classList.contains("on") && !$("veil").classList.contains("on"));
  } catch (error) {
    if (pending.get(key) === turn) {
      replyErrors.set(key, controller.signal.aborted ? "Reply stopped." :
        error instanceof TypeError ? "Lost contact with the PC. Check the connection and retry." : error.message);
    }
  } finally {
    progress.remove();
    if (pending.get(key) === turn) {
      pending.delete(key);
      syncReplyControls();
      if (key === threadKey() && items.at(-1)?.role === "user") showRetry(key);
    }
  }
}

let live = null;
// Ten minutes per call. Measured 1 Dec 2026 on a GTX 1070: a full 600 s call grew Haru's memory by
// about 410 MB at the start, then about 2 MB a minute, and kept real time throughout.
const CALL_SECONDS = 600;
let lastHangup = 0;
const fmtLeft = s => Math.floor(Math.max(0, s) / 60) + ":" + String(Math.max(0, s) % 60).padStart(2, "0");

/* Who the "Call now" button will reach, said before the microphone is touched. */
function renderLiveWho() {
  const c = active();
  $("liveWho").textContent = "You'll talk to " + c.name + (c.role ? ", " + c.role.split("—")[0].trim().toLowerCase() : "") +
    ". Up to ten minutes. Your microphone turns on when you press Call.";
  $("liveBtn").textContent = "Call " + c.name + " now";
  characterBadge($("liveAvatar"), c);
}

function hangup(reason) {
  const session = live;
  if (!session) return;
  live = null;
  cancelAnimationFrame(session.animation);
  drawAgent();
  lastHangup = Date.now();
  clearTimeout(session.timeout);
  clearInterval(session.clock);
  clearTimeout(session.questionTimer);
  session.questionRequest?.abort();
  if (session.questionMode) window.speechSynthesis?.cancel();
  session.stream?.getTracks().forEach(t => t.stop());
  session.capture?.disconnect();
  session.socket?.close();
  session.ctx.close().catch(() => {});
  session.wakeLock?.release().catch(() => {});
  $("liveBtn").disabled = false;
  $("interviewBtn").disabled = false;
  $("livePanel").hidden = true;
  $("liveCard").classList.remove("is-live");
  $("liveCaption").textContent = "";
  $("micLevel").value = 0;
  if (session.overlay) closeCaller();
  $("liveMute").textContent = "Mute mic";
  if (session.interview) showInterviewLog(session);
  if (reason) toast(reason);
}

async function startLive(character = active(), incoming = false, opts = {}, retried = false) {
  if (live) return;
  if (!navigator.mediaDevices?.getUserMedia) {
    if (opts.overlay) closeCaller();
    return toast("Open the Tailscale HTTPS address to use your microphone.");
  }
  const ctx = new AudioContext();
  const session = live = {ctx, ready:false, received:0, sent:0, overlay:!!opts.overlay, realistic:!!opts.realistic, interview:!!opts.interview, transcript:!!opts.transcript, turns:[], name:character.name, characterId:character.id};
  window.speechSynthesis?.cancel();
  utterance = null;
  // Keep the screen on during a call: when it turns off, the phone stops the microphone
  // and the page is hidden, which ends the call. Unsupported browsers just carry on.
  navigator.wakeLock?.request("screen").then(lock => { if (live === session) session.wakeLock = lock; else lock.release(); }).catch(() => {});
  drawAgent();
  const playback = animateCall(session);
  const gate = session.voiceGain = ctx.createGain();
  gate.connect(playback);
  $("clearTools").hidden = session.interview;
  $("clearAsk").disabled = true;
  resetQuestion(session);
  $("liveBtn").disabled = true;
  $("interviewBtn").disabled = true;
  $("livePanel").hidden = false;
  $("liveMute").textContent = "Mute mic";
  $("liveStatus").textContent = "Connecting to " + character.name + "…";
  if (session.interview) { lastInterview = null; session.brief = $("jobBrief").value.trim(); $("interviewLog").hidden = true; $("interviewTurns").replaceChildren(); }
  try {
    await ctx.resume();
    const stream = await navigator.mediaDevices.getUserMedia({audio:{channelCount:1,echoCancellation:true,noiseSuppression:true,autoGainControl:true}});
    if (session !== live) { stream.getTracks().forEach(t => t.stop()); return; }
    session.stream = stream;
    await ctx.audioWorklet.addModule("/capture.js");
    if (session !== live) return;
    const capture = session.capture = new AudioWorkletNode(ctx, "haru-capture");
    ctx.createMediaStreamSource(stream).connect(capture);
    capture.connect(ctx.destination);
    const query = opts.transcript ? "?transcript=1" : "";
    const socket = session.socket = new WebSocket((location.protocol === "https:" ? "wss://" : "ws://") + location.host + "/v1/dialogue" + query);
    socket.binaryType = "arraybuffer";
    session.timeout = setTimeout(() => { if (session === live) hangup("Haru did not answer in 30 seconds. Check it is running on the PC."); }, 30000);
    socket.onopen = () => socket.send(JSON.stringify({type:"start", sample_rate:ctx.sampleRate,
      name:character.name, persona:(character.trait + (opts.persona ? " " + opts.persona : "")).slice(0, 900),
      language:"en", seed:42, backchannel:callSetting("haruBackchannel"), max_seconds:CALL_SECONDS,
      eop_bias:Number(callSetting("haruPace")), temperature:Number(callSetting("haruStyle")),
      ...(callSetting("haruGender") ? {gender:callSetting("haruGender")} : {}), speak_first:incoming || !!opts.interview, other_name:identity.owner || "friend",
      relationship:"You and the caller know each other and are chatting on the phone.",
      situation:"The caller is telling you about their day. You listen, then answer their question in clear English.",
      ...(incoming ? {situation:"You just phoned the listener and they picked up. Greet them in English and ask how their day is going."} : {}),
      ...(opts.situation ? {situation:opts.situation} : {})}));
    capture.port.onmessage = e => {
      if (!session.ready || session !== live || socket.readyState !== WebSocket.OPEN) return;
      const samples = new Int16Array(e.data);
      let power = 0;
      for (let i=0; i<samples.length; i+=8) power += (samples[i]/32768)**2;
      const rms = Math.sqrt(power/Math.ceil(samples.length/8));
      $("micLevel").value = Math.min(1, 5*rms);
      const now = performance.now();
      // Echo guard: on the speaker the mic also hears Haru. The phone plays sound later than it is
      // scheduled (its output delay), so the guard waits for that too before opening again.
      const echo = callSetting("echoGuard");
      const delay = (ctx.outputLatency || .15) + (ctx.baseLatency || 0);
      const haruTalking = echo !== "off" && ctx.currentTime < (session.haruLoudUntil || 0) + delay;
      // Noise gate: the room's own level is measured as the call goes (it follows quiet moments
      // quickly and loud ones slowly), so the phone's automatic volume boost can't lift hiss over
      // a fixed bar. Settings → background noise picks how far above the room a voice must be.
      const setting = MIC_GATES[identity.micGate] ?? MIC_GATES.normal;
      if (!haruTalking) session.floor = session.floor === undefined ? rms
        : rms < session.floor ? session.floor * .7 + rms * .3 : session.floor * .995 + rms * .005;
      const gate = setting && Math.max(setting, (session.floor || 0) * GATE_ABOVE_ROOM);
      // While Haru talks: the typical echo level of the last few seconds sets the bar to interrupt.
      let threshold = gate;
      if (haruTalking) {
        const echoes = session.echoes ||= [];
        echoes.push(rms); if (echoes.length > 60) echoes.shift();
        // The quieter end of recent levels is the echo; a voice talking over Haru sits well above it.
        const typical = [...echoes].sort((a, b) => a - b)[Math.floor(echoes.length * .3)];
        threshold = echo === "strict" ? Infinity : Math.max(gate, ECHO_LEVEL, typical * 3);
      }
      if (rms >= threshold) session.gateOpenUntil = now + 450;
      const voice = haruTalking ? rms >= threshold : !gate || now < (session.gateOpenUntil || 0);
      const heard = session.questionMode ? "Recording your question" : voice ? "Haru hears you"
        : haruTalking ? "Filtered: Haru talking" : "Filtered: background";
      if ($("micState").textContent !== heard) $("micState").textContent = heard;
      session.sent += e.data.byteLength / (2 * ctx.sampleRate);
      if (session.sent - session.received > 1.2) return hangup("The connection fell behind, so the call was ended. Try calling again.");
      if (session.questionMode === "record") session.questionChunks.push(e.data);
      socket.send(session.questionMode || !voice ? new ArrayBuffer(e.data.byteLength) : e.data);
    };
    let next = 0, rate = 24000;
    socket.onmessage = e => {
      if (session !== live) return;
      if (typeof e.data === "string") {
        const msg = JSON.parse(e.data);
        if (msg.type === "started") {
          clearTimeout(session.timeout); rate = msg.sample_rate; session.ready = true; session.startedAt = Date.now();
          $("liveCard").classList.add("is-live");
          $("clearAsk").disabled = false;
          const tick = () => {
            const left = CALL_SECONDS - Math.floor((Date.now() - session.startedAt) / 1000);
            $("liveStatus").textContent = "Haru connected · " + character.name + " · " + fmtLeft(left);
            if (session.realistic) {
              const s = Math.floor((Date.now() - session.startedAt) / 1000);
              $("callStatus").textContent = String(Math.floor(s / 60)).padStart(2, "0") + ":" + String(s % 60).padStart(2, "0");
              $("callClock").textContent = phoneClock();
            }
          };
          tick(); session.clock = setInterval(tick, 1000);
        } else if (msg.type === "text") {
          if (!session.questionMode) $("liveCaption").textContent = ($("liveCaption").textContent + msg.text).slice(-600);
          if (session.interview) addTurn(session, session.characterId, msg.text, true);
        } else if (msg.type === "you_said") {
          if (session.interview) addTurn(session, "you", msg.text, false);
        } else if (msg.type === "you_said_error") {
          session.transcriptWarning = "Part of this call could not be transcribed.";
        } else if (msg.type === "transcript_done" && session.endingInterview) {
          hangup("Interview ended.");
        } else if (msg.type === "error") {
          const text = msg.error?.message || "Haru reported a problem.";
          // Redialling straight after a call can reach Haru while it is still letting go of it.
          if (/already on another call/i.test(text) && !retried && Date.now() - lastHangup < 5000) {
            session.finishing = true;
            clearTimeout(session.timeout);
            $("liveStatus").textContent = "Reconnecting to Haru…";
            session.timeout = setTimeout(() => {
              if (live !== session) return;
              hangup();
              if (opts.overlay) { showCaller(character, false, opts.realistic); if (!opts.realistic) $("overlayLive").append($("livePanel")); }
              startLive(character, incoming, opts, true);
            }, 1200);
            return;
          }
          hangup(/max_seconds|frames of its max_seconds/i.test(text) ? "Ten-minute limit reached. Call again to keep talking." : text);
        } else if (msg.type === "end") {
          const used = session.startedAt ? (Date.now() - session.startedAt) / 1000 : 0;
          session.ready = false;
          session.finishing = true;
          session.timeout = setTimeout(() => { if (session === live) hangup(used >= CALL_SECONDS - 3 ?
            "Ten-minute limit reached. Call again to keep talking." : "Call ended."); }, Math.max(0, next - ctx.currentTime) * 1000);
        }
        return;
      }
      const raw = new Int16Array(e.data);
      const buffer = ctx.createBuffer(1, raw.length, rate);
      const out = buffer.getChannelData(0);
      for (let i = 0; i < out.length; i++) out[i] = raw[i] / 32768;
      const player = ctx.createBufferSource();
      player.buffer = buffer; player.connect(gate);
      // Refill a small jitter buffer only on startup or underrun.
      if (next < ctx.currentTime + .005) next = ctx.currentTime + .080;
      player.start(next); next += buffer.duration;
      let level = 0;
      for (let i = 0; i < raw.length; i += 8) level += (raw[i] / 32768) ** 2;
      // Any audible sound from Haru (even quiet speech) counts, plus half a second for room echo.
      if (Math.sqrt(level / Math.ceil(raw.length / 8)) > .002) session.haruLoudUntil = next + .5;
      session.received += buffer.duration;
    };
    socket.onclose = socket.onerror = () => { if (session === live && !session.finishing) hangup("The call dropped. Check the PC is awake and Haru is running."); };
  } catch (error) {
    if (session === live) hangup(error.name === "NotFoundError" ? "No microphone found. Check the input device and call again." :
      /denied|permission/i.test(error.message) ? "Microphone permission was refused." : error.message);
  }
}
$("liveBtn").onclick = () => startLive();
function resetQuestion(s) {
  clearTimeout(s.questionTimer);
  s.questionRequest?.abort();
  s.questionRequest = null;
  if (s.questionMode) window.speechSynthesis?.cancel();
  s.questionMode = "";
  s.questionChunks = [];
  s.clearAnswer = "";
  s.voiceGain.gain.value = 1;
  $("clearAsk").textContent = "Record a clear question";
  $("clearAsk").disabled = !s.ready;
  $("clearRead").hidden = $("clearReadNote").hidden = $("clearResume").hidden = true;
  $("clearResult").textContent = "";
}
$("clearResume").onclick = () => { if (live) resetQuestion(live); };
/* "Read aloud" is the phone's own speechSynthesis voice, NOT Haru's voice.
   A local text-to-speech path would need a gateway endpoint first: speech.cpp can speak arbitrary text with
   `speech tts qwen3-tts-0.6b --voice ryan -o out.wav "text"`, and `speech serve`
   answers OpenAI-compatible POST /v1/audio/speech. Note the voice would be a
   Qwen3-TTS packaged speaker (Ryan/Aiden for English), not Haru's own voice —
   Haru-4B is a different model, so do not label it "Haru's voice" until a
   voice-clone step is verified. Until then, never call an endpoint that does
   not exist. */
$("clearRead").onclick = () => {
  if (!live?.clearAnswer || !window.speechSynthesis) return;
  window.speechSynthesis.cancel();
  const line = new SpeechSynthesisUtterance(live.clearAnswer);
  line.lang = "en-GB"; window.speechSynthesis.speak(line);
};
$("clearAsk").onclick = async () => {
  const s = live;
  if (!s?.ready || s.interview) return;
  if (s.questionMode !== "record") {
    if (!s.stream.getAudioTracks()[0].enabled) return toast("Unmute to record your question.");
    resetQuestion(s);
    s.questionMode = "record";
    s.voiceGain.gain.value = 0;
    $("clearResume").hidden = false;
    $("clearAsk").textContent = "Send question";
    $("clearResult").textContent = "Recording your question…";
    s.questionTimer = setTimeout(() => { if (live === s && s.questionMode === "record") $("clearAsk").click(); }, 20000);
    return;
  }
  clearTimeout(s.questionTimer);
  s.questionMode = "answer";
  const controller = s.questionRequest = new AbortController();
  const current = () => live === s && s.questionRequest === controller;
  $("clearAsk").disabled = true;
  $("clearResult").textContent = "Transcribing on your PC…";
  try {
    const response = await fetch("/api/question-audio?rate=" + s.ctx.sampleRate, {
      method:"POST", body:new Blob(s.questionChunks,{type:"application/octet-stream"}), signal:controller.signal
    });
    s.questionChunks = [];
    if (!response.ok) throw Error((await response.text()).slice(0,180));
    const {text} = await response.json();
    if (!current()) return;
    $("clearResult").textContent = "You: " + text + "\n\nGetting an answer…";
    const {reply} = await post("chat", {mode:"chat", persona:"Your name is " + s.name +
      ". Answer the question directly in two short sentences.", messages:[{role:"user",content:text}]});
    if (!current()) return;
    s.clearAnswer = reply;
    $("clearResult").textContent = "You: " + text + "\n\n" + s.name + ": " + reply;
    $("clearRead").hidden = $("clearReadNote").hidden = !window.speechSynthesis;
    if (state.sound && window.speechSynthesis) $("clearRead").click();
  } catch (error) { if (current()) $("clearResult").textContent = error.message; }
  finally {
    if (current()) { $("clearAsk").disabled = false; $("clearAsk").textContent = "Record another question"; }
  }
};
$("liveEnd").onclick = () => {
  const s = live;
  if (!s?.ready || !s.transcript || s.socket.readyState !== WebSocket.OPEN) return hangup("Call ended.");
  s.endingInterview = true;
  s.ready = false;
  clearInterval(s.clock);
  s.stream.getTracks().forEach(t => t.stop());
  s.voiceGain.gain.value = 0;
  $("liveStatus").textContent = "Microphone off · finishing your transcript…";
  s.socket.send(JSON.stringify({type:"finish_transcript"}));
  s.timeout = setTimeout(() => {
    if (live === s) { s.transcriptWarning = "The last answer may be incomplete."; hangup("Interview ended."); }
  }, 15000);
};
function toggleMute() {
  const track = live?.stream?.getAudioTracks()[0];
  if (!track) return;
  track.enabled = !track.enabled;
  $("liveMute").textContent = track.enabled ? "Mute mic" : "Unmute mic";
  document.querySelector('#phoneControls [data-pc="mute"]')?.setAttribute("aria-pressed", String(!track.enabled));
}
$("liveMute").onclick = toggleMute;
// The phone screen's other buttons only light up, like a real call screen's would.
$("phoneControls").onclick = e => {
  const b = e.target.closest(".pc");
  if (!b) return;
  if (b.dataset.pc === "mute") toggleMute();
  else b.setAttribute("aria-pressed", String(b.getAttribute("aria-pressed") !== "true"));
};
$("phoneEnd").onclick = () => hangup();
/* Background-noise gate for calls: RMS of the mic chunk (0..1) below which Haru gets silence. */
const MIC_GATES = {off:0, light:.008, normal:.015, strong:.03};
const ECHO_LEVEL = .08;  // while Haru talks on the speaker, the mic must beat this to get through
const GATE_ABOVE_ROOM = 3;  // a voice must be this many times the room's measured level
/* Call settings (Call tab): echo guard plus speech.cpp's per-call Haru options. */
const CALL_DEFAULTS = {echoGuard:"normal", haruBackchannel:"low", haruPace:"0", haruStyle:"0.7", haruGender:""};
function callSetting(key) { return identity.call?.[key] ?? CALL_DEFAULTS[key]; }
for (const key of Object.keys(CALL_DEFAULTS)) {
  $(key).value = callSetting(key);
  $(key).onchange = () => {
    identity.call = {...identity.call, [key]: $(key).value};
    localStorage.setItem("haru.identity", JSON.stringify(identity));
  };
}
$("micGate").value = MIC_GATES[identity.micGate] === undefined ? "normal" : identity.micGate;
$("micGate").onchange = () => {
  identity.micGate = $("micGate").value;
  localStorage.setItem("haru.identity", JSON.stringify(identity));
};

/* ---------- Interview rehearsal (stages 3 and 4) ---------- */
$("jobBrief").value = readSaved("haru.jobBrief", "");
$("jobBrief").oninput = () => localStorage.setItem("haru.jobBrief", JSON.stringify($("jobBrief").value));
$("transcribeOpt").checked = readSaved("haru.transcribeOpt", false) === true;
$("transcribeOpt").onchange = () => localStorage.setItem("haru.transcribeOpt", JSON.stringify($("transcribeOpt").checked));

function addTurn(session, who, text, streaming) {
  const last = session.turns[session.turns.length - 1];
  if (streaming && last && last.who === who) last.text += text;
  else session.turns.push({who, text: String(text)});
  renderTurns(session.turns, session.name);
}
function renderTurns(turns, speaker) {
  const box = $("interviewTurns");
  box.replaceChildren();
  if (!turns.length) {
    const empty = document.createElement("div");
    empty.className = "note";
    empty.textContent = "No interview turns yet — start an interview and the questions and your answers will appear here.";
    box.append(empty);
    return;
  }
  for (const t of turns) {
    const p = document.createElement("p");
    p.className = t.who === "you" ? "you" : "interviewer";
    const b = document.createElement("b"); b.textContent = (t.who === "you" ? identity.owner || "You" : speaker) + ": ";
    p.append(b, t.text.trim());
    box.append(p);
  }
  box.scrollTop = box.scrollHeight;
}
let lastInterview = null;
function showInterviewLog(session) {
  lastInterview = {characterId:session.characterId, name:session.name, brief:session.brief, turns: session.turns.map(t => ({...t, text: t.text.trim()})).filter(t => t.text), transcript: session.transcript};
  const answers = lastInterview.turns.filter(t => t.who === "you").length;
  $("interviewLog").hidden = false;
  $("debriefOut").hidden = true;
  renderTurns(lastInterview.turns, lastInterview.name);
  $("debriefBtn").disabled = !answers;
  $("debriefBtn").textContent = "Get written feedback";
  $("saveDebrief").disabled = false;
  $("interviewNote").textContent = !session.transcript
    ? "Your answers were not written down, so there is nothing to give feedback on. Tick 'Write down my answers' next time."
    : answers ? answers + " answer" + (answers > 1 ? "s" : "") + " written down. Nothing is saved unless you press Save."
    : "No answers were picked up. Speak a little louder or longer, then try again.";
  if (session.transcriptWarning) $("interviewNote").textContent += " " + session.transcriptWarning;
}
$("interviewBtn").onclick = () => {
  const host = interviewer();
  const brief = $("jobBrief").value.trim().slice(0, 1500);
  const transcript = $("transcribeOpt").checked;
  showView("call");
  startLive(host, false, {
    interview: true, transcript,
    persona: brief ? "The role you are interviewing for: " + brief.slice(0, 500) : "",
    situation: "You are interviewing the caller for a job" + (brief ? ": " + brief.slice(0, 300) : "") +
      ". Greet them, then ask one interview question at a time and wait for their full answer before the next.",
  });
};
$("debriefBtn").onclick = async () => {
  if (!lastInterview) return;
  const interview = lastInterview;
  const button = $("debriefBtn");
  button.disabled = true; button.textContent = lastInterview.name + " is writing feedback…";
  try {
    // The gateway now reads the interviewer field (server.py debrief), so
    // turns are sent as recorded — the interviewer's real id, not "max".
    // Old "max" turns still count, for saved interviews from earlier versions.
    const {debrief} = await post("debrief", {brief: interview.brief,
      interviewer: {id: interview.characterId, name: interview.name},
      turns: interview.turns});
    if (lastInterview !== interview) return;
    $("debriefText").textContent = debrief;
    $("debriefOut").hidden = false;
  } catch (error) { toast(error.message); }
  finally { if (lastInterview === interview) { button.disabled = false; button.textContent = "Get written feedback"; } }
};
$("saveDebrief").onclick = () => {
  const text = $("debriefText").textContent.trim();
  if (!text || !lastInterview || $("saveDebrief").disabled) return;
  const key = ["work", lastInterview.characterId, ""].join("/");
  const items = threads[key] ||= [];
  items.push({role:"assistant", content:"Interview feedback" + (lastInterview.brief ? " (" + lastInterview.brief.slice(0, 80) + ")" : "") + ":\n" + text});
  localStorage.setItem("haru.threads", JSON.stringify(threads));
  $("saveDebrief").disabled = true;
  toast("Feedback saved to Work under " + lastInterview.name + ".");
};
$("discardInterview").onclick = () => {
  lastInterview = null;
  $("interviewTurns").replaceChildren();
  $("debriefText").textContent = "";
  $("interviewLog").hidden = true;
  toast("Interview discarded. Nothing was kept.");
};

function leave() { hangup(); }
window.addEventListener("pagehide", leave);
document.addEventListener("visibilitychange", () => { if (document.hidden) leave(); });
// Leaving the Call tab ends the call (its controls would be hidden). The privacy veil does not:
// it only covers the screen, so a call keeps going behind it.
document.querySelectorAll(".tabbar button").forEach(b => b.addEventListener("click", () => hangup()));
// Keep the "Call now" line in step with the chosen character.
const _showView = showView;
showView = function (name) { _showView(name); document.body.dataset.view = name;
  $("pageName").textContent = {call:"Calls",fun:"Activities",people:"Settings"}[name] || "";
  syncFilm();
  if (name === "call") renderLiveWho(); drawAgent(); };
document.addEventListener("visibilitychange", drawAgent);
new MutationObserver(drawAgent).observe($("veil"),{attributes:true,attributeFilter:["class"]});
renderBar(); renderChars(); syncCallerSel(); setStyle("ios"); refreshChips(); renderDial(); restoreChat(); refreshIdentity();
post("warm", {}).catch(() => {});

/* ---------- PWA: installable app shell (shell only, never API/audio) ---------- */
if ("serviceWorker" in navigator) {
  navigator.serviceWorker.register("/sw.js").catch(() => {});
}

/* ---------- Backup & restore (local file only, per docs/BACKUP.md) ---------- */
const BACKUP_KEYS = ["haru.characters", "haru.identity", "haru.threads", "haru.brief", "haru.jobBrief", "haru.transcribeOpt", "haru.sound"];
function backupData() {
  const data = {format: "haku-chat-backup", formatVersion: 1, exportedAt: new Date().toISOString(), app: identity.app};
  for (const k of BACKUP_KEYS) data[k] = readSaved(k, null);
  return data;
}
$("exportBtn").onclick = () => {
  const blob = new Blob([JSON.stringify(backupData(), null, 2)], {type: "application/json"});
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "haku-chat-backup-" + new Date().toISOString().slice(0, 10) + ".json";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 5000);
  $("backupStatus").textContent = "Backup downloaded. Keep it somewhere private — it holds your chats and characters.";
};
$("importBtn").onclick = () => $("importFile").click();
$("importFile").onchange = async (e) => {
  const file = e.target.files[0];
  e.target.value = "";
  if (!file) return;
  const status = $("backupStatus");
  let data;
  try { data = JSON.parse(await file.text()); }
  catch { status.textContent = "That file is not a Haku Chat backup — it could not be read as JSON."; return; }
  if (data.format !== "haku-chat-backup" || data.formatVersion !== 1 || !data["haru.characters"]) {
    status.textContent = "That file is not a Haku Chat backup (wrong format or version). Nothing was changed.";
    return;
  }
  // Rollback snapshot first: if the import turns out wrong, the old data is
  // still in localStorage under haru.backup.beforeImport.
  const snapshot = {};
  for (const k of BACKUP_KEYS) snapshot[k] = localStorage.getItem(k);
  localStorage.setItem("haru.backup.beforeImport", JSON.stringify(snapshot));
  for (const k of BACKUP_KEYS) {
    if (data[k] === undefined || data[k] === null) localStorage.removeItem(k);
    else localStorage.setItem(k, JSON.stringify(data[k]));
  }
  status.textContent = "Backup restored. Reloading with your characters and chats…";
  setTimeout(() => location.reload(), 800);
};

/* ---------- Engine health checklist (GET /api/health, per docs/SETUP-CHECKLIST.md) ---------- */
$("healthBtn").onclick = async () => {
  const list = $("healthList");
  list.replaceChildren();
  const note = document.createElement("p");
  note.className = "note";
  note.textContent = "Checking the engines…";
  list.append(note);
  let health;
  try {
    const r = await fetch("/api/health", {cache: "no-store"});
    health = await r.json();
  } catch {
    note.textContent = "The gateway did not answer. Is the app running on the PC? (Older gateways have no /api/health yet — update to this version.)";
    return;
  }
  list.replaceChildren();
  const rows = [
    ["Gateway", health.gateway, "The app server on your PC."],
    ["Text chat (Ollama)", health.ollama, health.detail?.ollama || ""],
    ["Voice calls (Haru)", health.haru, health.detail?.haru || ""],
    ["Transcription (Whisper)", health.whisper, health.detail?.whisper || ""],
  ];
  for (const [label, state, detail] of rows) {
    const p = document.createElement("p");
    p.className = "note";
    p.textContent = (state === "ok" || state === "ready" ? "● " : state === "not-loaded" ? "○ " : "✕ ") + label + ": " + state + (detail ? " — " + detail : "");
    list.append(p);
  }
  const meta = document.createElement("p");
  meta.className = "note";
  meta.textContent = "Text model: " + (health.textModel || "?") + " · Voice model: " + (health.voiceModel || "?") + " · Gateway up " + Math.round(health.uptimeSeconds || 0) + "s.";
  list.append(meta);
};

/* Local add-on: if the PC has one (HARU_ADDONS_DIR, never in this repo), load its script. */
fetch("/api/addons").then(r => r.ok ? r.json() : {}).then(({scripts = []}) => {
  for (const src of scripts) document.body.append(Object.assign(document.createElement("script"), {src}));
}).catch(() => {});
