const API_BASE = "http://127.0.0.1:8080";

const form = document.querySelector("#query-form");
const uploadForm = document.querySelector("#upload-form");
const fileInput = document.querySelector("#material-file");
const selectedFileEl = document.querySelector("#selected-file");
const uploadButton = document.querySelector("#upload-button");
const parseButton = document.querySelector("#parse-button");
const syncButton = document.querySelector("#sync-button");
const queryButton = document.querySelector("#query-button");
const tasksButton = document.querySelector("#tasks-button");
const statusEl = document.querySelector("#status");
const uploadStatusEl = document.querySelector("#upload-status");
const taskSummaryEl = document.querySelector("#task-summary");
const tasksListEl = document.querySelector("#tasks-list");
const metadataHintEl = document.querySelector("#metadata-hint");
const taskContextEl = document.querySelector("#task-context");
const taskContextBadgeEl = document.querySelector("#task-context-badge");
const taskContextTitleEl = document.querySelector("#task-context-title");
const taskContextFieldsEl = document.querySelector("#task-context-fields");
const resultsEl = document.querySelector("#results");
const countEl = document.querySelector("#result-count");
const brandInput = form.querySelector('input[name="brand"]');
const yearInput = form.querySelector('input[name="year"]');
const modelInput = form.querySelector('input[name="model"]');
const engineInput = form.querySelector('input[name="engine"]');
const systemInput = form.querySelector('input[name="system"]');
const docTypeInput = form.querySelector('input[name="doc_type"]');
const dtcInput = form.querySelector('input[name="dtc"]');
const questionInput = form.querySelector('#question');

const MAX_UPLOAD_SIZE_MB = 50;
const MAX_UPLOAD_SIZE_BYTES = MAX_UPLOAD_SIZE_MB * 1024 * 1024;

let latestTaskId = "";

fileInput.addEventListener("change", () => {
  const file = fileInput.files[0];
  if (!file) {
    selectedFileEl.textContent = "尚未选择文件。";
    return;
  }
  selectedFileEl.textContent = `${file.name} | ${formatFileSize(file.size)}`;
});

uploadForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const file = fileInput.files[0];

  if (!file) {
    uploadStatusEl.textContent = "请先选择一个 .txt 或 .pdf 汽修资料文件。";
    return;
  }

  const lowerName = file.name.toLowerCase();
  if (!lowerName.endsWith(".txt") && !lowerName.endsWith(".pdf")) {
    uploadStatusEl.textContent = "当前 MVP 只支持 .txt 和 .pdf 文件。";
    return;
  }

  if (file.size > MAX_UPLOAD_SIZE_BYTES) {
    uploadStatusEl.textContent = `文件太大。当前 MVP 限制为 ${MAX_UPLOAD_SIZE_MB}MB。`;
    return;
  }

  setBusy(uploadButton, true, "上传中...");
  uploadStatusEl.textContent = `正在上传 ${file.name} 到 OSS...`;
  const body = new FormData();
  body.append("file", file);

  try {
    const response = await fetch(`${API_BASE}/upload`, {
      method: "POST",
      body,
    });
    const data = await readJson(response);
    if (!response.ok) {
      throw new Error(data.error || "上传失败。");
    }
    latestTaskId = "";
    uploadStatusEl.textContent = `上传成功：${data.source_uri}。现在可以点击“解析最新任务”。`;
    await refreshTasks({ quiet: true });
  } catch (error) {
    uploadStatusEl.textContent = `上传失败：${cleanErrorMessage(error.message)}`;
  } finally {
    setBusy(uploadButton, false);
  }
});

syncButton.addEventListener("click", async () => {
  setBusy(syncButton, true, "同步中...");
  uploadStatusEl.textContent = "正在同步云端 chunks...";
  try {
    const response = await fetch(`${API_BASE}/sync`, { method: "POST" });
    const data = await readJson(response);
    if (!response.ok) {
      throw new Error(data.error || "同步失败。");
    }
    uploadStatusEl.textContent = `同步完成：已加载 ${data.chunk_count} 个 chunks。`;
    await refreshTasks({ quiet: true });
  } catch (error) {
    uploadStatusEl.textContent = `同步失败：${cleanErrorMessage(error.message)}`;
  } finally {
    setBusy(syncButton, false);
  }
});

