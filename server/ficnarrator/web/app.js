const state = {
  voices: [],
  fics: [],
  voiceId: "",
  fic: null,
  chapterIndex: 0,
  jobId: "",
  recorder: null,
  chunks: [],
};

const $ = (id) => document.getElementById(id);

function toast(message) {
  const node = $("toast");
  node.hidden = false;
  node.textContent = message;
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => { node.hidden = true; }, 6000);
}

async function api(path, options = {}) {
  const response = await fetch(path, options);
  const text = await response.text();
  let data = null;
  try { data = text ? JSON.parse(text) : null; } catch { data = { detail: text }; }
  if (!response.ok) {
    const detail = data && data.detail;
    const message = typeof detail === "string" ? detail : (detail && detail.message) || text || response.statusText;
    throw new Error(message);
  }
  return data;
}

async function refreshStatus() {
  const health = await api("/api/health");
  const hosts = (health.listen_hosts && health.listen_hosts.length) ? health.listen_hosts.join(" and ") : "0.0.0.0";
  $("statusLine").textContent = `Listening on ${hosts}:${health.listen ? health.listen.split(":").pop() : "8787"} · ${health.model} on ${health.device}` + (health.model_ready ? "" : " · model loads on the first preview or chapter");
  await refreshLiveStatus();
}

async function refreshLiveStatus() {
  try {
    const live = await api("/api/live");
    $("liveStatus").textContent = live.summary || "PC status unavailable.";
    const setup = live.setup || {};
    $("liveRetry").hidden = !(setup.status === "error" || setup.stalled);
  } catch (error) {
    $("liveStatus").textContent = error.message;
  }
}

$("liveRetry").onclick = async () => {
  try {
    await api("/api/setup/retry", { method: "POST" });
    $("liveRetry").hidden = true;
    await refreshLiveStatus();
  } catch (error) {
    $("liveStatus").textContent = error.message;
  }
};

setInterval(() => { refreshLiveStatus().catch(() => {}); }, 2000);

async function refreshVoices() {
  const data = await api("/api/voices");
  state.voices = data.voices;
  if (!state.voiceId && state.voices[0]) state.voiceId = state.voices[0].id;
  $("voiceList").innerHTML = "";
  state.voices.forEach((voice) => {
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = voice.name;
    button.className = voice.id === state.voiceId ? "card selected" : "card";
    button.onclick = () => { state.voiceId = voice.id; refreshVoices(); };
    $("voiceList").appendChild(button);
  });
}

async function refreshLibrary() {
  const data = await api("/api/fics");
  state.fics = data.fics;
  $("ficList").innerHTML = "";
  if (!state.fics.length) {
    $("ficList").textContent = "No fics yet.";
    return;
  }
  state.fics.forEach((fic) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "card";
    button.textContent = `${fic.title} · ${fic.author} · ${fic.chapter_count} chapters`;
    button.onclick = () => openFic(fic.id);
    $("ficList").appendChild(button);
  });
}

async function openFic(id) {
  const query = state.voiceId ? `?voice_id=${encodeURIComponent(state.voiceId)}` : "";
  const data = await api(`/api/fics/${id}${query}`);
  state.fic = data.fic;
  state.chapterIndex = 0;
  renderFic();
  await loadChapter();
}

function renderFic() {
  const fic = state.fic;
  if (!fic) return;
  $("ficTitle").textContent = fic.title;
  const works = fic.summary ? ` · ${fic.summary}` : "";
  $("ficMeta").textContent = `${fic.author} · ${fic.source}${works} · ${fic.chapter_count || (fic.chapters || []).length} chapters`;
  $("chapterList").innerHTML = "";
  fic.chapters.forEach((chapter) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = chapter.index === state.chapterIndex ? "card selected" : "card";
    const audio = chapter.audio_status && chapter.audio_status !== "none" ? ` · ${chapter.audio_status}` : "";
    button.textContent = `${chapter.index + 1}. ${chapter.title}${audio}`;
    button.onclick = async () => {
      state.chapterIndex = chapter.index;
      renderFic();
      await loadChapter();
    };
    $("chapterList").appendChild(button);
  });
}

