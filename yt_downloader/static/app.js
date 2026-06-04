const state = {
  activeAnalysis: null,
  refreshTimer: null,
};

const els = {};

document.addEventListener("DOMContentLoaded", () => {
  els.form = document.getElementById("download-form");
  els.url = document.getElementById("video-url");
  els.preset = document.getElementById("preset");
  els.analysis = document.getElementById("analysis-panel");
  els.jobList = document.getElementById("job-list");

  if (!els.form || !els.url || !els.preset || !els.analysis || !els.jobList) {
    return;
  }

  els.form.addEventListener("submit", onSubmitForm);
  els.jobList.addEventListener("click", onJobListClick);

  refreshJobs();
});

async function onSubmitForm(event) {
  event.preventDefault();

  const mode = event.submitter?.dataset?.mode || "download";
  const url = els.url.value.trim();
  if (!url) {
    return;
  }

  if (mode === "analyze") {
    await analyzeVideo(url);
    return;
  }

  await queueDownload(url, els.preset.value);
}

async function analyzeVideo(url) {
  setAnalysisBusy(true, "Inspecting video...");
  try {
    const response = await fetchJSON("/api/analyze", {
      method: "POST",
      body: JSON.stringify({ url }),
    });
    state.activeAnalysis = response;
    renderAnalysis(response);
  } catch (error) {
    renderAnalysisError(error);
  } finally {
    setAnalysisBusy(false);
  }
}

async function queueDownload(url, preset) {
  setBusy(true, "Queueing download...");
  try {
    const job = await fetchJSON("/api/download", {
      method: "POST",
      body: JSON.stringify({ url, preset }),
    });
    state.activeAnalysis = job.metadata || state.activeAnalysis;
    if (state.activeAnalysis) {
      renderAnalysis(state.activeAnalysis, `Queued as ${job.status}`);
    }
    await refreshJobs();
    ensurePolling();
  } catch (error) {
    renderAnalysisError(error);
  } finally {
    setBusy(false);
  }
}

async function refreshJobs() {
  const payload = await fetchJSON("/api/jobs");
  renderJobList(payload.jobs || []);
  ensurePolling();
}

async function refreshSingleJob(jobId) {
  const job = await fetchJSON(`/api/jobs/${encodeURIComponent(jobId)}`);
  updateJobCard(job);
}

function onJobListClick(event) {
  const button = event.target.closest("[data-action='refresh-job']");
  if (!button) {
    return;
  }

  const jobId = button.dataset.jobId;
  if (jobId) {
    refreshSingleJob(jobId).catch((error) => renderAnalysisError(error));
  }
}

function renderAnalysis(metadata, note) {
  const formats = Array.isArray(metadata.formats) ? metadata.formats : [];
  const thumbnail = metadata.thumbnail
    ? `<div class="analysis__thumb"><img src="${escapeHtml(metadata.thumbnail)}" alt="" loading="lazy" referrerpolicy="no-referrer"></div>`
    : `<div class="analysis__thumb"></div>`;

  const formatRows = formats.length
    ? formats
        .map((format) => {
          const resolution = format.resolution || (format.height ? `${format.height}p` : "unknown");
          const size = format.filesize ? formatBytes(format.filesize) : "unknown";
          return `<tr>
            <td>${escapeHtml(format.format_id || "n/a")}</td>
            <td>${escapeHtml(format.ext || "n/a")}</td>
            <td>${escapeHtml(resolution)}</td>
            <td>${escapeHtml(format.fps ? String(format.fps) : "n/a")}</td>
            <td>${escapeHtml(size)}</td>
          </tr>`;
        })
        .join("")
    : `<tr><td colspan="5">No format data returned.</td></tr>`;

  els.analysis.innerHTML = `
    <div class="analysis__layout">
      ${thumbnail}
      <div>
        <h3 class="analysis__title">${escapeHtml(metadata.title || "Untitled video")}</h3>
        <p class="analysis__meta">
          ${escapeHtml(metadata.uploader || "Unknown uploader")}
          ${metadata.duration ? ` · ${escapeHtml(formatDuration(metadata.duration))}` : ""}
          ${metadata.view_count ? ` · ${escapeHtml(formatNumber(metadata.view_count))} views` : ""}
          ${metadata.is_live ? " · Live" : ""}
        </p>
        ${note ? `<p class="analysis__meta">${escapeHtml(note)}</p>` : ""}
      </div>
    </div>
    <div class="analysis__formats">
      <table class="format-table">
        <thead>
          <tr>
            <th>Format</th>
            <th>Ext</th>
            <th>Resolution</th>
            <th>FPS</th>
            <th>Size</th>
          </tr>
        </thead>
        <tbody>
          ${formatRows}
        </tbody>
      </table>
    </div>
  `;
}

function renderAnalysisError(error) {
  const message = getErrorMessage(error);
  els.analysis.innerHTML = `<div class="analysis__empty">${escapeHtml(message)}</div>`;
}

function renderJobList(jobs) {
  if (!jobs.length) {
    els.jobList.innerHTML = `<div class="empty-state">No jobs yet. Your first download will appear here.</div>`;
    return;
  }

  els.jobList.innerHTML = jobs.map(renderJobCard).join("");
}

