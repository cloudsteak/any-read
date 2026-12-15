// Any-Read web client. Plain ES module, no build step.
// Auth: Google Identity Services gives an ID token; every API call sends it as a bearer token.

const cfg = window.APP_CONFIG || {};
const $ = (id) => document.getElementById(id);
const TOKEN_KEY = "any-read.token";

let token = sessionStorage.getItem(TOKEN_KEY) || "";
let docs = [];
let current = null; // { doc, index, objectUrl }
let prefetch = null; // { docId, index, promise }
let lastSaved = "";
let saveTimer = null;
let loaded = false;
let pauseTimer = null;

// ---------- helpers ----------

function setStatus(message = "", isError = false) {
  const el = $("status");
  el.textContent = message;
  el.classList.toggle("error", isError);
}

function tokenExpiry(jwt) {
  try {
    const payload = JSON.parse(atob(jwt.split(".")[1].replace(/-/g, "+").replace(/_/g, "/")));
    return payload.exp * 1000;
  } catch {
    return 0;
  }
}

function tokenName(jwt) {
  try {
    const payload = JSON.parse(atob(jwt.split(".")[1].replace(/-/g, "+").replace(/_/g, "/")));
    return payload.name || payload.email || "";
  } catch {
    return "";
  }
}

class AuthRequired extends Error {}

function showView(signedIn) {
  $("signed-out").hidden = signedIn;
  $("app").hidden = !signedIn;
  $("user").hidden = !signedIn;
  if (signedIn) $("user-name").textContent = tokenName(token);
}

function requireSignIn(message = "Jelentkezz be a folytatáshoz.") {
  token = "";
  sessionStorage.removeItem(TOKEN_KEY);
  showView(false);
  setStatus(message);
  window.google?.accounts?.id?.prompt();
}

async function api(path, { method = "GET", json, form, raw = false, keepalive = false } = {}) {
  if (!token || tokenExpiry(token) < Date.now() + 30_000) {
    requireSignIn("A munkamenet lejárt, jelentkezz be újra.");
    throw new AuthRequired();
  }
  const headers = { Authorization: `Bearer ${token}` };
  if (json !== undefined) headers["Content-Type"] = "application/json";
  const res = await fetch(cfg.apiBaseUrl + path, {
    method,
    headers,
    body: form ?? (json !== undefined ? JSON.stringify(json) : undefined),
    keepalive,
  });
  if (res.status === 401) {
    requireSignIn("A munkamenet lejárt, jelentkezz be újra.");
    throw new AuthRequired();
  }
  if (!res.ok) {
    let detail = `Hiba (${res.status})`;
    try {
      const body = await res.json();
      if (typeof body.detail === "string") detail = body.detail;
    } catch {}
    throw new Error(detail);
  }
  if (raw) return res;
  return res.status === 204 ? null : res.json();
}

// ---------- sign-in ----------

function waitForGoogle() {
  return new Promise((resolve, reject) => {
    const started = Date.now();
    const timer = setInterval(() => {
      if (window.google?.accounts?.id) {
        clearInterval(timer);
        resolve();
      } else if (Date.now() - started > 15_000) {
        clearInterval(timer);
        reject(new Error("A Google bejelentkezés nem töltődött be."));
      }
    }, 100);
  });
}

async function onCredential(response) {
  token = response.credential;
  sessionStorage.setItem(TOKEN_KEY, token);
  setStatus("");
  showView(true);
  await refresh();
}

async function initSignIn() {
  if (!cfg.googleClientId) {
    showView(false);
    setStatus("A bejelentkezés nincs beállítva (GOOGLE_CLIENT_ID).", true);
    return;
  }
  await waitForGoogle();
  google.accounts.id.initialize({
    client_id: cfg.googleClientId,
    callback: onCredential,
    auto_select: true,
    cancel_on_tap_outside: false,
  });
  google.accounts.id.renderButton($("signin-button"), { theme: "outline", size: "large", locale: "hu" });
  if (token && tokenExpiry(token) > Date.now() + 30_000) {
    showView(true);
    await refresh();
  } else {
    requireSignIn("");
  }
}

$("sign-out").addEventListener("click", () => {
  saveProgress();
  google.accounts.id.disableAutoSelect();
  stopPlayback();
  requireSignIn("Kijelentkeztél.");
  loaded = false;
});

// ---------- library ----------

async function refresh() {
  try {
    const [list, me] = await Promise.all([api("/v1/documents"), api("/v1/me")]);
    docs = list;
    renderLibrary();
    if (!loaded) await loadGlossary();
    const pct = Math.round((me.usage.chars_today / me.usage.daily_char_limit) * 100);
    $("usage").textContent = `Mai felolvasási keret: ${pct}% felhasználva.`;
    if (!loaded) {
      loaded = true;
      // Resume where the last session stopped. The browser needs a click before it plays sound.
      const last = docs.find((d) => d.progress.updated);
      if (last) await openDocument(last, { autoplay: false, resumeMessage: true });
    }
  } catch (err) {
    if (!(err instanceof AuthRequired)) setStatus(err.message, true);
  }
}

