"use strict";
const companion = $("companion");
const reducedMotion = matchMedia("(prefers-reduced-motion: reduce)");
let utterance = null;
let agentMode = "";
function setAgentSize(expanded) {
  companion.classList.toggle("expanded", expanded);
  $("agentSize").setAttribute("aria-expanded", String(expanded));
  $("agentSize").setAttribute("aria-label", expanded ? "Shrink mascot" : "Expand mascot");
  $("agentSize").textContent = expanded ? "↙" : "⤢";
}
$("agentSize").onclick = () => {
  const expanded = !companion.classList.contains("expanded");
  setAgentSize(expanded);
  localStorage.setItem("haru.agentExpanded", JSON.stringify(expanded));
};
setAgentSize(localStorage.getItem("haru.agentExpanded") === "true");
function drawAgent() {
  const inCall = !!live;
  const visible = !document.hidden && !$("veil").classList.contains("on") &&
    (inCall || $("view-chat").classList.contains("on"));
  const mode = !visible ? "hidden" : inCall ? "call" : utterance ? "read" :
    pending.has(threadKey()) ? "think" : "idle";
  if (mode === agentMode) return;
  agentMode = mode;
  const parent = inCall ? $("livePanel") : $("view-chat");
  if (companion.parentElement !== parent) parent.prepend(companion);
  $("agentState").textContent = {idle:"Ready to chat",think:"Preparing a reply…",read:"Reading aloud",call:"Listening",hidden:""}[mode];
  // Reading aloud animates the mouth on a loop; in a call it follows Haru's real voice (animateCall).
  $("mouthPose").classList.toggle("reading", mode === "read");
  $("mouthPose").style.backgroundPositionX = "";
  $("mouthPose").hidden = !["call","read"].includes(mode) || reducedMotion.matches;
}
function trackReadAloud(u) {
  u.onstart = u.onresume = () => { utterance = u; drawAgent(); };
  u.onpause = u.onend = u.onerror = () => {
    if (utterance === u) { utterance = null; drawAgent(); }
  };
}
// Sample the signal after the playout scheduler, so pauses and network buffering also pause the mouth.
function animateCall(session) {
  const signal = session.ctx.createAnalyser();
  signal.fftSize = 1024;
  signal.connect(session.ctx.destination);
  const samples = new Float32Array(signal.fftSize);
  let envelope = 0;
  function tick() {
    if (live !== session) return;
    signal.getFloatTimeDomainData(samples);
    let energy = 0;
    for (const value of samples) energy += value * value;
    envelope = Math.max(Math.sqrt(energy / samples.length), envelope * .72);
    const pose = envelope < .009 ? 0 : envelope < .035 ? 1 : envelope < .09 ? 2 : 3;
    $("mouthPose").style.backgroundPositionX = (pose * 100 / 3) + "%";
    const label = pose ? "Speaking" : "Listening";
    if ($("agentState").textContent !== label) $("agentState").textContent = label;
    session.animation = requestAnimationFrame(tick);
  }
  tick();
  return signal;
}
reducedMotion.addEventListener("change", () => { agentMode = ""; drawAgent(); });