async function loadChapter() {
  if (!state.fic) return;
  const chapter = await api(`/api/fics/${state.fic.id}/chapters/${state.chapterIndex}`);
  $("chapterText").innerHTML = "";
  chapter.chapter.paragraphs.forEach((paragraph) => {
    const p = document.createElement("p");
    p.textContent = paragraph;
    $("chapterText").appendChild(p);
  });
  if (state.voiceId) await refreshPlayback();
}

async function refreshPlayback() {
  if (!state.fic || !state.voiceId) return null;
  const playback = await api(`/api/fics/${state.fic.id}/chapters/${state.chapterIndex}/playback?voice_id=${state.voiceId}`);
  const ready = playback.chunks.filter((chunk) => chunk.status === "ready");
  $("jobMessage").textContent = playback.chunks_total
    ? `${playback.chunks_ready} of ${playback.chunks_total} parts ready`
    : "Not generated yet.";
  if (playback.chunks_total) $("jobProgress").value = playback.chunks_ready / playback.chunks_total;
  return { playback, ready };
}

async function pollJob(jobId) {
  state.jobId = jobId;
  while (state.jobId === jobId) {
    const data = await api(`/api/jobs/${jobId}`);
    const job = data.job;
    $("jobProgress").value = job.progress || 0;
    $("jobMessage").textContent = job.message || job.status;
    await refreshPlayback();
    if (job.status === "done" || job.status === "error") {
      if (job.status === "error") toast(job.error || "Generation failed.");
      if (state.fic) await openFic(state.fic.id);
      return;
    }
    await new Promise((resolve) => setTimeout(resolve, 1500));
  }
}

async function playReady() {
  const current = await refreshPlayback();
  if (!current || !current.ready.length) {
    toast("Generate the chapter first. Playback can start when the first part is ready.");
    return;
  }
  const player = $("player");
  let index = 0;
  const playNext = () => {
    if (index >= current.ready.length) return;
    const chunk = current.ready[index++];
    player.src = chunk.url;
    player.play();
    const paragraphs = $("chapterText").querySelectorAll("p");
    paragraphs.forEach((node, i) => node.classList.toggle("current", i >= chunk.paragraph_start && i <= chunk.paragraph_end));
  };
  player.onended = playNext;
  playNext();
}

async function uploadVoice(file) {
  const name = $("voiceName").value.trim();
  if (!name) { toast("Name the voice first."); return; }
  const body = new FormData();
  body.append("name", name);
  body.append("file", file, file.name || "clip.webm");
  toast("Saving voice…");
  const data = await api("/api/voices", { method: "POST", body });
  state.voiceId = data.voice.id;
  await refreshVoices();
  toast(`Saved ${data.voice.name}. Preview it before a long chapter.`);
}

async function refreshAo3Login() {
  try {
    const data = await api("/api/ao3");
    $("ao3User").value = data.username || "";
    $("ao3State").textContent = data.configured ? `Saved AO3 login for ${data.username}.` : "No AO3 login saved.";
  } catch (error) {
    $("ao3State").textContent = error.message;
  }
}

$("ao3Save").onclick = async () => {
  try {
    const data = await api("/api/ao3", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username: $("ao3User").value.trim(), password: $("ao3Password").value }),
    });
    $("ao3Password").value = "";
    $("ao3State").textContent = data.configured ? `Saved AO3 login for ${data.username}.` : "No AO3 login saved.";
  } catch (error) {
    $("ao3State").textContent = error.message;
  }
};

$("ao3Clear").onclick = async () => {
  try {
    await api("/api/ao3", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username: "", password: "" }),
    });
    $("ao3User").value = "";
    $("ao3Password").value = "";
    $("ao3State").textContent = "No AO3 login saved.";
  } catch (error) {
    $("ao3State").textContent = error.message;
  }
};