function renderJobCard(job) {
  const progress = typeof job.progress === "number" ? job.progress : 0;
  const status = job.status || "queued";
  const thumbnail = job.thumbnail
    ? `<img src="${escapeHtml(job.thumbnail)}" alt="" loading="lazy" referrerpolicy="no-referrer">`
    : `<div class="job-card__thumb-fallback"></div>`;

  return `
    <article class="job-card" data-job-id="${escapeHtml(job.id)}" data-status="${escapeHtml(status)}">
      <div class="job-card__thumb">${thumbnail}</div>
      <div class="job-card__body">
        <div class="job-card__topline">
          <div>
            <h3>${escapeHtml(job.title || "Untitled video")}</h3>
            <p class="job-card__meta">
              ${escapeHtml(job.uploader || "Unknown uploader")}
              ${job.created_at ? ` · ${escapeHtml(formatDate(job.created_at))}` : ""}
            </p>
          </div>
          <span class="badge badge--${escapeHtml(status)}">${escapeHtml(status.replaceAll("_", " "))}</span>
        </div>
        <div class="progress" aria-hidden="true">
          <span class="progress__fill" style="width: ${Math.min(100, Math.max(0, progress))}%;"></span>
        </div>
        <p class="job-card__message">${escapeHtml(job.message || "Waiting in queue")}</p>
        <div class="job-card__footer">
          <span class="job-card__file">${escapeHtml(job.output_name || "Pending output file")}</span>
          <div class="job-card__links">
            ${job.download_url ? `<a class="text-link" href="${escapeHtml(job.download_url)}">Download</a>` : ""}
            <button class="text-link button-link" type="button" data-action="refresh-job" data-job-id="${escapeHtml(job.id)}">Refresh</button>
          </div>
        </div>
      </div>
    </article>
  `;
}

function updateJobCard(job) {
  const existing = els.jobList.querySelector(`[data-job-id="${CSS.escape(job.id)}"]`);
  if (!existing) {
    refreshJobs();
    return;
  }

  existing.outerHTML = renderJobCard(job);
}

function ensurePolling() {
  const jobs = Array.from(els.jobList.querySelectorAll("[data-status]")).map((node) => node.dataset.status || "");
  const needsPolling = jobs.some((status) => status === "queued" || status === "downloading");

  if (needsPolling && !state.refreshTimer) {
    state.refreshTimer = window.setInterval(() => {
      refreshJobs().catch((error) => renderAnalysisError(error));
    }, 2500);
  }

  if (!needsPolling && state.refreshTimer) {
    window.clearInterval(state.refreshTimer);
    state.refreshTimer = null;
  }
}

function setBusy(isBusy, message) {
  const buttons = els.form.querySelectorAll("button, input, select");
  buttons.forEach((control) => {
    control.disabled = isBusy;
  });
  if (message) {
    els.analysis.innerHTML = `<div class="analysis__empty">${escapeHtml(message)}</div>`;
  }
}

function setAnalysisBusy(isBusy, message) {
  const buttons = els.form.querySelectorAll("button, input, select");
  buttons.forEach((control) => {
    control.disabled = isBusy && control.tagName !== "INPUT";
  });
  if (message) {
    els.analysis.innerHTML = `<div class="analysis__empty">${escapeHtml(message)}</div>`;
  }
}

async function fetchJSON(url, options = {}) {
  const response = await fetch(url, {
    headers: {
      "Content-Type": "application/json",
      ...(options.headers || {}),
    },
    ...options,
  });

  const payload = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(payload.detail || payload.message || `Request failed with status ${response.status}`);
  }
  return payload;
}

function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function formatBytes(bytes) {
  if (bytes === null || bytes === undefined || Number.isNaN(Number(bytes))) {
    return "unknown";
  }

  let value = Number(bytes);
  const units = ["B", "KB", "MB", "GB", "TB"];
  let unit = units[0];

  for (const candidate of units) {
    unit = candidate;
    if (value < 1024 || candidate === units[units.length - 1]) {
      break;
    }
    value /= 1024;
  }

  return unit === "B" ? `${Math.round(value)} B` : `${value.toFixed(1)} ${unit}`;
}

function formatDuration(totalSeconds) {
  if (totalSeconds === null || totalSeconds === undefined || Number.isNaN(Number(totalSeconds))) {
    return "unknown";
  }

  const total = Math.max(0, Math.floor(Number(totalSeconds)));
  const hours = Math.floor(total / 3600);
  const minutes = Math.floor((total % 3600) / 60);
  const seconds = total % 60;
  if (hours > 0) {
    return `${hours}:${String(minutes).padStart(2, "0")}:${String(seconds).padStart(2, "0")}`;
  }
  return `${minutes}:${String(seconds).padStart(2, "0")}`;
}

function formatNumber(value) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) {
    return "";
  }
  return new Intl.NumberFormat().format(Number(value));
}

function formatDate(value) {
  try {
    return new Intl.DateTimeFormat(undefined, {
      month: "short",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
      timeZoneName: "short",
    }).format(new Date(value));
  } catch {
    return String(value);
  }
}

function getErrorMessage(error) {
  if (!error) {
    return "Something went wrong.";
  }
  if (typeof error === "string") {
    return error;
  }
  return error.message || "Something went wrong.";
}
