const API_BASE = "http://127.0.0.1:8080";

const form = document.querySelector("#query-form");
const uploadForm = document.querySelector("#upload-form");
const parseButton = document.querySelector("#parse-button");
const syncButton = document.querySelector("#sync-button");
const tasksButton = document.querySelector("#tasks-button");
const statusEl = document.querySelector("#status");
const uploadStatusEl = document.querySelector("#upload-status");
const tasksListEl = document.querySelector("#tasks-list");
const resultsEl = document.querySelector("#results");
const countEl = document.querySelector("#result-count");

const MAX_UPLOAD_SIZE_MB = 50;
const MAX_UPLOAD_SIZE_BYTES = MAX_UPLOAD_SIZE_MB * 1024 * 1024;

uploadForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const fileInput = document.querySelector("#material-file");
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
    uploadStatusEl.textContent = `上传成功：${data.source_uri}。请等待几秒，然后点击“解析最新任务”和“同步云端 chunks”。`;
    await refreshTasks({ quiet: true });
  } catch (error) {
    uploadStatusEl.textContent = `上传失败：${cleanErrorMessage(error.message)}`;
  }
});

syncButton.addEventListener("click", async () => {
  uploadStatusEl.textContent = "正在同步云端 chunks...";
  try {
    const response = await fetch(`${API_BASE}/sync`, { method: "POST" });
    const data = await readJson(response);
    if (!response.ok) {
      throw new Error(data.error || "同步失败。");
    }
    uploadStatusEl.textContent = `同步完成：已加载 ${data.chunk_count} 个 chunks。`;
  } catch (error) {
    uploadStatusEl.textContent = `同步失败：${cleanErrorMessage(error.message)}`;
  }
});

parseButton.addEventListener("click", async () => {
  uploadStatusEl.textContent = "正在解析最新导入任务...";
  try {
    const response = await fetch(`${API_BASE}/parse-latest`, { method: "POST" });
    const data = await readJson(response);
    if (!response.ok) {
      throw new Error(data.error || "解析失败。");
    }
    uploadStatusEl.textContent = `解析完成：${data.chunk_count} 个 chunks，状态 ${data.status}。现在请点击“同步云端 chunks”。`;
    await refreshTasks({ quiet: true });
  } catch (error) {
    uploadStatusEl.textContent = `解析失败：${cleanErrorMessage(error.message)}`;
  }
});

tasksButton.addEventListener("click", () => refreshTasks());

async function refreshTasks(options = {}) {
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
    tasksListEl.textContent = `读取任务失败：${cleanErrorMessage(error.message)}`;
  }
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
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
    renderResults(data.evidence || []);
    statusEl.textContent = "检索完成";
  } catch (error) {
    statusEl.textContent = "API 未连接或查询失败";
    resultsEl.innerHTML = `<div class="empty">${escapeHtml(cleanErrorMessage(error.message))}</div>`;
    countEl.textContent = "0 条证据";
  }
});

function renderResults(evidence) {
  countEl.textContent = `${evidence.length} 条证据`;
  if (evidence.length === 0) {
    resultsEl.innerHTML = '<div class="empty">没有找到可靠证据。</div>';
    return;
  }

  resultsEl.innerHTML = evidence.map((item) => `
    <article class="evidence">
      <div class="evidence-top">
        <span class="chunk-type">${escapeHtml(item.chunk_type)}</span>
        <span>score ${Number(item.score).toFixed(3)}</span>
      </div>
      <div class="evidence-text">${escapeHtml(item.text)}</div>
      <div class="source">
        ${escapeHtml(item.source_file)} | 第 ${escapeHtml(item.page_start)} 页
        | ${escapeHtml([item.brand, item.year, item.model, item.engine].filter(Boolean).join(" / "))}
      </div>
    </article>
  `).join("");
}

function renderTasks(tasks) {
  if (tasks.length === 0) {
    tasksListEl.innerHTML = '<div class="task-row">暂无任务。</div>';
    return;
  }

  tasksListEl.innerHTML = tasks.map((task) => `
    <div class="task-row">
      <span class="task-status ${task.parsed ? "parsed" : "pending"}">${task.parsed ? "已解析" : "待解析"}</span>
      <span class="task-id">${escapeHtml(task.task_id)}</span>
    </div>
  `).join("");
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

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}