parseButton.addEventListener("click", async () => {
  setBusy(parseButton, true, "解析中...");
  uploadStatusEl.textContent = "正在解析最新导入任务...";
  try {
    const response = await fetch(`${API_BASE}/parse-latest`, { method: "POST" });
    const data = await readJson(response);
    if (!response.ok) {
      throw new Error(data.error || "解析失败。");
    }
    latestTaskId = data.task_id || latestTaskId;
    data._taskContextSource = "latest-parse";
    applyTaskMetadata(data);
    uploadStatusEl.textContent = `解析完成：${data.chunk_count} 个 chunks，状态 ${data.status}。现在请点击“同步云端 chunks”。`;
    await refreshTasks({ quiet: true });
  } catch (error) {
    uploadStatusEl.textContent = `解析失败：${cleanErrorMessage(error.message)}`;
  } finally {
    setBusy(parseButton, false);
  }
});

tasksButton.addEventListener("click", () => refreshTasks());
tasksListEl.addEventListener("click", handleTaskSelection);

async function refreshTasks(options = {}) {
  setBusy(tasksButton, true, "刷新中...");
  if (!options.quiet) {
    tasksListEl.textContent = "正在读取任务...";
  }
  try {
    const response = await fetch(`${API_BASE}/tasks`);
    const data = await readJson(response);
    if (!response.ok) {
      throw new Error(data.error || "读取任务失败。");
    }
    renderTasks(data.tasks || []);
  } catch (error) {
    taskSummaryEl.textContent = "任务读取失败。";
    tasksListEl.textContent = `读取任务失败：${cleanErrorMessage(error.message)}`;
  } finally {
    setBusy(tasksButton, false);
  }
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  setBusy(queryButton, true, "检索中...");
  statusEl.textContent = "正在检索...";
  resultsEl.innerHTML = "";
  countEl.textContent = "检索中";

  const formData = new FormData(form);
  const payload = {
    question: formData.get("question"),
    filters: {
      brand: clean(formData.get("brand")),
      year: clean(formData.get("year")),
      model: clean(formData.get("model")),
      engine: clean(formData.get("engine")),
      system: clean(formData.get("system")),
      doc_type: clean(formData.get("doc_type")),
      dtc: clean(formData.get("dtc")),
    },
    top_k: 5,
  };

  try {
    const response = await fetch(`${API_BASE}/query`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await readJson(response);
    if (!response.ok) {
      throw new Error(data.error || "查询失败。");
    }
    renderResults(data.evidence || [], data.verification || {}, data.trace_id);
    statusEl.textContent = buildStatusText(data.verification || {}, data.trace_id);
  } catch (error) {
    statusEl.textContent = "API 未连接或查询失败";
    resultsEl.innerHTML = `<div class="empty">${escapeHtml(cleanErrorMessage(error.message))}</div>`;
    countEl.textContent = "0 条证据";
  } finally {
    setBusy(queryButton, false);
  }
});

function applyTaskMetadata(task) {
  const metadata = task && typeof task.metadata === "object" ? task.metadata : {};
  const sourceFile = task && task.source_file ? task.source_file : "最新解析任务";
  const applied = [];

  if (metadata.brand) {
    brandInput.value = metadata.brand;
    applied.push(`品牌 ${metadata.brand}`);
  }
  if (metadata.year) {
    yearInput.value = metadata.year;
    applied.push(`年份 ${metadata.year}`);
  }
  if (metadata.model) {
    modelInput.value = metadata.model;
    applied.push(`车型 ${metadata.model}`);
  }
  if (metadata.engine) {
    engineInput.value = metadata.engine;
    applied.push(`发动机 ${metadata.engine}`);
  }
  if (metadata.system && systemInput) {
    systemInput.value = metadata.system;
    applied.push(`系统 ${metadata.system}`);
  }
  if (metadata.doc_type && docTypeInput) {
    docTypeInput.value = metadata.doc_type;
    applied.push(`文档 ${metadata.doc_type}`);
  }
  if (metadata.dtc && dtcInput) {
    dtcInput.value = metadata.dtc;
    applied.push(`故障码 ${metadata.dtc}`);
  }

  const extra = [metadata.system, metadata.doc_type, metadata.dtc].filter(Boolean).join(" / ");
  if (metadataHintEl) {
    metadataHintEl.textContent = applied.length > 0
      ? `${sourceFile} 已自动回填：${applied.join("，")}${extra ? ` | ${extra}` : ""}`
      : `${sourceFile} 已解析，但暂未识别出可自动回填的车型 metadata。`;
  }

  renderTaskContext(task, applied, extra);

  if (questionInput && !questionInput.value.trim()) {
    questionInput.value = buildSuggestedQuestion(metadata);
  }
}

