const state = {
  project: null,
  media: [],
  scenes: [],
  script: null,
  renders: [],
  pollTimer: null,
};

const $ = (selector) => document.querySelector(selector);
let busy = false;
function task(action) {
  return async (...args) => {
    if (busy) return;
    busy = true;
    document.body.classList.add("busy");
    try { return await action(...args); }
    catch (error) { showJob(error.message, true); }
    finally { busy = false; document.body.classList.remove("busy"); }
  };
}
const esc = (value) =>
  String(value ?? "").replace(/[&<>"']/g, (char) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[char]));

async function api(path, options = {}) {
  const response = await fetch(path, options);
  const text = await response.text();
  let data = null;
  try { data = text ? JSON.parse(text) : null; } catch { data = text; }
  if (!response.ok) {
    const detail = data && data.detail ? data.detail : response.statusText;
    throw new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
  }
  return data;
}

function showJob(text, isError = false, done = false) {
  const box = $("#job");
  box.classList.remove("hidden");
  box.classList.toggle("error", isError);
  box.classList.toggle("done", done || isError);
  $("#job-text").textContent = text;
}

function hideJob() {
  $("#job").classList.add("hidden");
}

async function pollJob(jobId, label) {
  while (true) {
      try {
        const job = await api(`/api/jobs/${jobId}`);
        if (job.status === "done") {
          showJob(`${label}: listo`, false, true);
          return job;
        } else if (job.status === "error") {
          showJob(`${label}: ${job.message || "error"}`, true);
          throw new Error(job.message || "job failed");
        } else {
          const pct = Math.round((Number(job.progress) || 0) * 100);
          const detail = job.message ? `: ${job.message}` : "";
          showJob(`${label}${detail} (${pct}%)`);
        }
      } catch (error) {
        showJob(`${label}: ${error.message}`, true);
        throw error;
      }
      await new Promise(resolve => setTimeout(resolve, 1200));
  }
}

async function loadHealth() {
  const badge = $("#health");
  try {
    const health = await api("/api/health");
    badge.textContent = health.ffmpeg ? "listo" : "ffmpeg no encontrado";
    badge.className = `badge ${health.ffmpeg ? "ok" : "err"}`;
    const ready = await api("/api/readiness");
    $("#ai-status").textContent = ready.script_model_ready
      ? "Guiones automáticos disponibles. También puedes escribir tu propio guion."
      : "El modelo de guiones automáticos está pendiente. Puedes crear videos escribiendo tu guion.";
  } catch {
    badge.textContent = "backend apagado";
    badge.className = "badge err";
  }
}

async function loadProjects() {
  const projects = await api("/api/projects");
  const container = $("#projects");
  if (!projects.length) {
    container.innerHTML = '<p class="muted">Todavia no hay proyectos.</p>';
    return;
  }
  container.innerHTML = projects.map((project) => `
    <div class="project ${state.project?.id === project.id ? "active" : ""}" data-id="${esc(project.id)}">
      <div>
        <strong>${esc(project.work_title)}</strong>
        <p class="muted">${esc(project.name)} · ${esc(project.status)}</p>
      </div>
      <span class="muted">${project.duration_target}s</span>
    </div>`).join("");
  container.querySelectorAll(".project").forEach((node) => {
    node.addEventListener("click", task(() => selectProject(node.dataset.id)));
  });
}

async function selectProject(id) {
  state.project = await api(`/api/projects/${id}`);
  $("#detail").classList.remove("hidden");
  $("#detail-title").textContent = state.project.work_title;
  $("#detail-meta").textContent =
    `${state.project.name} · ${state.project.style} · ${state.project.duration_target}s · ${state.project.status}`;
  hideJob();
  await Promise.all([loadMedia(), loadScenes(), loadRenders()]);
  await loadScript();
  await loadProjects();
  window.scrollTo({ top: $("#detail").offsetTop - 20, behavior: "smooth" });
}

async function loadMedia() {
  state.media = await api(`/api/projects/${state.project.id}/media`);
  const container = $("#media-list");
  if (!state.media.length) {
    container.innerHTML = '<p class="muted">Importa el video original para empezar.</p>';
    return;
  }
  container.innerHTML = state.media.map((media) => `
    <div class="media-item" data-id="${esc(media.id)}">
      <div class="row">
        <div>
          <strong>${esc(media.filename)}</strong>
          <p class="muted">${media.width}x${media.height} · ${(media.duration || 0).toFixed(1)}s · ${esc(media.video_codec || "")}</p>
        </div>
        <div class="buttons">
          <button data-action="transcribe">Transcribir</button>
          <button data-action="transcript">Ver transcripcion</button>
          <button data-action="scenes">Detectar escenas</button>
          <button data-action="embed">Embeddings</button>
        </div>
      </div>
      <pre class="muted transcript hidden" style="white-space:pre-wrap;max-height:180px;overflow:auto"></pre>
    </div>`).join("");

  container.querySelectorAll(".media-item").forEach((node) => {
    const mediaId = node.dataset.id;
    node.querySelector('[data-action="transcribe"]').addEventListener("click", task(() => runTranscribe(mediaId)));
    node.querySelector('[data-action="transcript"]').addEventListener("click", () => showTranscript(mediaId, node));
    node.querySelector('[data-action="scenes"]').addEventListener("click", task(() => runScenes(mediaId)));
    node.querySelector('[data-action="embed"]').addEventListener("click", task(() => runEmbed(mediaId)));
  });
}

async function runTranscribe(mediaId) {
  const job = await api(`/api/projects/${state.project.id}/media/${mediaId}/transcribe`, {
    method: "POST", headers: { "content-type": "application/json" }, body: "{}",
  });
  await pollJob(job.id, "Transcribiendo");
}

async function showTranscript(mediaId, node) {
  const block = node.querySelector(".transcript");
  if (!block.classList.contains("hidden")) { block.classList.add("hidden"); return; }
  try {
    const transcript = await api(`/api/projects/${state.project.id}/media/${mediaId}/transcript`);
    block.textContent = transcript.segments.map((segment) =>
      `[${segment.start.toFixed(1)}-${segment.end.toFixed(1)}] ${segment.text}`).join("\n");
  } catch (error) {
    block.textContent = `Sin transcripcion: ${error.message}`;
  }
  block.classList.remove("hidden");
}

async function runScenes(mediaId) {
  const job = await api(`/api/projects/${state.project.id}/media/${mediaId}/scenes/detect`, {
    method: "POST", headers: { "content-type": "application/json" }, body: "{}",
  });
  await pollJob(job.id, "Detectando escenas");
  await loadScenes();
}

async function runEmbed(mediaId) {
  const job = await api(`/api/projects/${state.project.id}/media/${mediaId}/embeddings`, { method: "POST" });
  await pollJob(job.id, "Calculando embeddings");
}

async function loadScenes() {
  state.scenes = await api(`/api/projects/${state.project.id}/scenes`);
  const container = $("#scenes");
  if (!state.scenes.length) {
    container.innerHTML = '<p class="muted">Sin escenas todavia.</p>';
    return;
  }
  container.innerHTML = state.scenes.map((scene) => `
    <div class="scene" title="Escena ${scene.idx} · ${scene.start_time.toFixed(1)}s">
      <img loading="lazy" src="/api/scenes/${esc(scene.id)}/thumbnail" alt="Escena ${scene.idx}" />
      <span>${scene.idx}</span>
    </div>`).join("");
}

async function loadScript() {
  const container = $("#script-box");
  try {
    state.script = await api(`/api/projects/${state.project.id}/script`);
  } catch {
    state.script = null;
    container.innerHTML = '<p class="muted">Sin guion. Genera uno con Ollama.</p>';
    $("#save-script").classList.add("hidden");
    $("#match-scenes").classList.add("hidden");
    return;
  }
  const payload = state.script.payload;
  const scenesByIdx = Object.fromEntries(state.scenes.map((scene) => [scene.idx, scene]));
  container.innerHTML = `
    <p><strong>${esc(payload.title || "")}</strong> · <span class="muted">${esc(payload.meta?.planned_duration || "?")}s planificados</span></p>
    ${(payload.segments || []).map((segment) => {
      const scene = state.scenes.find(s => s.id === (payload.selections?.[String(segment.id)] || payload.matches?.[String(segment.id)])) || scenesByIdx[(segment.scene_ids || [])[0]];
      return `<div class="segment">
        <div class="tag">Segmento ${segment.id} · ${segment.target_duration}s
          ${scene ? `· escena ${scene.idx}` : "· sin escena"}</div>
        <textarea data-segment="${segment.id}" rows="3">${esc(segment.narration)}</textarea>
        <button data-preview="${segment.id}">Escuchar voz</button>
        <audio data-audio="${segment.id}" controls class="hidden"></audio>
        <label>Escena para este segmento
          <select data-scene-segment="${segment.id}">
            <option value="">Selección automática</option>
            ${state.scenes.map(s => `<option value="${esc(s.id)}" ${payload.selections?.[String(segment.id)] === s.id ? "selected" : ""}>${esc(state.media.find(m => m.id === s.media_id)?.filename || "Video")} · escena ${s.idx} · ${s.start_time.toFixed(1)}s</option>`).join("")}
          </select>
        </label>
      </div>`;
    }).join("")}
    <p class="muted">CTA: ${esc(payload.cta || "-")}</p>`;
  $("#save-script").classList.remove("hidden");
  $("#match-scenes").classList.remove("hidden");
  container.querySelectorAll("button[data-preview]").forEach(button => button.addEventListener("click", task(async () => {
    const field = container.querySelector(`textarea[data-segment="${button.dataset.preview}"]`);
    showJob("Preparando voz...");
    const result = await api(`/api/projects/${state.project.id}/tts`, {
      method: "POST", headers: { "content-type": "application/json" },
      body: JSON.stringify({ text: field.value, voice: state.project.voice }),
    });
    const audio = container.querySelector(`audio[data-audio="${button.dataset.preview}"]`);
    audio.src = `/api/tts/${encodeURIComponent(result.path.split(/[\\/]/).pop())}`;
    audio.classList.remove("hidden");
    showJob("Voz preparada", false, true);
  })));
}

async function saveScript() {
  if (!state.script) return;
  const payload = JSON.parse(JSON.stringify(state.script.payload));
  payload.selections = {};
  document.querySelectorAll("#script-box select[data-scene-segment]").forEach(field => {
    if (field.value) payload.selections[field.dataset.sceneSegment] = field.value;
  });
  document.querySelectorAll("#script-box textarea[data-segment]").forEach((field) => {
    const id = Number(field.dataset.segment);
    const segment = payload.segments.find((item) => item.id === id);
    if (segment) segment.narration = field.value;
  });
  state.script = await api(`/api/projects/${state.project.id}/script`, {
    method: "PUT", headers: { "content-type": "application/json" }, body: JSON.stringify(payload),
  });
  for (const field of document.querySelectorAll("#script-box select[data-scene-segment]")) {
    if (!field.value) continue;
    state.script = await api(`/api/projects/${state.project.id}/script/segments/${field.dataset.sceneSegment}/scene`, {
      method: "POST", headers: { "content-type": "application/json" },
      body: JSON.stringify({ scene_id: field.value }),
    });
  }
  showJob("Guion guardado");
}

async function matchScenes() {
  await saveScript();
  showJob("Asignando escenas...");
  await api(`/api/projects/${state.project.id}/script/match`, {
    method: "POST", headers: { "content-type": "application/json" }, body: "{}",
  });
  await loadScript();
  showJob("Escenas asignadas");
}

async function generateScript() {
  if (!state.project) return;
  showJob("Generando guion con Ollama...");
  const job = await api(`/api/projects/${state.project.id}/script/generate`, {
    method: "POST", headers: { "content-type": "application/json" }, body: "{}",
  });
  await pollJob(job.id, "Generando guion");
  await loadScript();
}

async function generateVideo() {
  if (!state.project) return;
  const music = $("#music-path").value.trim();
  const reuse = $("#reuse-script").checked;
  if (reuse && !state.script) { showJob("No hay guion para reutilizar", true); return; }
  if (reuse) await saveScript();
  showJob("Iniciando pipeline completo...");
  const payload = { music: music || null, framing: $("#framing").value };
  if (reuse) payload.script_id = state.script.id;
  const job = await api(`/api/projects/${state.project.id}/generate`, {
    method: "POST", headers: { "content-type": "application/json" },
    body: JSON.stringify(payload),
  });
  await pollJob(job.id, "Generando video");
  state.project = await api(`/api/projects/${state.project.id}`);
  $("#detail-meta").textContent = `${state.project.name} · ${state.project.style} · ${state.project.duration_target}s · ${state.project.status}`;
  await loadScenes();
  await loadScript();
  await loadRenders();
  await loadProjects();
}

async function renderScript() {
  if (!state.script) { showJob("Genera o escribe un guion primero", true); return; }
  $("#reuse-script").checked = true;
  return generateVideo();
}

async function loadRenders() {
  state.renders = await api(`/api/projects/${state.project.id}/renders`);
  const container = $("#renders");
  if (!state.renders.length) {
    container.innerHTML = '<p class="muted">Todavia no hay videos.</p>';
    return;
  }
  container.innerHTML = state.renders.map((render) => `
    <div class="render-item">
      <video controls preload="metadata" src="/api/projects/${esc(state.project.id)}/renders/${esc(render.id)}/file"></video>
      <div>
        <strong>${esc(render.status)}</strong>
        <p class="muted">${esc(render.created_at)}</p>
        <a class="muted" href="/api/projects/${esc(state.project.id)}/renders/${esc(render.id)}/file" target="_blank">Abrir MP4</a>
      </div>
    </div>`).join("");
}

$("#project-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = new FormData(event.target);
  const payload = Object.fromEntries(form.entries());
  payload.duration_target = Number(payload.duration_target);
  const project = await api("/api/projects", {
    method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(payload),
  });
  event.target.reset();
  await loadProjects();
  await selectProject(project.id);
});

$("#add-media").addEventListener("click", async () => {
  const path = $("#media-path").value.trim();
  const file = $("#media-file").files[0];
  if ((!path && !file) || !state.project) return;
  const body = new FormData();
  if (file) body.append("file", file); else body.append("path", path);
  try {
    await api(`/api/projects/${state.project.id}/media`, { method: "POST", body });
    $("#media-path").value = "";
    $("#media-file").value = "";
    showJob("Video importado");
    await loadMedia();
  } catch (error) {
    showJob(`No se pudo importar: ${error.message}`, true);
  }
});

$("#refresh").addEventListener("click", () => selectProject(state.project.id));
$("#create-script").addEventListener("click", async () => {
  const lines = $("#manual-script").value.split(/\n+/).map(s => s.trim()).filter(Boolean);
  if (!lines.length || !state.project) throw new Error("Escribe al menos un segmento.");
  state.script = await api(`/api/projects/${state.project.id}/script`, {
    method: "PUT", headers: { "content-type": "application/json" },
    body: JSON.stringify({ title: state.project.work_title, hook: lines[0],
      segments: lines.map((narration, i) => ({ id: i + 1, narration,
        visual_query_en: narration, target_duration: state.project.duration_target / lines.length })) }),
  });
  $("#reuse-script").checked = true;
  await loadScript();
  showJob("Guion guardado. Puedes generar el video con tu narración.", false, true);
});
$("#generate-video").addEventListener("click", task(generateVideo));
$("#render").addEventListener("click", task(renderScript));
$("#save-script").addEventListener("click", task(saveScript));
$("#match-scenes").addEventListener("click", task(matchScenes));

const scriptButton = document.createElement("button");
scriptButton.textContent = "Generar guion";
scriptButton.className = "primary";
scriptButton.style.marginTop = "16px";
scriptButton.addEventListener("click", task(generateScript));
document.querySelector("#script-box").after(scriptButton);

loadHealth();
loadProjects();

window.addEventListener("unhandledrejection", event => {
  event.preventDefault();
  showJob(event.reason?.message || "No se pudo completar la operación", true);
});