$("remoteToggle").onchange = async () => {
  try {
    const remote = await api("/api/desktop/remote", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ enabled: $("remoteToggle").checked }),
    });
    $("remoteAccess").textContent = remote.url ? `Remote access: ${remote.url}` : (remote.error || (remote.enabled ? "Remote access: starting…" : "Remote access is off."));
  } catch (error) {
    toast(error.message);
  }
};

$("fetchButton").onclick = async () => {
  try {
    const data = await api("/api/fics", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ url: $("linkInput").value.trim() }),
    });
    await refreshLibrary();
    await openFic(data.fic.id);
  } catch (error) { toast(error.message); }
};

$("pasteButton").onclick = async () => {
  try {
    const data = await api("/api/fics/text", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        title: $("pasteTitle").value.trim() || "Pasted fic",
        author: $("pasteAuthor").value.trim() || "Unknown",
        text: $("pasteText").value,
      }),
    });
    await refreshLibrary();
    await openFic(data.fic.id);
  } catch (error) { toast(error.message); }
};

$("importFile").onchange = async (event) => {
  const file = event.target.files[0];
  if (!file) return;
  const body = new FormData();
  body.append("file", file, file.name);
  try {
    const data = await api("/api/fics/import", { method: "POST", body });
    await refreshLibrary();
    await openFic(data.fic.id);
  } catch (error) { toast(error.message); }
};

$("voiceFile").onchange = async (event) => {
  const file = event.target.files[0];
  if (!file) return;
  try { await uploadVoice(file); } catch (error) { toast(error.message); }
};

$("recordButton").onclick = async () => {
  if (state.recorder && state.recorder.state === "recording") {
    state.recorder.stop();
    return;
  }
  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    const recorder = new MediaRecorder(stream);
    const parts = [];
    recorder.ondataavailable = (event) => { if (event.data.size) parts.push(event.data); };
    recorder.onstop = async () => {
      stream.getTracks().forEach((track) => track.stop());
      $("recordButton").textContent = "Record clip";
      $("recordState").textContent = "";
      const blob = new Blob(parts, { type: recorder.mimeType || "audio/webm" });
      try { await uploadVoice(new File([blob], "recording.webm", { type: blob.type })); }
      catch (error) { toast(error.message); }
    };
    state.recorder = recorder;
    recorder.start();
    $("recordButton").textContent = "Stop recording";
    $("recordState").textContent = "Recording. Stop after 10 to 30 seconds.";
  } catch (error) {
    toast("The browser could not open the microphone.");
  }
};

$("previewButton").onclick = async () => {
  if (!state.voiceId) { toast("Add a voice first."); return; }
  try {
    $("jobMessage").textContent = "Rendering a short preview…";
    let data = await api(`/api/voices/${state.voiceId}/preview`, { method: "POST" });
    if (!data.ready) {
      const jobId = data.job.id;
      while (true) {
        const job = (await api(`/api/jobs/${jobId}`)).job;
        $("jobMessage").textContent = job.message;
        if (job.status === "done") break;
        if (job.status === "error") throw new Error(job.error || "Preview failed.");
        await new Promise((resolve) => setTimeout(resolve, 1200));
      }
    }
    $("previewAudio").src = `/api/voices/${state.voiceId}/preview/audio`;
    await $("previewAudio").play();
  } catch (error) { toast(error.message); }
};

async function waitForJob(jobId) {
  while (true) {
    const job = (await api(`/api/jobs/${jobId}`)).job;
    $("jobProgress").value = job.progress || 0;
    $("jobMessage").textContent = job.message || job.status;
    if (job.status === "done" || job.status === "error") return job;
    await new Promise((resolve) => setTimeout(resolve, 1200));
  }
}