function renderTaskContext(task, applied, extra) {
  if (!taskContextEl) {
    return;
  }

  const taskId = task && task.task_id ? task.task_id : "未提供 task_id";
  const source = task && task._taskContextSource === "latest-parse"
    ? "最新解析"
    : task && task.metadata
      ? "历史补全"
      : "仅任务状态";

  if (taskContextBadgeEl) {
    taskContextBadgeEl.textContent = source;
  }
  if (taskContextTitleEl) {
    taskContextTitleEl.textContent = taskId;
  }
  if (taskContextFieldsEl) {
    const lines = [];
    lines.push(applied.length > 0 ? `已回填：${applied.join("，")}` : "已回填：暂无可用字段");
    if (extra) {
      lines.push(`文档属性：${extra}`);
    }
    if (task && task.metadata && task.metadata.classification_status) {
      const note = task.metadata.classification_note ? ` (${task.metadata.classification_note})` : "";
      lines.push(`归类状态：${task.metadata.classification_status}${note}`);
    }
    if (task && task.source_file) {
      lines.push(`来源文件：${task.source_file}`);
    }
    taskContextFieldsEl.textContent = lines.join(" | ");
  }
}

function buildSuggestedQuestion(metadata) {
  const parts = [metadata.year, metadata.brand, metadata.model, metadata.engine].filter(Boolean);
  if (parts.length === 0) {
    return "请根据最新上传资料检索关键信息";
  }
  if (metadata.system) {
    parts.push(metadata.system);
  }
  return `${parts.join(" ")} 常见维修要点`;
}

function renderResults(evidence, verification = {}, traceId = "") {
  countEl.textContent = `${evidence.length} 条证据`;
  if (evidence.length === 0) {
    resultsEl.innerHTML = `
      <div class="empty">
        <strong>没有找到可靠证据。</strong>
        ${renderVerificationSummary(verification, traceId)}
      </div>
    `;
    return;
  }

  const summary = renderVerificationSummary(verification, traceId);
  resultsEl.innerHTML = `
    ${summary}
    ${evidence.map((item) => `
    <article class="evidence">
      <div class="evidence-top">
        <span class="chunk-type">${escapeHtml(item.chunk_type)}</span>
        <span>score ${Number(item.score).toFixed(3)}</span>
      </div>
      <div class="evidence-text">${escapeHtml(item.text)}</div>
      ${renderPageImages(item.page_images || [])}
      <div class="source">
        ${escapeHtml(item.source_file)} | ${formatPageRange(item.page_start, item.page_end)}
        | ${escapeHtml([item.brand, item.year, item.model, item.engine].filter(Boolean).join(" / "))}
      </div>
    </article>
    `).join("")}
  `;
}


function renderPageImages(images) {
  if (!Array.isArray(images) || images.length === 0) {
    return "";
  }
  return `
    <div class="evidence-images">
      ${images.map((image) => `
        <figure class="page-image-card">
          <figcaption>${escapeHtml(image.label || `Page ${image.page || ""}`)}</figcaption>
          <a href="${API_BASE}${escapeHtml(image.url)}" target="_blank" rel="noreferrer">
            <img src="${API_BASE}${escapeHtml(image.url)}" alt="${escapeHtml(image.label || "PDF page image")}" loading="lazy" />
          </a>
        </figure>
      `).join("")}
    </div>
  `;
}

function renderTasks(tasks) {
  if (tasks.length === 0) {
    taskSummaryEl.textContent = "当前没有任务。";
    tasksListEl.innerHTML = '<div class="task-row">暂无任务。</div>';
    return;
  }

  const parsedCount = tasks.filter((task) => task.parsed).length;
  const pendingCount = tasks.length - parsedCount;
  const newestTask = tasks[0];
  if (!latestTaskId && newestTask) {
    latestTaskId = newestTask.task_id;
  }
  taskSummaryEl.textContent = `共 ${tasks.length} 个任务，已解析 ${parsedCount}，待解析 ${pendingCount}。最近任务：${newestTask.task_id}`;

  tasksListEl.innerHTML = tasks.map((task) => `
    <button
      type="button"
      class="task-row task-button ${task.task_id === latestTaskId ? "latest-task" : ""}"
      data-task-id="${escapeHtml(task.task_id)}"
      data-parsed="${task.parsed ? "true" : "false"}"
    >
      <span class="task-status ${task.parsed ? "parsed" : "pending"}">${task.parsed ? "已解析" : "待解析"}</span>
      <div class="task-main">
        <div class="task-id">${escapeHtml(task.task_id)}</div>
        <div class="task-meta">
          <span>${escapeHtml(task.last_modified || "时间未知")}</span>
          <span>${formatTaskSize(task.size)}</span>
          <span>${task.task_id === latestTaskId ? "当前关注任务" : "点击切换"}</span>
        </div>
      </div>
    </button>
  `).join("");
}

