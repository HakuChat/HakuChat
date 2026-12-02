"use strict";

const faces = ["sun", "petal", "square", "drop", "moon", "bloom", "arch", "diamond"];
const palette = ["#df9b69", "#edaaa9", "#8baacf", "#ac9ac6", "#9ab9a1", "#d6b96d", "#a5b9bc", "#c5a0ad"];
const defaultIds = ["alex", "emma", "liam", "sofia", "noah", "grace", "max", "olivia"];
function characterBadge(node, c) {
  let index = defaultIds.indexOf(c.id);
  if (index < 0) index = Array.from(c.id).reduce((hash, ch) => (hash + ch.codePointAt(0)) % faces.length, 0);
  const face = document.createElement("i");
  face.className = "face face-" + faces[index];
  face.setAttribute("aria-hidden", "true");
  const color = c.color === COLORS[[1,0,2,4,6,3,7,5][index]] ? palette[index] : c.color || palette[index];
  node.style.setProperty("--face-color", color);
  node.replaceChildren(face);
}
function starterIcon(index) {
  const icon = document.createElement("span");
  icon.className = "starter-icon motif-" + (index % 3);
  icon.setAttribute("aria-hidden", "true");
  return icon;
}
function renderRoster() {
  const rows = characters.map(c => {
    const row = document.createElement("button");
    row.className = "roster-row";
    row.setAttribute("aria-current", String(c.id === state.activeId));
    const badge = document.createElement("span");
    badge.className = "avatar";
    characterBadge(badge, c);
    const body = document.createElement("span");
    const name = document.createElement("b");
    name.textContent = c.name;
    const role = document.createElement("small");
    role.textContent = c.role.split("—")[0].trim();
    body.append(name, role);
    row.append(badge, body);
    row.onclick = () => { if (live) hangup(); setActive(c.id, false); };
    return row;
  });
  $("roster").replaceChildren(...rows);
}
function setWelcome(visible) {
  const welcome = $("welcome");
  welcome.hidden = !visible;
  $("messages").hidden = visible;
  const parent = visible ? $("welcomePrompts") : $("quickReplies");
  if ($("chips").parentNode !== parent) parent.append($("chips"));
  if (visible) {
    $("welcomeTitle").textContent = state.mode === "work" ? "What are we working on?" : active().greet;
    $("greetingAuthor").textContent = active().name + " · " + active().role.split("—")[0].trim();
  }
  drawAgent();
  syncFilm();
}
const film = $("mascotFilm");
let filmUnavailable = false;
const motionPreference = matchMedia("(prefers-reduced-motion: reduce)");
const palettePreference = matchMedia("(prefers-color-scheme: dark)");

function syncFilm() {
  const allowed = identity.motion === undefined ? !motionPreference.matches : identity.motion;
  const visible = !$("welcome").hidden && $("view-chat").classList.contains("on") &&
    !document.hidden && !$("veil").classList.contains("on") && !$("callOverlay").classList.contains("on");
  const play = allowed && visible && navigator.onLine && !filmUnavailable;
  if (play && !film.hasAttribute("src")) film.src = "/media/haku-wave.mp4";
  if (play && film.paused) film.play().catch(() => {});
  if (!play && !film.paused) film.pause();
  const toggle = $("motionToggle");
  toggle.hidden = !navigator.onLine || filmUnavailable;
  toggle.dataset.playing = String(play && !film.paused);
  toggle.setAttribute("aria-label", play && !film.paused ? "Pause mascot animation" : "Play mascot animation");
  toggle.title = toggle.getAttribute("aria-label");
}
$("motionToggle").onclick = () => {
  identity.motion = film.paused;
  localStorage.setItem("haru.identity", JSON.stringify(identity));
  syncFilm();
};
film.addEventListener("playing", syncFilm);
film.addEventListener("error", () => {
  filmUnavailable = true;
  $("motionToggle").hidden = true;
  film.removeAttribute("src");
  film.load();
});
motionPreference.addEventListener("change", syncFilm);
document.addEventListener("visibilitychange", syncFilm);
window.addEventListener("offline", syncFilm);
window.addEventListener("online", () => { filmUnavailable = false; syncFilm(); });
new MutationObserver(syncFilm).observe($("veil"), {attributes:true, attributeFilter:["class"]});
new MutationObserver(syncFilm).observe($("callOverlay"), {attributes:true, attributeFilter:["class"]});

function applyAppearance() {
  const mode = identity.appearance || "light";
  $("appearance").value = mode;
  const dark = mode === "dark" || (mode === "system" && palettePreference.matches);
  document.documentElement.dataset.theme = dark ? "dark" : "light";
  document.querySelector('meta[name="theme-color"]').content = dark ? "#1b1d1a" : "#faf9f6";
}
$("appearance").onchange = () => {
  identity.appearance = $("appearance").value;
  localStorage.setItem("haru.identity", JSON.stringify(identity));
  applyAppearance();
};
palettePreference.addEventListener("change", applyAppearance);

$("callShortcut").onclick = () => startOutgoing(active());
$("addCharacter").onclick = () => { showView("people"); openEditor(null); };
$("openProfile").onclick = () => {
  const c = active();
  characterBadge($("profileAvatar"), c);
  $("profileName").textContent = c.name;
  $("profileRole").textContent = c.role;
  $("profileTrait").textContent = c.trait;
  $("profileDialog").showModal();
  drawAgent();
};
$("profileDialog").addEventListener("close", () => drawAgent());
$("editProfile").onclick = () => {
  $("profileDialog").close(); showView("people"); openEditor(state.activeId);
};
const mobileLayout = matchMedia("(max-width: 749px)");
function searchButton() { return mobileLayout.matches ? $("mobileSearch") : $("openConversations"); }
$("mobileSearch").onclick = () => $("openConversations").click();
if (/Mac|iPhone|iPad/.test(navigator.platform)) $("searchKey").textContent = "⌘ K";
document.addEventListener("keydown", event => {
  if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k" && !document.querySelector("dialog[open], .overlay.on")) {
    event.preventDefault();
    searchButton().click();
  }
});