function renderLibrary() {
  const list = $("library");
  list.replaceChildren();
  $("empty").hidden = docs.length > 0;
  for (const doc of docs) {
    const li = document.createElement("li");
    if (current?.doc.id === doc.id) li.classList.add("current");

    const open = document.createElement("button");
    open.type = "button";
    open.textContent = doc.title;
    open.addEventListener("click", () => openDocument(doc, { autoplay: true }));

    const meta = document.createElement("span");
    meta.className = "meta";
    const percent = Math.round(((doc.progress.chunk + (doc.progress.updated ? 1 : 0)) / doc.chunk_count) * 100);
    meta.textContent = `${doc.language === "hu" ? "magyar" : "angol"} · ${doc.chunk_count} rész · ${doc.progress.updated ? percent + "%" : "új"}`;

    const del = document.createElement("button");
    del.type = "button";
    del.className = "link";
    del.textContent = "Törlés";
    del.addEventListener("click", () => removeDocument(doc));

    const left = document.createElement("span");
    left.append(open, " ", meta);
    li.append(left, del);
    list.append(li);
  }
}

async function removeDocument(doc) {
  if (!confirm(`Törlöd ezt: „${doc.title}”?`)) return;
  try {
    if (current?.doc.id === doc.id) stopPlayback();
    await api(`/v1/documents/${doc.id}`, { method: "DELETE" });
    await refresh();
  } catch (err) {
    if (!(err instanceof AuthRequired)) setStatus(err.message, true);
  }
}

$("upload-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const file = $("file").files[0];
  if (!file) return;
  const form = new FormData();
  form.append("file", file);
  form.append("language", $("language").value);
  form.append("title", $("title").value);
  form.append("voice", $("upload-voice").value);
  $("upload-button").disabled = true;
  setStatus("Feldolgozás…");
  try {
    const doc = await api("/v1/documents", { method: "POST", form });
    $("upload-form").reset();
    setStatus("");
    await refresh();
    await openDocument(doc, { autoplay: false });
  } catch (err) {
    if (!(err instanceof AuthRequired)) setStatus(err.message, true);
  } finally {
    $("upload-button").disabled = false;
  }
});

// ---------- glossary ----------

function glossaryToText(entries) {
  return Object.entries(entries).map(([term, spoken]) => `${term} = ${spoken}`).join("\n");
}

function textToGlossary(text) {
  const entries = {};
  for (const line of text.split("\n")) {
    const at = line.indexOf("=");
    if (at < 1) continue;
    const term = line.slice(0, at).trim();
    const spoken = line.slice(at + 1).trim();
    if (term && spoken) entries[term] = spoken;
  }
  return entries;
}

async function loadGlossary() {
  try {
    $("glossary-text").value = glossaryToText((await api("/v1/glossary")).entries);
  } catch (err) {
    if (!(err instanceof AuthRequired)) setStatus(err.message, true);
  }
}

$("glossary-save").addEventListener("click", async () => {
  try {
    const saved = await api("/v1/glossary", { method: "PUT", json: { entries: textToGlossary($("glossary-text").value) } });
    $("glossary-text").value = glossaryToText(saved.entries);
    prefetch = null; // prefetched audio used the old pronunciation
    setStatus("Szótár mentve. A következő részeknél már az új kiejtést hallod.");
    if (current) await loadChunk(current.doc, current.index, audio.currentTime || 0, !audio.paused);
  } catch (err) {
    if (!(err instanceof AuthRequired)) setStatus(err.message, true);
  }
});

// ---------- player ----------

const audio = $("audio");

function stopPlayback() {
  audio.pause();
  audio.removeAttribute("src");
  if (current?.objectUrl) URL.revokeObjectURL(current.objectUrl);
  current = null;
  prefetch = null;
  clearInterval(saveTimer);
  clearTimeout(pauseTimer);
  $("player").hidden = true;
}

function fetchAudio(docId, index) {
  if (prefetch && prefetch.docId === docId && prefetch.index === index) return prefetch.promise;
  return api(`/v1/documents/${docId}/chunks/${index}/audio`, { raw: true }).then((res) => res.blob());
}

function prefetchNext(doc, index) {
  const next = index + 1;
  if (next >= doc.chunk_count) return;
  const promise = fetchAudio(doc.id, next);
  promise.catch(() => {}); // a failed prefetch is retried when the chunk is really needed
  prefetch = { docId: doc.id, index: next, promise };
}