async function handleTaskSelection(event) {
  const button = event.target.closest("[data-task-id]");
  if (!button) {
    return;
  }

  const taskId = button.dataset.taskId;
  const parsed = button.dataset.parsed === "true";
  latestTaskId = taskId;

  if (!parsed) {
    if (metadataHintEl) {
      metadataHintEl.textContent = `${taskId} 还未解析完成，暂时没有可回填的 metadata。`;
    }
    await refreshTasks({ quiet: true });
    return;
  }

  const previous = metadataHintEl ? metadataHintEl.textContent : "";
  if (metadataHintEl) {
    metadataHintEl.textContent = `正在读取 ${taskId} 的解析详情...`;
  }

  try {
    const response = await fetch(`${API_BASE}/tasks/${encodeURIComponent(taskId)}`);
    const data = await readJson(response);
    if (!response.ok) {
      throw new Error(data.error || "读取任务详情失败。");
    }
    data._taskContextSource = data.metadata ? "history-backfill" : "task-only";
    applyTaskMetadata(data);
    await refreshTasks({ quiet: true });
  } catch (error) {
    if (metadataHintEl) {
      metadataHintEl.textContent = previous || `读取任务详情失败：${cleanErrorMessage(error.message)}`;
    }
  }
}

function setBusy(button, busy, busyLabel = "处理中...") {
  if (!button) {
    return;
  }
  if (!button.dataset.label) {
    button.dataset.label = button.textContent;
  }
  button.disabled = busy;
  button.textContent = busy ? busyLabel : button.dataset.label;
}

async function readJson(response) {
  const text = await response.text();
  if (!text) {
    return {};
  }
  try {
    return JSON.parse(text);
  } catch {
    return { error: text };
  }
}

function clean(value) {
  const text = String(value || "").trim();
  return text || undefined;
}

function cleanErrorMessage(message) {
  const text = String(message || "未知错误").trim();
  return text.replace(/^Upload failed:\s*/i, "").replace(/^上传失败：\s*/, "");
}

function buildStatusText(verification, traceId) {
  const status = verification.status ? `校验 ${verification.status}` : "检索完成";
  return traceId ? `${status} | trace ${traceId}` : status;
}

function renderVerificationSummary(verification, traceId) {
  const issues = Array.isArray(verification.issues) ? verification.issues : [];
  const confidence = typeof verification.confidence === "number"
    ? verification.confidence.toFixed(3)
    : "n/a";
  const risk = verification.max_risk_level || "normal";
  const issueText = issues.length === 0
    ? "无规则告警"
    : issues.map((issue) => `${issue.severity}:${issue.code}`).join(" | ");

  return `
    <section class="verification-card">
      <div class="verification-top">
        <strong>证据校验</strong>
        <span class="verification-status status-${escapeHtml(verification.status || "unknown")}">${escapeHtml(verification.status || "unknown")}</span>
      </div>
      <div class="verification-grid">
        <span>confidence ${escapeHtml(confidence)}</span>
        <span>risk ${escapeHtml(risk)}</span>
        <span>evidence ${escapeHtml(verification.evidence_count ?? 0)}</span>
        <span>${traceId ? `trace ${escapeHtml(traceId)}` : "trace n/a"}</span>
      </div>
      <div class="verification-issues">${escapeHtml(issueText)}</div>
    </section>
  `;
}

function formatFileSize(size) {
  if (!Number.isFinite(size)) {
    return "大小未知";
  }
  if (size < 1024) {
    return `${size} B`;
  }
  if (size < 1024 * 1024) {
    return `${(size / 1024).toFixed(1)} KB`;
  }
  return `${(size / (1024 * 1024)).toFixed(2)} MB`;
}

function formatTaskSize(size) {
  return Number.isFinite(size) ? `报告 ${formatFileSize(size)}` : "报告大小未知";
}

function formatPageRange(start, end) {
  const pageStart = String(start ?? "?");
  const pageEnd = String(end ?? pageStart);
  return pageStart === pageEnd ? `第 ${escapeHtml(pageStart)} 页` : `第 ${escapeHtml(pageStart)}-${escapeHtml(pageEnd)} 页`;
}

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

refreshTasks({ quiet: true });