async function showApproval(reroll) {
  $("jobMessage").textContent = reroll ? "Trying another take of the opening…" : "Rendering the opening of this fic…";
  const started = await api(`/api/fics/${state.fic.id}/approval`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ voice_id: state.voiceId, reroll: Boolean(reroll) }),
  });
  if (started.approved) return started;
  if (started.job) {
    const job = await waitForJob(started.job.id);
    if (job.status === "error") throw new Error(job.error || "Preview failed.");
  }
  const ready = await api(`/api/fics/${state.fic.id}/approval?voice_id=${state.voiceId}`);
  if (!ready.ready) throw new Error("The opening preview is not ready yet.");
  $("jobMessage").textContent = "Does this sound good?";
  const fic = state.fic;
  const heading = fic ? `${fic.title}${fic.summary ? " · " + fic.summary : ""}` : "";
  $("approvalText").replaceChildren();
  if (heading) {
    const title = document.createElement("strong");
    title.textContent = heading;
    $("approvalText").appendChild(title);
    $("approvalText").appendChild(document.createElement("br"));
  }
  $("approvalText").appendChild(document.createTextNode(ready.text));
  $("approvalAudio").src = `${ready.audio_url}&t=${Date.now()}`;
  $("approvalDialog").showModal();
  $("approvalAudio").play().catch(() => {});
  return ready;
}

$("generateButton").onclick = async () => {
  if (!state.fic || !state.voiceId) { toast("Choose a fic and a voice."); return; }
  try {
    const current = await api(`/api/fics/${state.fic.id}/approval?voice_id=${state.voiceId}`);
    if (!current.approved) {
      await showApproval(false);
      return;
    }
    const data = await api(`/api/fics/${state.fic.id}/generate`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ voice_id: state.voiceId, chapter_index: state.chapterIndex }),
    });
    pollJob(data.job.id);
  } catch (error) { toast(error.message); }
};

$("approveButton").onclick = async () => {
  try {
    const data = await api(`/api/fics/${state.fic.id}/approval/approve`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ voice_id: state.voiceId, chapter_index: state.chapterIndex }),
    });
    $("approvalDialog").close();
    $("approvalAudio").pause();
    pollJob(data.job.id);
  } catch (error) { toast(error.message); }
};

$("rerollButton").onclick = async () => {
  try {
    $("approvalDialog").close();
    await showApproval(true);
  } catch (error) { toast(error.message); }
};

$("changeVoiceButton").onclick = () => {
  $("approvalDialog").close();
  $("approvalAudio").pause();
  toast("Choose another voice, then generate again.");
};

$("playButton").onclick = () => playReady().catch((error) => toast(error.message));

$("saveButton").onclick = async () => {
  if (!state.fic || !state.voiceId) { toast("Choose a fic and a voice."); return; }
  const url = `/api/fics/${state.fic.id}/chapters/${state.chapterIndex}/download?voice_id=${state.voiceId}&format=mp3`;
  const response = await fetch(url);
  if (!response.ok) {
    toast("Generate the chapter before saving an MP3.");
    return;
  }
  const blob = await response.blob();
  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  link.download = `${state.fic.title}-chapter-${state.chapterIndex + 1}.mp3`;
  link.click();
};

function renderConnection(report) {
  const lines = [report.summary || ""];
  for (const problem of report.problems || []) lines.push(problem);
  for (const fix of report.fixes || []) lines.push(fix);
  lines.push("Addresses the phone can try:");
  for (const item of report.candidates || []) {
    const mark = item.reachable ? "answers" : "no answer";
    lines.push(`${item.kind}: ${item.url} (${item.name}, ${mark})`);
  }
  const text = lines.filter(Boolean).join("\n");
  $("connectionReport").hidden = false;
  $("connectionReport").textContent = text;
  $("mainConnectionReport").hidden = false;
  $("mainConnectionReport").textContent = text;
}