async function openDocument(doc, { autoplay, resumeMessage = false }) {
  saveProgress();
  const resumeAt = doc.progress.updated ? doc.progress : { chunk: 0, position_s: 0 };
  await loadChunk(doc, resumeAt.chunk, resumeAt.position_s, autoplay);
  if (resumeMessage && current) {
    setStatus(`Folytatás: „${doc.title}”, ${resumeAt.chunk + 1}. rész. Nyomd meg a lejátszást.`);
  }
}

async function loadChunk(doc, index, position, autoplay) {
  setStatus("Betöltés…");
  audio.pause();
  try {
    const [chunk, blob] = await Promise.all([
      api(`/v1/documents/${doc.id}/chunks/${index}`),
      fetchAudio(doc.id, index),
    ]);
    if (current?.objectUrl) URL.revokeObjectURL(current.objectUrl);
    const objectUrl = URL.createObjectURL(blob);
    current = { doc, index, objectUrl, pauseMs: chunk.pause_ms || 0 };
    prefetch = prefetch && prefetch.index === index ? null : prefetch;

    $("player").hidden = false;
    $("player-title").textContent = doc.title;
    $("player-meta").textContent = `${index + 1}. rész / ${doc.chunk_count}`;
    $("chunk-text").textContent = chunk.text;
    $("chunk-text").lang = doc.language;
    $("chunk-text").classList.toggle("heading", chunk.kind === "heading");
    $("voice").value = doc.voice || "female";
    $("prev").disabled = index === 0;
    $("next").disabled = index + 1 >= doc.chunk_count;

    audio.src = objectUrl;
    audio.playbackRate = Number($("rate").value);
    audio.addEventListener("loadedmetadata", () => { if (position > 0 && position < audio.duration) audio.currentTime = position; }, { once: true });
    if (autoplay) await audio.play().catch(() => {});
    setStatus("");
    renderLibrary();
    prefetchNext(doc, index);
  } catch (err) {
    if (!(err instanceof AuthRequired)) setStatus(err.message, true);
  }
}

audio.addEventListener("ended", async () => {
  if (!current) return;
  const { doc, index } = current;
  if (index + 1 < doc.chunk_count) {
    await sendProgress(doc.id, index + 1, 0);
    doc.progress = { chunk: index + 1, position_s: 0, updated: new Date().toISOString() };
    // A short silence after headings and paragraphs gives the reading its rhythm.
    const wait = current.pauseMs / Number($("rate").value);
    await new Promise((resolve) => { pauseTimer = setTimeout(resolve, wait); });
    if (current?.doc.id !== doc.id || current.index !== index) return; // the user moved on meanwhile
    await loadChunk(doc, index + 1, 0, true);
  } else {
    setStatus("A dokumentum végére értél.");
  }
});

audio.addEventListener("play", () => {
  clearInterval(saveTimer);
  saveTimer = setInterval(saveProgress, 5000);
});
audio.addEventListener("pause", () => { clearInterval(saveTimer); saveProgress(); });
$("voice").addEventListener("change", async () => {
  if (!current) return;
  const { doc, index } = current;
  const position = audio.currentTime || 0;
  const wasPlaying = !audio.paused;
  try {
    const updated = await api(`/v1/documents/${doc.id}`, { method: "PATCH", json: { voice: $("voice").value } });
    doc.voice = updated.voice;
    prefetch = null; // the prefetched audio was in the old voice
    await loadChunk(doc, index, position, wasPlaying);
  } catch (err) {
    $("voice").value = doc.voice;
    if (!(err instanceof AuthRequired)) setStatus(err.message, true);
  }
});
$("rate").addEventListener("change", () => { audio.playbackRate = Number($("rate").value); });
$("prev").addEventListener("click", () => current && loadChunk(current.doc, current.index - 1, 0, !audio.paused));
$("next").addEventListener("click", () => current && loadChunk(current.doc, current.index + 1, 0, !audio.paused));

async function sendProgress(docId, chunk, positionS) {
  const key = `${docId}:${chunk}:${Math.floor(positionS)}`;
  if (key === lastSaved) return;
  lastSaved = key;
  try {
    await api(`/v1/documents/${docId}/progress`, {
      method: "PUT",
      json: { chunk, position_s: Math.round(positionS * 10) / 10 },
      keepalive: true,
    });
  } catch {
    lastSaved = "";
  }
}

function saveProgress() {
  if (!current || !token) return;
  const position = Number.isFinite(audio.currentTime) ? audio.currentTime : 0;
  current.doc.progress = { chunk: current.index, position_s: position, updated: new Date().toISOString() };
  return sendProgress(current.doc.id, current.index, position);
}

document.addEventListener("visibilitychange", () => { if (document.visibilityState === "hidden") saveProgress(); });
window.addEventListener("pagehide", saveProgress);

initSignIn().catch((err) => setStatus(err.message, true));