function fillPairing(info) {
  const details = `Port: ${info.port}\nToken: ${info.token}\n` + (info.urls || []).map((url) => `Address: ${url}`).join("\n");
  const candidates = info.candidates || [];
  const candidateText = candidates.length
    ? "All addresses: " + candidates.map((item) => `${item.kind} ${item.url}`).join(" · ")
    : "No local network address was found.";
  $("pairQr").src = `${info.qr_url}?t=${Date.now()}`;
  $("pairDetails").textContent = details;
  $("pairCandidates").textContent = candidateText;
  $("mainPairQr").src = `${info.qr_url}?t=${Date.now()}`;
  $("mainPairDetails").textContent = details;
  $("mainPairCandidates").textContent = candidateText;
  if (info.log_path) $("logPath").textContent = info.log_path;
  const remote = info.tunnel || {};
  $("remoteToggle").checked = remote.enabled !== false;
  $("remoteAccess").textContent = remote.url
    ? `Remote access: ${remote.url}`
    : (remote.error || "Remote access: starting…");
}

async function refreshPairing() {
  const info = await api("/api/desktop");
  await api("/api/desktop/pairing-open", { method: "POST" });
  fillPairing(info);
  return info;
}

let activePairRequest = "";

async function pollPairRequests() {
  try {
    const data = await api("/api/desktop/pair-requests");
    const pending = (data.requests || [])[0];
    const banner = $("pairRequestBanner");
    if (!pending) {
      banner.hidden = true;
      activePairRequest = "";
      return;
    }
    activePairRequest = pending.id;
    $("pairRequestText").textContent = `${pending.device || "A phone"} wants to pair from ${pending.client || "the local network"}.`;
    banner.hidden = false;
  } catch {
    /* pairing approval stays on this PC */
  }
}

$("allowPairRequest").onclick = async () => {
  if (!activePairRequest) return;
  try {
    await api(`/api/desktop/pair-requests/${activePairRequest}/allow`, { method: "POST" });
    $("pairRequestBanner").hidden = true;
    toast("Phone allowed.");
  } catch (error) { toast(error.message); }
};
$("denyPairRequest").onclick = async () => {
  if (!activePairRequest) return;
  try {
    await api(`/api/desktop/pair-requests/${activePairRequest}/deny`, { method: "POST" });
    $("pairRequestBanner").hidden = true;
    toast("Phone denied.");
  } catch (error) { toast(error.message); }
};
setInterval(() => { pollPairRequests(); }, 1000);

async function copyDiagnostics() {
  try {
    const data = await api("/api/desktop/diagnostics");
    const text = data.text || "";
    try {
      await navigator.clipboard.writeText(text);
      toast("Diagnostics copied.");
    } catch {
      window.prompt("Copy this diagnostics report:", text);
    }
  } catch (error) {
    toast(error.message);
  }
}

$("pairButton").onclick = async () => {
  try {
    await refreshPairing();
    $("connectionReport").hidden = true;
    $("pairPanel").scrollIntoView({ behavior: "smooth", block: "start" });
  } catch (error) {
    toast(error.message || "Phone pairing could not be opened.");
  }
};
$("copyDiagnostics").onclick = () => copyDiagnostics();
$("mainCopyDiagnostics").onclick = () => copyDiagnostics();
$("closePair").onclick = async () => {
  $("pairDialog").close();
  try { await api("/api/desktop/pairing-close", { method: "POST" }); } catch { /* pairing window is closed */ }
};
async function testConnection() {
  try {
    renderConnection(await api("/api/desktop/connection-test"));
  } catch (error) { toast(error.message); }
}
async function repairConnection() {
  try {
    const result = await api("/api/desktop/firewall-repair", { method: "POST" });
    toast(result.message || "Firewall repair finished.");
    renderConnection(await api("/api/desktop/connection-test"));
  } catch (error) { toast(error.message); }
}
$("testConnection").onclick = () => testConnection();
$("repairConnection").onclick = () => repairConnection();
$("mainTestConnection").onclick = () => testConnection();
$("mainRepairConnection").onclick = () => repairConnection();

async function refreshUpdateButton() {
  try {
    const info = await api("/api/desktop/update");
    $("updateButton").textContent = info.available ? "Update available" : "Update";
    $("updateMessage").textContent = info.message || "";
  } catch (error) {
    $("updateMessage").textContent = error.message;
  }
}

$("updateButton").onclick = () => {
  $("updateDialog").showModal();
};
$("closeUpdate").onclick = () => $("updateDialog").close();
$("installUpdate").onclick = async () => {
  $("installUpdate").disabled = true;
  try {
    await api("/api/desktop/update", { method: "POST" });
    while (true) {
      const progress = await api("/api/desktop/update/progress");
      $("updateProgress").value = progress.progress || 0;
      $("updateMessage").textContent = progress.message || progress.status;
      if (progress.status === "error" || progress.status === "idle" || progress.status === "ready") break;
      if (progress.status === "restarting") break;
      await new Promise((resolve) => setTimeout(resolve, 500));
    }
    const progress = await api("/api/desktop/update/progress");
    if (progress.status === "error") {
      $("downloadInstaller").hidden = false;
    }
  } catch (error) {
    $("updateMessage").textContent = error.message;
    $("downloadInstaller").hidden = false;
  }
  $("installUpdate").disabled = false;
};

$("downloadInstaller").onclick = async () => {
  try {
    await api("/api/desktop/update/download", { method: "POST" });
  } catch (error) {
    $("updateMessage").textContent = error.message;
  }
};

async function showUpdateResult() {
  try {
    const result = await api("/api/desktop/update/result");
    if (!result.pending || result.ok) {
      if (result.pending && result.ok) {
        await api("/api/desktop/update/result", { method: "POST" });
      }
      return;
    }
    $("updateMessage").textContent = result.message || "The update did not finish.";
    $("downloadInstaller").hidden = false;
    $("updateDialog").showModal();
    await api("/api/desktop/update/result", { method: "POST" });
  } catch { /* the update result is only shown on this PC */ }
}

$("autostartToggle").onchange = async () => {
  try {
    await api("/api/desktop/autostart", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ enabled: $("autostartToggle").checked }),
    });
  } catch (error) { toast(error.message); }
};

async function pollSetup() {
  $("setupScreen").hidden = false;
  $("appMain").hidden = true;
  await api("/api/setup/start", { method: "POST" });
  while (true) {
    const setup = await api("/api/setup");
    $("setupProgress").value = setup.progress || 0;
    $("setupMessage").textContent = setup.message || setup.status;
    if (setup.status === "error" || setup.stalled) {
      $("setupError").hidden = false;
      $("setupError").textContent = setup.error || setup.message;
      $("setupRetry").hidden = false;
      $("setupRetry").textContent = "Retry";
      return;
    }
    const downloaded = setup.downloaded_bytes || 0;
    if (downloaded) {
      const mb = (downloaded / (1024 * 1024)).toFixed(1);
      const total = setup.download_total ? ` of ${(setup.download_total / (1024 * 1024)).toFixed(1)} MB` : " MB";
      $("setupMessage").textContent = `${setup.message || setup.status} (${mb}${total})`;
    }
    if (setup.status === "ready" || setup.required === false) {
      $("setupScreen").hidden = true;
      $("appMain").hidden = false;
      await refreshStatus();
      await refreshVoices();
      await refreshLibrary();
      return;
    }
    await new Promise((resolve) => setTimeout(resolve, 800));
  }
}

$("setupRetry").onclick = () => {
  $("setupError").hidden = true;
  $("setupRetry").hidden = true;
  pollSetup().catch((error) => toast(error.message));
};

$("repairEngine").onclick = () => {
  pollSetup().catch((error) => toast(error.message));
};

async function boot() {
  try { await refreshPairing(); } catch (error) { $("mainPairDetails").textContent = error.message; }
  const health = await api("/api/health");
  if (health.setup_required) {
    await pollSetup();
    try { await refreshPairing(); } catch { /* pairing stays on the main screen */ }
    return;
  }
  try {
    const info = await api("/api/desktop");
    $("autostartToggle").checked = Boolean(info.autostart);
  } catch { /* pairing details stay on this PC */ }
  await refreshUpdateButton();
  await showUpdateResult();
  await refreshStatus();
  await refreshAo3Login();
  await refreshVoices();
  await refreshLibrary();
}

boot().catch((error) => toast(error.message));
