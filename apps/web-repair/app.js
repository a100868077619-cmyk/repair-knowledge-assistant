import { evaluateDuplicateUploadAction } from "./duplicate-upload.js";

const API_BASE = resolveApiBase();

const form = document.querySelector("#query-form");
const uploadForm = document.querySelector("#upload-form");
const fileInput = document.querySelector("#material-file");
const selectedFileEl = document.querySelector("#selected-file");
const uploadDestinationPreviewEl = document.querySelector("#upload-destination-preview");
const duplicatePanelEl = document.querySelector("#duplicate-panel");
const duplicateCountEl = document.querySelector("#duplicate-count");
const duplicateSelectEl = document.querySelector("#duplicate-select");
const duplicateDetailEl = document.querySelector("#duplicate-detail");
const duplicateContinueButton = document.querySelector("#duplicate-continue-button");
const duplicateReuseButton = document.querySelector("#duplicate-reuse-button");
const duplicateCancelButton = document.querySelector("#duplicate-cancel-button");
const uploadButton = document.querySelector("#upload-button");
const parseButton = document.querySelector("#parse-button");
const syncButton = document.querySelector("#sync-button");
const queryButton = document.querySelector("#query-button");
const tasksButton = document.querySelector("#tasks-button");
const documentsButton = document.querySelector("#documents-button");
const vehicleMatchButton = document.querySelector("#vehicle-match-button");
const applyIntentButton = document.querySelector("#apply-intent-button");
const statusEl = document.querySelector("#status");
const uploadStatusEl = document.querySelector("#upload-status");
const taskSummaryEl = document.querySelector("#task-summary");
const tasksListEl = document.querySelector("#tasks-list");
const documentsSummaryEl = document.querySelector("#documents-summary");
const documentsListEl = document.querySelector("#documents-list");
const documentsBrandInput = document.querySelector("#documents-brand");
const documentsModelInput = document.querySelector("#documents-model");
const documentsSystemInput = document.querySelector("#documents-system");
const documentsDocTypeInput = document.querySelector("#documents-doc-type");
const documentsSearchInput = document.querySelector("#documents-search");
const documentsResetButton = document.querySelector("#documents-reset");
const metadataHintEl = document.querySelector("#metadata-hint");
const intentSuggestionTextEl = document.querySelector("#intent-suggestion-text");
const vehicleCatalogStatusEl = document.querySelector("#vehicle-catalog-status");
const vehicleMatchResultEl = document.querySelector("#vehicle-match-result");
const taskContextEl = document.querySelector("#task-context");
const taskContextBadgeEl = document.querySelector("#task-context-badge");
const taskContextTitleEl = document.querySelector("#task-context-title");
const taskContextFieldsEl = document.querySelector("#task-context-fields");
const resultsEl = document.querySelector("#results");
const countEl = document.querySelector("#result-count");
const imageViewerEl = document.querySelector("#image-viewer");
const imageViewerTitleEl = document.querySelector("#image-viewer-title");
const imageViewerMetaEl = document.querySelector("#image-viewer-meta");
const imageViewerStageEl = document.querySelector("#image-viewer-stage");
const imageViewerImgEl = document.querySelector("#image-viewer-img");
const imageViewerOpenEl = document.querySelector("#image-viewer-open");
const imageViewerCloseButton = document.querySelector("#image-viewer-close");
const imageViewerPrevButton = document.querySelector("#image-viewer-prev");
const imageViewerNextButton = document.querySelector("#image-viewer-next");
const imageViewerZoomInButton = document.querySelector("#image-viewer-zoom-in");
const imageViewerZoomOutButton = document.querySelector("#image-viewer-zoom-out");
const imageViewerCountEl = document.querySelector("#image-viewer-count");
const brandInput = form.querySelector('input[name="brand"]');
const yearInput = form.querySelector('input[name="year"]');
const modelInput = form.querySelector('input[name="model"]');
const engineInput = form.querySelector('input[name="engine"]');
const systemInput = form.querySelector('input[name="system"]');
const docTypeInput = form.querySelector('input[name="doc_type"]');
const dtcInput = form.querySelector('input[name="dtc"]');
const questionInput = form.querySelector('#question');
const recentQueriesEl = document.querySelector("#recent-queries");
const recentQueryChipsEl = document.querySelector("#recent-query-chips");
const clearRecentQueriesButton = document.querySelector("#clear-recent-queries");
const recentQueriesSummaryEl = document.querySelector("#recent-queries-summary");
const uploadBrandOriginInput = uploadForm.querySelector('[name="upload_brand_origin"]');
const uploadBrandInput = uploadForm.querySelector('[name="upload_brand"]');
const uploadFamilyInput = uploadForm.querySelector('[name="upload_family"]');
const uploadModelInput = uploadForm.querySelector('[name="upload_model"]');
const uploadYearInput = uploadForm.querySelector('[name="upload_year"]');
const uploadSystemInput = uploadForm.querySelector('[name="upload_system"]');
const uploadDocTypeInput = uploadForm.querySelector('[name="upload_doc_type"]');
const uploadVersionInput = uploadForm.querySelector('input[name="upload_version"]');
const uploadTitleInput = uploadForm.querySelector('input[name="upload_title"]');

const MAX_UPLOAD_SIZE_MB = 100;
const MAX_UPLOAD_SIZE_BYTES = MAX_UPLOAD_SIZE_MB * 1024 * 1024;
const UI_BUILD_ID = "20261007-full-catalog-v25";
const SUPPORTED_UPLOAD_EXTENSIONS = [".pdf", ".txt", ".md", ".docx", ".csv", ".tsv", ".xlsx", ".jpg", ".jpeg", ".png", ".tif", ".tiff"];
const API_HEALTH_CHECK_INTERVAL_MS = 15000;
const RECENT_QUERY_STORAGE_KEY = "repair-web-recent-queries-v1";
const RECENT_QUERY_LIMIT = 4;
const TASK_DELETE_DETAIL_CACHE = new Map();

let latestTaskId = "";
let latestSuggestedFilters = {};
let uploadSchema = null;
let lastQueryPayload = null;
let lastQueryWasRelaxed = false;
let duplicateCandidates = [];
let duplicateDecision = "none";
let apiHealthTimer = null;
let apiOnline = null;
let imageViewerImages = [];
let imageViewerIndex = 0;
let imageViewerScale = 1;
let imageViewerOffsetX = 0;
let imageViewerOffsetY = 0;
let imageViewerDrag = null;
let recentQueries = [];
let documentLibraryItems = [];

initializeUiState();

fileInput.addEventListener("change", async () => {
  const file = fileInput.files[0];
  resetDuplicatePanel();
  if (!file) {
    selectedFileEl.textContent = "尚未选择文件。";
    updateUploadDestinationPreview({ verifyWithApi: true });
    return;
  }
  selectedFileEl.textContent = `${file.name} | ${formatFileSize(file.size)}`;
  updateUploadDestinationPreview({ verifyWithApi: true });
  await checkUploadDuplicates(file);
});

function initializeUiState() {
  if (window.location.protocol === "file:") {
    const target = `http://127.0.0.1:8000/${window.location.search || ""}${window.location.hash || ""}`;
    window.location.replace(target);
    return;
  }
  document.documentElement.dataset.buildId = UI_BUILD_ID;
  cleanupLegacyServiceWorkers();
  applyQueryParamsToForm();
  loadRecentQueries();
  renderApiStatus({ pending: true });
  startApiHealthPolling();
  loadVehicleCatalogStatus();
  loadUploadSchema();
  refreshDocuments({ quiet: true });
  refreshTasks({ quiet: true });
  updateUploadDestinationPreview();
}

function resolveApiBase() {
  const params = new URLSearchParams(window.location.search);
  const explicitApiBase = params.get("api_base");
  if (explicitApiBase) {
    return String(explicitApiBase).replace(/\/+$/, "");
  }
  const configured = window.REPAIR_API_BASE || "";
  const { protocol, hostname } = window.location;
  const isLocalHost = hostname === "127.0.0.1" || hostname === "localhost";
  if (configured && !(isLocalHost && configured === "/kb/api")) {
    return String(configured).replace(/\/+$/, "");
  }
  if (protocol === "http:" && hostname && hostname !== "127.0.0.1" && hostname !== "localhost") {
    return `${protocol}//${hostname}:8080`;
  }
  const inferredLocalApiBase = inferLocalApiBase(window.location);
  if (inferredLocalApiBase) {
    return inferredLocalApiBase;
  }
  return "http://127.0.0.1:8080";
}

function inferLocalApiBase(location) {
  const { protocol, hostname, port } = location;
  if (protocol !== "http:" || (hostname !== "127.0.0.1" && hostname !== "localhost")) {
    return "";
  }
  const webPort = Number.parseInt(port || "8000", 10);
  if (!Number.isFinite(webPort)) {
    return "";
  }
  if (webPort === 8000) {
    return "http://127.0.0.1:8080";
  }
  if (webPort >= 8010 && webPort <= 8099) {
    return `http://127.0.0.1:${8081 + (webPort - 8010)}`;
  }
  return "";
}

function applyQueryParamsToForm() {
  const params = new URLSearchParams(window.location.search);
  const mappings = [
    [questionInput, "question"],
    [brandInput, "brand"],
    [yearInput, "year"],
    [modelInput, "model"],
    [engineInput, "engine"],
    [systemInput, "system"],
    [docTypeInput, "doc_type"],
    [dtcInput, "dtc"],
  ];
  for (const [input, key] of mappings) {
    if (!input) {
      continue;
    }
    const value = params.get(key);
    if (value) {
      input.value = value;
    }
  }
}

[
  uploadBrandOriginInput,
  uploadBrandInput,
  uploadFamilyInput,
  uploadModelInput,
  uploadSystemInput,
  uploadDocTypeInput,
].forEach((input) => {
  if (input) {
    input.addEventListener("input", handleUploadClassificationChange);
    input.addEventListener("change", handleUploadClassificationChange);
  }
});

if (uploadTitleInput) {
  uploadTitleInput.addEventListener("input", () => {
    if (fileInput.files[0]) {
      checkUploadDuplicates(fileInput.files[0]);
    }
  });
}

function handleUploadClassificationChange() {
  filterUploadBrandOptions();
  filterUploadFamilyOptions();
  filterUploadModelOptions();
  updateUploadDestinationPreview({ verifyWithApi: true });
}

uploadForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const file = fileInput.files[0];

  if (!file) {
    uploadStatusEl.textContent = "请先选择一个支持的汽修资料文件。";
    return;
  }

  const lowerName = file.name.toLowerCase();
  if (!SUPPORTED_UPLOAD_EXTENSIONS.some((suffix) => lowerName.endsWith(suffix))) {
    uploadStatusEl.textContent = "当前支持：PDF、TXT、MD、DOCX、CSV、TSV、XLSX、JPG、PNG、TIFF。";
    return;
  }

  if (file.size > MAX_UPLOAD_SIZE_BYTES) {
    uploadStatusEl.textContent = `文件太大。当前 MVP 限制为 ${MAX_UPLOAD_SIZE_MB}MB。`;
    return;
  }

  const duplicateAction = evaluateDuplicateUploadAction({
    hasFile: Boolean(file),
    duplicateDecision,
    duplicateCandidates,
    selectedCandidate: selectedDuplicateCandidate(),
  });
  if (duplicateAction.action === "cancelled" || duplicateAction.action === "blocked") {
    uploadStatusEl.textContent = duplicateAction.message;
    return;
  }
  if (duplicateAction.action === "reuse") {
    uploadStatusEl.textContent = duplicateAction.message;
    return;
  }

  setBusy(uploadButton, true, "上传中...");
  const directory = buildUploadDirectoryPreview();
  uploadStatusEl.textContent = `正在上传 ${file.name} 到 OSS：${directory}/ ...`;
  const body = new FormData();
  body.append("file", file);
  appendIfPresent(body, "brand", selectedSlug(uploadBrandInput));
  appendIfPresent(body, "brand_label", fieldValue(uploadBrandInput));
  appendIfPresent(body, "family", selectedSlug(uploadFamilyInput));
  appendIfPresent(body, "family_label", fieldValue(uploadFamilyInput));
  appendIfPresent(body, "model", selectedSlug(uploadModelInput));
  appendIfPresent(body, "model_label", fieldValue(uploadModelInput));
  appendIfPresent(body, "year", fieldValue(uploadYearInput));
  appendIfPresent(body, "system", selectedSlug(uploadSystemInput));
  appendIfPresent(body, "system_label", fieldValue(uploadSystemInput));
  appendIfPresent(body, "doc_type", selectedSlug(uploadDocTypeInput));
  appendIfPresent(body, "doc_type_label", fieldValue(uploadDocTypeInput));
  appendIfPresent(body, "version", fieldValue(uploadVersionInput));
  appendIfPresent(body, "title", fieldValue(uploadTitleInput));

  const controller = new AbortController();
  const timeoutId = window.setTimeout(() => controller.abort(), 60000);
  try {
    const response = await fetch(`${API_BASE}/upload`, {
      method: "POST",
      body,
      signal: controller.signal,
    });
    const data = await readJson(response);
    if (!response.ok) {
      throw new Error(data.error || "上传失败。");
    }
    latestTaskId = "";
    const documentText = data.document_registry && data.document_registry.title
      ? `已登记资料：${data.document_registry.title}。`
      : "";
    uploadStatusEl.textContent = `上传成功：${data.source_uri}。${documentText}现在可以点击“解析最新任务”。`;
    await refreshTasks({ quiet: true });
  } catch (error) {
    const timeoutMessage = error && error.name === "AbortError"
      ? "上传超过 60 秒未返回。请检查 OSS/阿里云 CLI 是否卡住，或刷新任务列表确认是否已实际上传。"
      : cleanErrorMessage(error.message);
    uploadStatusEl.textContent = `上传失败：${timeoutMessage}`;
  } finally {
    window.clearTimeout(timeoutId);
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
  uploadStatusEl.textContent = "正在解析最新导入任务：优先走纯文本快通道，必要时才会补 OCR ...";
  try {
    const response = await fetch(`${API_BASE}/parse-latest`, { method: "POST" });
    const data = await readJson(response);
    if (!response.ok) {
      throw new Error(data.error || "解析失败。");
    }
    latestTaskId = data.task_id || latestTaskId;
    data._taskContextSource = "latest-parse";
    applyTaskMetadata(data);
    const parseSummary = buildParseSummary(data);
    const cacheText = data.parse_cache === "hit" ? "复用本地已解析结果。" : "";
    uploadStatusEl.textContent = `解析完成：${data.chunk_count} 个 chunks，状态 ${data.status}。${cacheText}${parseSummary} 现在请点击“同步云端 chunks”。`;
    await refreshTasks({ quiet: true });
  } catch (error) {
    uploadStatusEl.textContent = `解析失败：${cleanErrorMessage(error.message)}`;
  } finally {
    setBusy(parseButton, false);
  }
});

tasksButton.addEventListener("click", () => refreshTasks());
if (documentsButton) {
  documentsButton.addEventListener("click", () => refreshDocuments());
}
tasksListEl.addEventListener("click", handleTaskSelection);
if (documentsListEl) {
  documentsListEl.addEventListener("click", handleDocumentLibraryClick);
}
[
  documentsSearchInput,
  documentsBrandInput,
  documentsModelInput,
  documentsSystemInput,
  documentsDocTypeInput,
].forEach((input) => {
  if (input) {
    input.addEventListener("change", renderFilteredDocumentLibrary);
    if (input.tagName === "INPUT") {
      input.addEventListener("input", renderFilteredDocumentLibrary);
    }
  }
});
if (documentsResetButton) {
  documentsResetButton.addEventListener("click", resetDocumentLibraryFilters);
}
if (recentQueryChipsEl) {
  recentQueryChipsEl.addEventListener("click", handleRecentQueryClick);
}
if (clearRecentQueriesButton) {
  clearRecentQueriesButton.addEventListener("click", clearRecentQueries);
}
if (vehicleMatchButton) {
  vehicleMatchButton.addEventListener("click", matchVehicleFromQuestion);
}
if (applyIntentButton) {
  applyIntentButton.addEventListener("click", applyLatestSuggestedFilters);
}
if (duplicateSelectEl) {
  duplicateSelectEl.addEventListener("change", renderSelectedDuplicate);
}
if (duplicateContinueButton) {
  duplicateContinueButton.addEventListener("click", () => {
    duplicateDecision = "continue";
    uploadStatusEl.textContent = "已选择继续上传新版本。";
  });
}
if (duplicateReuseButton) {
  duplicateReuseButton.addEventListener("click", () => {
    duplicateDecision = "reuse";
    const selected = selectedDuplicateCandidate();
    if (selected) {
      uploadStatusEl.textContent = `已选择复用已有资料：${selected.title || selected.source_file || selected.document_id}。不会重复上传 OSS。`;
    }
  });
}
if (duplicateCancelButton) {
  duplicateCancelButton.addEventListener("click", () => {
    duplicateDecision = "cancel";
    if (fileInput) {
      fileInput.value = "";
    }
    selectedFileEl.textContent = "尚未选择文件。";
    uploadStatusEl.textContent = "已取消本次上传。";
    resetDuplicatePanel();
    updateUploadDestinationPreview({ verifyWithApi: true });
  });
}
if (imageViewerCloseButton) {
  imageViewerCloseButton.addEventListener("click", closeImageViewer);
}
if (imageViewerPrevButton) {
  imageViewerPrevButton.addEventListener("click", () => moveImageViewer(-1));
}
if (imageViewerNextButton) {
  imageViewerNextButton.addEventListener("click", () => moveImageViewer(1));
}
if (imageViewerZoomInButton) {
  imageViewerZoomInButton.addEventListener("click", () => zoomImageViewer(0.35));
}
if (imageViewerZoomOutButton) {
  imageViewerZoomOutButton.addEventListener("click", () => zoomImageViewer(-0.35));
}
if (imageViewerImgEl) {
  imageViewerImgEl.addEventListener("pointerdown", startImageViewerDrag);
  imageViewerImgEl.addEventListener("pointermove", dragImageViewer);
  imageViewerImgEl.addEventListener("pointerup", endImageViewerDrag);
  imageViewerImgEl.addEventListener("pointercancel", endImageViewerDrag);
  imageViewerImgEl.addEventListener("dblclick", () => zoomImageViewer(imageViewerScale > 1 ? -2 : 1));
}
document.addEventListener("keydown", (event) => {
  if (!imageViewerEl || imageViewerEl.hidden) {
    return;
  }
  if (event.key === "Escape") {
    closeImageViewer();
  } else if (event.key === "ArrowLeft") {
    moveImageViewer(-1);
  } else if (event.key === "ArrowRight") {
    moveImageViewer(1);
  }
});

async function loadVehicleCatalogStatus() {
  if (!vehicleCatalogStatusEl) {
    return;
  }
  try {
    const [catalogResponse, sourceResponse] = await Promise.all([
      fetch(`${API_BASE}/catalog/vehicles`),
      fetch(`${API_BASE}/catalog/source-status`),
    ]);
    const data = await readJson(catalogResponse);
    const sourceData = await readJson(sourceResponse);
    if (!catalogResponse.ok) {
      throw new Error(data.error || "读取车型目录失败。");
    }
    const counts = data.counts || {};
    const isFullScope = data.scope === "all_fuel_types";
    const scopeLabel = isFullScope ? "CN 全品牌目录" : "CN 新能源目录";
    const catalogTitleEl = document.querySelector("#vehicle-catalog-title");
    if (catalogTitleEl) {
      catalogTitleEl.textContent = isFullScope ? "车型目录（全品牌）" : "新能源车型目录";
    }
    const vehicleSource = sourceData && sourceData.vehicle_catalog ? sourceData.vehicle_catalog.source : "unknown";
    const repairSource = sourceData && sourceData.repair_catalog ? sourceData.repair_catalog.source : "unknown";
    vehicleCatalogStatusEl.textContent = `${scopeLabel}：${counts.brands || 0} 个品牌，${counts.series || 0} 个车系，${counts.models || 0} 个车型。来源：vehicle=${vehicleSource} / repair=${repairSource}`;
  } catch (error) {
    vehicleCatalogStatusEl.textContent = `车型目录不可用：${cleanErrorMessage(error.message)}`;
  }
}

async function loadUploadSchema() {
  try {
    const response = await fetch(`${API_BASE}/catalog/upload-schema`);
    const data = await readJson(response);
    if (!response.ok) {
      throw new Error(data.error || "读取上传目录失败。");
    }
    uploadSchema = data;
    applyUploadSchema(data);
  } catch (error) {
    uploadSchema = null;
    uploadStatusEl.textContent = buildLocalApiRecoveryMessage(
      "上传目录加载失败",
      cleanErrorMessage(error.message),
    );
  } finally {
    filterUploadModelOptions();
    updateUploadDestinationPreview({ verifyWithApi: true });
  }
}

async function checkUploadDuplicates(file) {
  if (!file || !duplicatePanelEl) {
    return;
  }
  try {
    const response = await fetch(`${API_BASE}/upload/duplicates`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        filename: file.name,
        size: file.size,
        title: fieldValue(uploadTitleInput),
      }),
    });
    const data = await readJson(response);
    if (!response.ok) {
      throw new Error(data.error || "重复资料检查失败。");
    }
    duplicateCandidates = Array.isArray(data.duplicates) ? data.duplicates : [];
    renderDuplicatePanel();
  } catch (error) {
    duplicateCandidates = [];
    duplicateDecision = "none";
    if (duplicatePanelEl) {
      duplicatePanelEl.hidden = true;
    }
    uploadStatusEl.textContent = `重复资料检查失败：${cleanErrorMessage(error.message)}。仍可继续上传。`;
  }
}

function renderDuplicatePanel() {
  if (!duplicatePanelEl || !duplicateSelectEl) {
    return;
  }
  if (duplicateCandidates.length === 0) {
    duplicatePanelEl.hidden = true;
    duplicateDecision = "none";
    uploadStatusEl.textContent = "未发现同名或同大小的历史资料，可以正常上传。";
    return;
  }
  duplicateDecision = "none";
  duplicatePanelEl.hidden = false;
  if (duplicateCountEl) {
    duplicateCountEl.textContent = `${duplicateCandidates.length} 条`;
  }
  duplicateSelectEl.innerHTML = duplicateCandidates.map((item, index) => `
    <option value="${index}">
      ${escapeHtml(duplicateOptionLabel(item))}
    </option>
  `).join("");
  renderSelectedDuplicate();
  uploadStatusEl.textContent = "发现可能重复资料，请选择继续上传新版本、复用已有资料或取消。";
}

function renderSelectedDuplicate() {
  if (!duplicateDetailEl) {
    return;
  }
  const item = selectedDuplicateCandidate();
  if (!item) {
    duplicateDetailEl.textContent = "";
    return;
  }
  const meta = [
    item.brand,
    item.model,
    item.year,
    item.system,
    item.doc_type,
    item.review_status,
  ].filter(Boolean).join(" / ");
  duplicateDetailEl.innerHTML = `
    <strong>${escapeHtml(item.title || item.source_file || item.document_id || "历史资料")}</strong>
    <span>${escapeHtml(meta || "资料归属待确认")}</span>
    <span>${escapeHtml(formatFileSize(item.file_size_bytes))} | ${escapeHtml((item.match_reasons || []).join("，"))}</span>
  `;
}

function selectedDuplicateCandidate() {
  if (!duplicateSelectEl || duplicateCandidates.length === 0) {
    return null;
  }
  const index = Number(duplicateSelectEl.value || 0);
  return duplicateCandidates[index] || duplicateCandidates[0] || null;
}

function duplicateOptionLabel(item) {
  const title = item.title || item.source_file || item.document_id || "历史资料";
  const size = formatFileSize(Number(item.file_size_bytes));
  const reasons = Array.isArray(item.match_reasons) ? item.match_reasons.join("，") : "";
  return `${title} | ${size}${reasons ? ` | ${reasons}` : ""}`;
}

function resetDuplicatePanel() {
  duplicateCandidates = [];
  duplicateDecision = "none";
  if (duplicatePanelEl) {
    duplicatePanelEl.hidden = true;
  }
  if (duplicateSelectEl) {
    duplicateSelectEl.innerHTML = "";
  }
  if (duplicateDetailEl) {
    duplicateDetailEl.textContent = "";
  }
  if (duplicateCountEl) {
    duplicateCountEl.textContent = "0 条";
  }
}

function applyUploadSchema(schema) {
  fillSelectOptions(uploadBrandOriginInput, schema.brand_origins || [], "全部品牌来源");
  fillSelectOptions(uploadBrandInput, schema.brands || [], "请选择品牌", (item, option) => {
    if (item.origin) {
      option.dataset.origin = item.origin;
    }
    if (Array.isArray(item.vehicle_classes)) {
      option.dataset.vehicleClasses = item.vehicle_classes.join(",");
    }
  });
  fillSelectOptions(uploadFamilyInput, schema.families || [], "请选择车型家族", (item, option) => {
    if (item.brand) {
      option.dataset.brand = item.brand;
    }
    if (item.brand_slug) {
      option.dataset.brandSlug = item.brand_slug;
    }
    if (item.origin) {
      option.dataset.origin = item.origin;
    }
    if (Array.isArray(item.vehicle_classes)) {
      option.dataset.vehicleClasses = item.vehicle_classes.join(",");
    }
  });
  fillSelectOptions(uploadModelInput, schema.models || [], "请选择车系", (item, option) => {
    if (item.brand) {
      option.dataset.brand = item.brand;
    }
    if (item.family) {
      option.dataset.family = item.family;
    }
    if (item.brand_slug) {
      option.dataset.brandSlug = item.brand_slug;
    }
    if (item.family_slug) {
      option.dataset.familySlug = item.family_slug;
    }
    if (item.origin) {
      option.dataset.origin = item.origin;
    }
  });
  fillSelectOptions(uploadSystemInput, schema.systems || [], "请选择系统");
  fillSelectOptions(uploadDocTypeInput, schema.doc_types || [], "请选择文档类型");
  fillSelectOptions(uploadYearInput, (schema.years || []).map((year) => ({
    label: String(year),
    value: String(year),
    slug: String(year),
  })), "请选择年份");
}

function fillSelectOptions(select, items, placeholder, decorateOption) {
  if (!select) {
    return;
  }
  select.innerHTML = "";
  const first = document.createElement("option");
  first.value = "";
  first.textContent = placeholder;
  select.appendChild(first);

  for (const item of items) {
    const option = document.createElement("option");
    option.value = item.value || "";
    option.textContent = item.label || option.value;
    if (item.slug) {
      option.dataset.slug = item.slug;
    }
    if (decorateOption) {
      decorateOption(item, option);
    }
    select.appendChild(option);
  }
}

async function matchVehicleFromQuestion() {
  const query = questionInput ? questionInput.value.trim() : "";
  if (!query) {
    if (vehicleMatchResultEl) {
      vehicleMatchResultEl.textContent = "请先输入包含车型的问题。";
    }
    return;
  }

  setBusy(vehicleMatchButton, true, "识别中...");
  if (vehicleMatchResultEl) {
    vehicleMatchResultEl.textContent = "正在根据问题匹配车型目录...";
  }

  try {
    const response = await fetch(`${API_BASE}/catalog/vehicles/match`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ query }),
    });
    const data = await readJson(response);
    if (!response.ok) {
      throw new Error(data.error || "车型识别失败。");
    }
    applyVehicleMatch(data);
  } catch (error) {
    if (vehicleMatchResultEl) {
      vehicleMatchResultEl.textContent = `车型识别失败：${cleanErrorMessage(error.message)}`;
    }
  } finally {
    setBusy(vehicleMatchButton, false);
  }
}

function applyVehicleMatch(data) {
  const intent = data.vehicle_intent || {};
  const best = intent.best || {};
  const filters = data.suggested_filters || {};

  if (!intent.matched) {
    if (vehicleMatchResultEl) {
      vehicleMatchResultEl.textContent = "未从问题中识别出车型目录项。";
    }
    return;
  }

  if (filters.brand && brandInput) {
    brandInput.value = filters.brand;
  }
  if (filters.model && modelInput) {
    modelInput.value = filters.model;
  }

  const parts = [
    best.group_name_cn,
    best.brand_name_cn,
    best.series_name_cn,
    best.model_name_cn,
    best.energy_type,
  ].filter(Boolean);
  if (vehicleMatchResultEl) {
    vehicleMatchResultEl.textContent = `已识别：${parts.join(" / ")}。已回填品牌和车型查询条件。`;
  }
}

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

async function refreshDocuments(options = {}) {
  if (!documentsListEl || !documentsSummaryEl) {
    return;
  }
  setBusy(documentsButton, true, "刷新中...");
  if (!options.quiet) {
    documentsListEl.textContent = "正在读取资料目录...";
  }
  try {
    const response = await fetch(`${API_BASE}/documents`);
    const data = await readJson(response);
    if (!response.ok) {
      throw new Error(data.error || "读取资料目录失败。");
    }
    renderDocumentLibrary(data);
  } catch (error) {
    documentsSummaryEl.textContent = "资料目录读取失败。";
    documentsListEl.textContent = `读取资料目录失败：${cleanErrorMessage(error.message)}`;
  } finally {
    setBusy(documentsButton, false);
  }
}

async function checkApiHealth(options = {}) {
  const quiet = Boolean(options.quiet);
  if (!quiet) {
    renderApiStatus({ pending: true });
  }

  try {
    const response = await fetch(`${API_BASE}/health`, {
      method: "GET",
      cache: "no-store",
    });
    const data = await readJson(response);
    if (!response.ok) {
      throw new Error(data.error || `HTTP ${response.status}`);
    }
    apiOnline = true;
    renderApiStatus({
      online: true,
      chunkCount: data.chunk_count,
    });
    return true;
  } catch (error) {
    apiOnline = false;
    renderApiStatus({
      online: false,
      error: cleanErrorMessage(error.message),
    });
    return false;
  }
}

function startApiHealthPolling() {
  if (apiHealthTimer) {
    window.clearInterval(apiHealthTimer);
  }
  checkApiHealth();
  apiHealthTimer = window.setInterval(() => {
    checkApiHealth({ quiet: true });
  }, API_HEALTH_CHECK_INTERVAL_MS);
}

function renderApiStatus({ online = false, pending = false, error = "", chunkCount = null } = {}) {
  if (!statusEl) {
    return;
  }
  if (pending) {
    statusEl.textContent = `API 检查中：${API_BASE}/health`;
    return;
  }
  if (online) {
    const countText = Number.isFinite(chunkCount) ? `，已加载 ${chunkCount} 个 chunks` : "";
    statusEl.textContent = `API 在线：${API_BASE}${countText}`;
    return;
  }
  const suffix = error ? `。${error}` : "";
  const publicSite = window.location.hostname && window.location.hostname !== "127.0.0.1" && window.location.hostname !== "localhost";
  statusEl.textContent = publicSite
    ? `API 未连接：服务器接口暂时不可用，请稍后刷新重试${suffix}`
    : buildLocalApiRecoveryMessage("API 未连接", error);
}

async function cleanupLegacyServiceWorkers() {
  if (!("serviceWorker" in navigator)) {
    return;
  }
  try {
    const registrations = await navigator.serviceWorker.getRegistrations();
    await Promise.all(registrations.map(async (registration) => {
      const scriptUrl = registration.active && registration.active.scriptURL
        ? registration.active.scriptURL
        : registration.waiting && registration.waiting.scriptURL
          ? registration.waiting.scriptURL
          : registration.installing && registration.installing.scriptURL
            ? registration.installing.scriptURL
            : "";
      if (!scriptUrl) {
        return;
      }
      if (!scriptUrl.includes("/sw.js")) {
        return;
      }
      await registration.update().catch(() => null);
    }));
  } catch (_) {
    // Ignore service-worker cleanup failures; the page can still run normally.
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
    auto_override_filters: true,
    auto_relax_filters: true,
    top_k: 5,
  };
  lastQueryPayload = payload;
  saveRecentQuery(payload.question);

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
    lastQueryWasRelaxed = Boolean(data.relaxed_from_filters);
    if (data.query_clarification && data.query_clarification.need_clarification && data.query_clarification.message) {
      statusEl.textContent = data.query_clarification.message;
    }
    updateIntentSuggestions(data.query_intent || {}, data.suggested_filters || {});
    renderResults(
      data.evidence || [],
      data.verification || {},
      data.trace_id,
      data.material_units || [],
      data.query_clarification || null,
    );
    if (!(data.query_clarification && data.query_clarification.need_clarification)) {
      statusEl.textContent = buildStatusText(data.verification || {}, data.trace_id);
    }
  } catch (error) {
    const message = cleanErrorMessage(error.message);
    if (/503/.test(message)) {
      statusEl.textContent = `上游返回 503：${message}`;
    } else {
      statusEl.textContent = `API 未连接或查询失败：${message}`;
    }
    resultsEl.innerHTML = `<div class="empty">${escapeHtml(cleanErrorMessage(error.message))}</div>`;
    countEl.textContent = "0 条资料";
  } finally {
    setBusy(queryButton, false);
  }
});

function updateIntentSuggestions(queryIntent, suggestedFilters) {
  latestSuggestedFilters = suggestedFilters && typeof suggestedFilters === "object"
    ? suggestedFilters
    : {};
  const labels = suggestedFilterLabels(latestSuggestedFilters);
  const confidence = typeof queryIntent.confidence === "number"
    ? queryIntent.confidence.toFixed(2)
    : "n/a";

  if (intentSuggestionTextEl) {
    intentSuggestionTextEl.textContent = labels.length > 0
      ? `建议：${labels.join("，")} | intent confidence ${confidence}`
      : `暂无可应用建议 | intent confidence ${confidence}`;
  }
  if (applyIntentButton) {
    applyIntentButton.disabled = labels.length === 0;
  }
}

function applyLatestSuggestedFilters() {
  const applied = applyFiltersToInputs(latestSuggestedFilters);
  if (intentSuggestionTextEl) {
    intentSuggestionTextEl.textContent = applied.length > 0
      ? `已应用建议：${applied.join("，")}`
      : "暂无可应用建议。";
  }
}

function loadRecentQueries() {
  recentQueries = readRecentQueriesFromStorage();
  renderRecentQueries();
}

function readRecentQueriesFromStorage() {
  try {
    const raw = window.localStorage.getItem(RECENT_QUERY_STORAGE_KEY);
    if (!raw) {
      return [];
    }
    const parsed = JSON.parse(raw);
    if (!Array.isArray(parsed)) {
      return [];
    }
    return parsed
      .map((value) => String(value || "").trim())
      .filter(Boolean)
      .slice(0, RECENT_QUERY_LIMIT);
  } catch {
    return [];
  }
}

function saveRecentQuery(query) {
  const text = String(query || "").trim();
  if (!text) {
    return;
  }
  recentQueries = [
    text,
    ...recentQueries.filter((item) => item !== text),
  ].slice(0, RECENT_QUERY_LIMIT);
  persistRecentQueries();
  renderRecentQueries();
}

function persistRecentQueries() {
  try {
    window.localStorage.setItem(RECENT_QUERY_STORAGE_KEY, JSON.stringify(recentQueries));
  } catch {
    return;
  }
}

function clearRecentQueries() {
  recentQueries = [];
  try {
    window.localStorage.removeItem(RECENT_QUERY_STORAGE_KEY);
  } catch {
    return;
  } finally {
    renderRecentQueries();
  }
}

function renderRecentQueries() {
  if (!recentQueriesEl || !recentQueryChipsEl) {
    return;
  }
  if (recentQueries.length === 0) {
    recentQueriesEl.hidden = true;
    recentQueriesEl.open = false;
    recentQueryChipsEl.innerHTML = "";
    return;
  }
  recentQueriesEl.hidden = false;
  if (recentQueriesSummaryEl) {
    recentQueriesSummaryEl.textContent = `最近查询（${recentQueries.length}）`;
  }
  recentQueryChipsEl.innerHTML = recentQueries.map((query) => `
    <button type="button" class="query-chip recent-query-chip" data-query="${escapeHtml(query)}">
      ${escapeHtml(query)}
    </button>
  `).join("");
}

function handleRecentQueryClick(event) {
  const button = event.target.closest("[data-query]");
  if (!button || !questionInput) {
    return;
  }
  const query = button.dataset.query || "";
  questionInput.value = query;
  questionInput.focus();
}

function applyFiltersToInputs(filters) {
  const fields = {
    brand: brandInput,
    model: modelInput,
    system: systemInput,
  };
  const applied = [];
  for (const [key, input] of Object.entries(fields)) {
    const value = filters && filters[key];
    if (!input || !value) {
      continue;
    }
    input.value = value;
    applied.push(filterLabel(key, value));
  }
  return applied;
}

function suggestedFilterLabels(filters) {
  return Object.entries(filters || {})
    .filter(([, value]) => value)
    .map(([key, value]) => filterLabel(key, value));
}

function filterLabel(key, value) {
  const names = {
    brand: "品牌",
    model: "车型",
    system: "系统",
  };
  return `${names[key] || key} ${value}`;
}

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
    const parseSummary = buildParseSummary(task);
    if (parseSummary) {
      lines.push(`解析信息：${parseSummary}`);
    }
    taskContextFieldsEl.textContent = lines.join(" | ");
  }
}

function buildParseSummary(task) {
  if (!task || typeof task !== "object") {
    return "";
  }
  const profile = task.parse_profile && typeof task.parse_profile === "object"
    ? task.parse_profile
    : task.metadata && task.metadata.parse_profile && typeof task.metadata.parse_profile === "object"
      ? task.metadata.parse_profile
      : {};
  const mode = String(profile.mode || "").trim();
  const elapsed = Number(task.parse_elapsed_seconds);
  const parts = [];

  if (mode) {
    parts.push(parseModeLabel(mode));
  }
  if (Number.isFinite(elapsed) && elapsed >= 0) {
    parts.push(`耗时 ${elapsed.toFixed(1)} 秒`);
  }
  if (task.parse_cache === "hit") {
    parts.push("本地缓存命中");
  }
  return parts.join("，");
}

function parseModeLabel(mode) {
  const labels = {
    text_fast_path: "纯文本快通道",
    text_extract_only: "文本解析",
    text_plus_ocr_fallback: "文本解析 + OCR补页",
    ocr_primary: "OCR主导解析",
  };
  return labels[mode] || mode;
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

function renderResults(evidence, verification = {}, traceId = "", materialUnits = [], clarification = null) {
  countEl.textContent = evidence.length > 0 ? `${evidence.length} 条资料` : "暂无资料";
  const clarificationCard = renderClarification(clarification);
  if (evidence.length === 0) {
    resultsEl.innerHTML = clarificationCard || `<div class="empty compact-empty">暂未找到相关资料。</div>`;
    return;
  }

  resultsEl.innerHTML = `
    ${clarificationCard}
    ${evidence.map((item) => `
    <article class="evidence page-result">
      <div class="page-result-top">
        <div>
          <strong>${escapeHtml(resultTitle(item))}</strong>
          <span>${escapeHtml(resultMeta(item))}</span>
        </div>
        <b>${escapeHtml(formatPageRange(item.page_start, item.page_end))}</b>
      </div>
      ${renderDocumentLink(item.document || documentFromEvidence(item), item)}
      ${renderPageImages(item.page_images || [])}
      ${renderPageImageNotice(item.page_image_notice)}
      ${renderEvidenceText(item.text)}
      <div class="source source-clean">
        ${escapeHtml(item.source_file || "未知来源")}
      </div>
    </article>
    `).join("")}
  `;
}

function resultTitle(item) {
  const documentTitle = item.document && item.document.title;
  if (documentTitle) {
    return documentTitle;
  }
  return item.source_file || "维修资料页面";
}

function resultMeta(item) {
  const document = item.document || {};
  const parts = [
    document.brand || item.brand,
    document.model || item.model,
    document.year || item.year,
    document.system || item.system,
  ].filter(Boolean);
  return parts.length > 0 ? parts.join(" / ") : "资料归属待确认";
}

function renderEvidenceText(text) {
  const summary = String(text || "").trim();
  if (!summary) {
    return "";
  }
  return `<div class="evidence-summary"><strong>识别到的文字摘要</strong><div>${escapeHtml(summary)}</div></div>`;
}

function renderClarification(clarification) {
  if (!clarification || !clarification.need_clarification || !clarification.message) {
    return "";
  }
  const chips = [
    { label: "多媒体", value: "multimedia" },
    { label: "车身电气", value: "electrical" },
    { label: "防盗系统", value: "anti_theft" },
  ];
  return `
    <section class="verification-card clarification-card">
      <div class="verification-top">
        <strong>建议补充条件</strong>
      </div>
      <div class="verification-issues">${escapeHtml(clarification.message)}</div>
      <div class="clarification-chips">
        ${chips.map((chip) => `
          <button type="button" class="ghost-button small-button clarification-chip" data-system="${escapeHtml(chip.value)}">${escapeHtml(chip.label)}</button>
        `).join("")}
      </div>
    </section>
  `;
}

resultsEl.addEventListener("click", async (event) => {
  const imageButton = event.target.closest("[data-image-index]");
  if (imageButton) {
    openImageViewerFromButton(imageButton);
    return;
  }

  const chip = event.target.closest(".clarification-chip");
  if (!chip || !chip.dataset.system) {
    return;
  }
  if (systemInput) {
    systemInput.value = chip.dataset.system;
  }
  if (!lastQueryPayload) {
    return;
  }
  form.requestSubmit();
});

function renderMaterialUnits(materialUnits) {
  if (!Array.isArray(materialUnits) || materialUnits.length === 0) {
    return "";
  }
  return `
    <section class="material-units">
      <div class="material-units-head">
        <strong>完整材料单元</strong>
        <span>${materialUnits.length} 个 unit</span>
      </div>
      ${materialUnits.map((unit) => `
        <article class="material-unit">
          <div class="material-unit-top">
            <span class="material-unit-id">${escapeHtml(unit.material_unit_id || "unknown_unit")}</span>
            <span>${formatPageRange(unit.page_start, unit.page_end)}</span>
          </div>
          <div class="material-unit-title">${escapeHtml(unit.section_title || unit.source_file || "未命名材料单元")}</div>
          ${renderDocumentLink(unit.document)}
          <div class="material-unit-meta">
            ${renderMaterialRefs("车辆", unit.vehicle_refs || [])}
            ${renderMaterialRefs("维修", unit.repair_refs || [])}
            ${renderCompleteness(unit.completeness || {})}
          </div>
          ${renderContentRefs(unit.content_refs || [])}
        </article>
      `).join("")}
    </section>
  `;
}

function renderDocumentLink(document, context = {}) {
  if (!document || (!document.manual_link && !document.source_file)) {
    return "";
  }
  const title = document.title || document.source_file || "整本维修手册";
  const primary = primaryDocumentLink(document, context.page_start);
  const secondary = secondaryDocumentLink(document);
  const meta = [
    document.brand,
    document.model,
    document.year,
    document.system,
    document.doc_type,
    document.review_status,
  ].filter(Boolean).join(" / ");
  return `
    <div class="manual-link-card">
      <div>
        <strong>来源手册：${escapeHtml(title)}</strong>
        <span>${escapeHtml(meta || "资料归属待确认")}</span>
      </div>
      <div class="manual-link-actions">
        <a class="manual-primary-link" href="${escapeHtml(primary.href)}"${primary.newTab ? ' target="_blank" rel="noreferrer"' : ""}>${escapeHtml(primary.label)}</a>
        ${secondary ? `<a class="manual-secondary-link" href="${escapeHtml(secondary.href)}"${secondary.newTab ? ' target="_blank" rel="noreferrer"' : ""}>${escapeHtml(secondary.label)}</a>` : ""}
      </div>
    </div>
  `;
}

function documentFromEvidence(item) {
  if (!item || (!item.source_file && !item.source_uri)) {
    return null;
  }
  const sourceFile = item.source_file || sourceFileFromUri(item.source_uri);
  if (!sourceFile) {
    return null;
  }
  return {
    title: sourceFile.replace(/\.pdf$/i, ""),
    source_file: sourceFile,
    manual_link: item.source_uri || "",
    brand: item.brand,
    model: item.model,
    year: item.year,
    system: item.system,
    doc_type: item.doc_type,
  };
}

function manualHref(document, pageStart = null) {
  const sourceFile = manualSourceFile(document);
  if (sourceFile) {
    const page = Number.parseInt(pageStart, 10);
    const suffix = Number.isFinite(page) && page > 0 ? `?page=${page}` : "";
    return `${API_BASE}/manual-viewer/${encodeURIComponent(sourceFile)}${suffix}`;
  }
  return document.manual_link || "#";
}

function manualPdfHref(document) {
  const sourceFile = manualSourceFile(document);
  if (sourceFile) {
    return `${API_BASE}/manual-open/${encodeURIComponent(sourceFile)}`;
  }
  return document.manual_link || "#";
}

function primaryDocumentLink(document, pageStart = null) {
  const sourceFile = manualSourceFile(document);
  const extension = sourceFileExtension(sourceFile || document.manual_link || document.source_file || "");
  if (extension === ".pdf") {
    return {
      href: manualHref(document, pageStart),
      label: "打开手册阅读页",
      newTab: false,
    };
  }
  if (sourceFile) {
    return {
      href: `${API_BASE}/documents/${encodeURIComponent(sourceFile)}`,
      label: "打开原文件",
      newTab: true,
    };
  }
  return {
    href: document.manual_link || "#",
    label: "打开原文件",
    newTab: true,
  };
}

function secondaryDocumentLink(document) {
  const sourceFile = manualSourceFile(document);
  const extension = sourceFileExtension(sourceFile || document.manual_link || document.source_file || "");
  if (extension !== ".pdf") {
    return null;
  }
  return {
    href: manualPdfHref(document),
    label: "打开 PDF 原文件",
    newTab: false,
  };
}

function manualSourceFile(document) {
  if (!document) {
    return "";
  }
  if (document.source_file) {
    return document.source_file;
  }
  if (document.manual_link && document.manual_link.startsWith("oss://")) {
    return document.manual_link.split("/").pop();
  }
  return "";
}

function sourceFileExtension(value) {
  const sourceFile = sourceFileFromUri(value);
  const dot = sourceFile.lastIndexOf(".");
  if (dot < 0) {
    return "";
  }
  return sourceFile.slice(dot).toLowerCase();
}

function sourceFileFromUri(uri) {
  const value = String(uri || "");
  if (!value) {
    return "";
  }
  const filename = value.split("/").filter(Boolean).pop() || "";
  try {
    return decodeURIComponent(filename);
  } catch (_) {
    return filename;
  }
}

function renderMaterialRefs(label, refs) {
  if (!Array.isArray(refs) || refs.length === 0) {
    return `<span>${escapeHtml(label)} 未匹配</span>`;
  }
  return refs.map((ref) => {
    const parts = [
      ref.brand_id,
      ref.series_id,
      ref.model_id,
      ref.system_id,
      ref.subsystem_id,
      ref.material_unit_type,
    ].filter(Boolean);
    return `<span>${escapeHtml(label)} ${escapeHtml(parts.join(" / ") || "unknown")}</span>`;
  }).join("");
}

function renderCompleteness(completeness) {
  const grouping = completeness.page_grouping || "unknown";
  const complete = completeness.is_complete_unit === true ? "complete" : "partial";
  const pageCount = completeness.expected_page_count ? `pages ${completeness.expected_page_count}` : "";
  return `<span>${escapeHtml(grouping)} / ${escapeHtml(complete)} ${escapeHtml(pageCount)}</span>`;
}

function renderContentRefs(refs) {
  if (!Array.isArray(refs) || refs.length === 0) {
    return "";
  }
  return `
    <div class="material-content-refs">
      ${refs.map((ref) => `
        <span>${escapeHtml(ref.chunk_id || "chunk")} ${ref.page_image_uri ? `| ${escapeHtml(ref.page_image_uri)}` : ""}</span>
      `).join("")}
    </div>
  `;
}


function renderPageImages(images) {
  if (!Array.isArray(images) || images.length === 0) {
    return "";
  }
  const viewerImages = images.map((image) => ({
    page: image.page || "",
    label: image.label || `Page ${image.page || ""}`,
    url: `${API_BASE}${image.url}`,
  }));
  const encodedImages = escapeHtml(JSON.stringify(viewerImages));
  return `
    <div class="evidence-images" data-images="${encodedImages}">
      ${viewerImages.map((image, index) => `
        <figure class="page-image-card">
          <figcaption>${escapeHtml(image.label || `Page ${image.page || ""}`)}</figcaption>
          <button type="button" class="page-image-button" data-image-index="${index}">
            <img src="${escapeHtml(image.url)}" alt="${escapeHtml(image.label || "PDF page image")}" loading="lazy" />
          </button>
        </figure>
      `).join("")}
    </div>
  `;
}

function renderPageImageNotice(notice) {
  if (!notice) {
    return "";
  }
  return `
    <div class="page-image-notice">
      ${escapeHtml(notice)}
    </div>
  `;
}

function openImageViewerFromButton(button) {
  const container = button.closest("[data-images]");
  if (!container || !imageViewerEl || !imageViewerImgEl) {
    return;
  }
  let images = [];
  try {
    images = JSON.parse(container.dataset.images || "[]");
  } catch (_) {
    images = [];
  }
  if (!Array.isArray(images) || images.length === 0) {
    return;
  }
  imageViewerImages = images;
  imageViewerIndex = clampNumber(Number(button.dataset.imageIndex), 0, images.length - 1);
  imageViewerScale = 1;
  imageViewerOffsetX = 0;
  imageViewerOffsetY = 0;
  imageViewerEl.hidden = false;
  document.body.classList.add("viewer-open");
  renderImageViewer();
}

function renderImageViewer() {
  const image = imageViewerImages[imageViewerIndex];
  if (!image || !imageViewerImgEl) {
    return;
  }
  imageViewerImgEl.src = image.url;
  imageViewerImgEl.alt = image.label || "原文页图";
  imageViewerImgEl.style.transform = `translate(${imageViewerOffsetX}px, ${imageViewerOffsetY}px) scale(${imageViewerScale})`;
  if (imageViewerTitleEl) {
    imageViewerTitleEl.textContent = image.label || "原文页图";
  }
  if (imageViewerMetaEl) {
    imageViewerMetaEl.textContent = image.page ? `第 ${image.page} 页` : "原文页图";
  }
  if (imageViewerOpenEl) {
    imageViewerOpenEl.href = image.url;
  }
  if (imageViewerCountEl) {
    imageViewerCountEl.textContent = `${imageViewerIndex + 1} / ${imageViewerImages.length}`;
  }
  if (imageViewerPrevButton) {
    imageViewerPrevButton.disabled = imageViewerIndex <= 0;
  }
  if (imageViewerNextButton) {
    imageViewerNextButton.disabled = imageViewerIndex >= imageViewerImages.length - 1;
  }
}

function closeImageViewer() {
  if (!imageViewerEl) {
    return;
  }
  imageViewerEl.hidden = true;
  document.body.classList.remove("viewer-open");
  imageViewerImages = [];
  imageViewerIndex = 0;
  imageViewerScale = 1;
  imageViewerOffsetX = 0;
  imageViewerOffsetY = 0;
  imageViewerDrag = null;
}

function moveImageViewer(delta) {
  if (!imageViewerImages.length) {
    return;
  }
  imageViewerIndex = clampNumber(imageViewerIndex + delta, 0, imageViewerImages.length - 1);
  imageViewerScale = 1;
  imageViewerOffsetX = 0;
  imageViewerOffsetY = 0;
  renderImageViewer();
}

function zoomImageViewer(delta) {
  if (!imageViewerImages.length) {
    return;
  }
  imageViewerScale = clampNumber(Number((imageViewerScale + delta).toFixed(2)), 1, 3);
  if (imageViewerScale === 1) {
    imageViewerOffsetX = 0;
    imageViewerOffsetY = 0;
  }
  renderImageViewer();
}

function startImageViewerDrag(event) {
  if (!imageViewerImgEl || imageViewerScale <= 1) {
    return;
  }
  imageViewerDrag = {
    pointerId: event.pointerId,
    startX: event.clientX,
    startY: event.clientY,
    offsetX: imageViewerOffsetX,
    offsetY: imageViewerOffsetY,
  };
  imageViewerImgEl.setPointerCapture(event.pointerId);
}

function dragImageViewer(event) {
  if (!imageViewerDrag || event.pointerId !== imageViewerDrag.pointerId) {
    return;
  }
  imageViewerOffsetX = imageViewerDrag.offsetX + event.clientX - imageViewerDrag.startX;
  imageViewerOffsetY = imageViewerDrag.offsetY + event.clientY - imageViewerDrag.startY;
  renderImageViewer();
}

function endImageViewerDrag(event) {
  if (!imageViewerDrag || event.pointerId !== imageViewerDrag.pointerId) {
    return;
  }
  imageViewerDrag = null;
}

function clampNumber(value, min, max) {
  const number = Number.isFinite(value) ? value : min;
  return Math.min(max, Math.max(min, number));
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
  const focusedTask = tasks.find((task) => task.task_id === latestTaskId) || newestTask;
  const focusedStatus = focusedTask && focusedTask.parsed ? "当前关注任务已解析" : "当前关注任务待解析";
  taskSummaryEl.textContent = `最近 ${tasks.length} 个历史任务：已解析 ${parsedCount}，历史待解析 ${pendingCount}。${focusedStatus}。最近任务：${newestTask.task_id}`;

  tasksListEl.innerHTML = tasks.map((task) => `
    <div class="task-row ${task.task_id === latestTaskId ? "latest-task" : ""}">
      <button
        type="button"
        class="task-button"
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
      <div class="task-row-actions">
        ${task.parsed ? `
        <button
          type="button"
          class="btn-outline btn-sm task-open-button"
          data-open-task-id="${escapeHtml(task.task_id)}"
        >查看资料</button>
        ` : ""}
        <button
          type="button"
          class="btn-outline btn-sm task-delete-button"
          data-delete-task-id="${escapeHtml(task.task_id)}"
          data-delete-parsed="${task.parsed ? "true" : "false"}"
        >删除资料</button>
      </div>
    </div>
  `).join("");
}

async function handleTaskSelection(event) {
  const openButton = event.target.closest("[data-open-task-id]");
  if (openButton) {
    event.preventDefault();
    await handleTaskOpen(openButton);
    return;
  }
  const deleteButton = event.target.closest("[data-delete-task-id]");
  if (deleteButton) {
    event.preventDefault();
    await handleTaskDelete(deleteButton);
    return;
  }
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

async function handleTaskOpen(button) {
  const taskId = button.dataset.openTaskId;
  if (!taskId) {
    return;
  }

  setBusy(button, true, "读取中...");
  try {
    let detail = TASK_DELETE_DETAIL_CACHE.get(taskId) || null;
    if (!detail) {
      detail = await fetchTaskDetail(taskId);
      TASK_DELETE_DETAIL_CACHE.set(taskId, detail);
    }
    const primary = primaryDocumentLink(detail, 1);
    if (!primary || !primary.href || primary.href === "#") {
      throw new Error("当前任务没有可打开的原资料链接。");
    }
    if (primary.newTab) {
      window.open(primary.href, "_blank", "noopener,noreferrer");
    } else {
      window.location.href = primary.href;
    }
  } catch (error) {
    uploadStatusEl.textContent = `打开资料失败：${cleanErrorMessage(error.message)}`;
  } finally {
    setBusy(button, false);
  }
}

async function handleTaskDelete(button) {
  const taskId = button.dataset.deleteTaskId;
  const parsed = button.dataset.deleteParsed === "true";
  if (!taskId) {
    return;
  }

  let detail = TASK_DELETE_DETAIL_CACHE.get(taskId) || null;
  if (!detail && parsed) {
    setBusy(button, true, "读取中...");
    try {
      detail = await fetchTaskDetail(taskId);
      TASK_DELETE_DETAIL_CACHE.set(taskId, detail);
    } catch (error) {
      uploadStatusEl.textContent = `读取资料详情失败：${cleanErrorMessage(error.message)}`;
      setBusy(button, false);
      return;
    } finally {
      setBusy(button, false);
    }
  }

  const sourceFile = detail && detail.source_file ? detail.source_file : taskId;
  const sourceUri = detail && detail.source_uri ? detail.source_uri : "";
  const confirmed = window.confirm(`确认删除资料？\n\n任务：${taskId}\n资料：${sourceFile}\n\n将删除本地解析结果、检索索引，并尝试删除 OSS 文件。`);
  if (!confirmed) {
    return;
  }

  setBusy(button, true, "删除中...");
  uploadStatusEl.textContent = `正在删除资料：${sourceFile}`;
  try {
    const payload = sourceUri
      ? { source_uri: sourceUri, purge_oss: true }
      : { document_id: taskId, purge_oss: true };
    const response = await fetch(`${API_BASE}/documents/delete`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await readJson(response);
    if (!response.ok) {
      throw new Error(data.error || "删除失败。");
    }
    TASK_DELETE_DETAIL_CACHE.delete(taskId);
    uploadStatusEl.textContent = data.warnings && data.warnings.length > 0
      ? `资料已删除，但有告警：${data.warnings.join("；")}`
      : `资料已删除：${sourceFile}`;
    if (latestTaskId === taskId) {
      latestTaskId = "";
      if (metadataHintEl) {
        metadataHintEl.textContent = "当前关注资料已删除。";
      }
      if (taskContextBadgeEl) {
        taskContextBadgeEl.textContent = "未选中";
      }
      if (taskContextTitleEl) {
        taskContextTitleEl.textContent = "尚未切换任务。";
      }
      if (taskContextFieldsEl) {
        taskContextFieldsEl.textContent = "等待任务 metadata。";
      }
    }
    await refreshTasks({ quiet: true });
  } catch (error) {
    uploadStatusEl.textContent = `删除失败：${cleanErrorMessage(error.message)}`;
  } finally {
    setBusy(button, false);
  }
}

function renderDocumentLibrary(data) {
  if (!documentsListEl || !documentsSummaryEl) {
    return;
  }
  const documentCount = Number(data.document_count || 0);
  documentLibraryItems = Array.isArray(data.documents) ? data.documents : [];
  if (documentLibraryItems.length === 0) {
    documentsSummaryEl.textContent = "当前没有已登记资料。";
    documentsListEl.innerHTML = '<div class="task-row">暂无资料。</div>';
    return;
  }
  documentsSummaryEl.textContent = `已登记 ${documentCount} 份正本资料。先用下方归属条件筛选，再定位整本资料删除。`;
  populateDocumentLibraryFilters(documentLibraryItems);
  renderFilteredDocumentLibrary();
}

function populateDocumentLibraryFilters(documents) {
  fillFilterSelect(documentsBrandInput, uniqueDocumentValues(documents, (item) => item.brand || "未分类品牌"), "全部品牌");
  fillFilterSelect(documentsModelInput, uniqueDocumentValues(documents, (item) => item.model || "未分类车系"), "全部车系");
  fillFilterSelect(documentsSystemInput, uniqueDocumentValues(documents, (item) => item.system_label || item.system || "未分类系统"), "全部系统");
  fillFilterSelect(documentsDocTypeInput, uniqueDocumentValues(documents, (item) => item.doc_type_label || item.doc_type || "未分类文档类型"), "全部文档类型");
}

function uniqueDocumentValues(documents, getter) {
  return Array.from(
    new Set(
      documents
        .map((item) => String(getter(item) || "").trim())
        .filter(Boolean),
    ),
  ).sort((a, b) => a.localeCompare(b, "zh-CN"));
}

function fillFilterSelect(select, values, placeholder) {
  if (!select) {
    return;
  }
  const currentValue = select.value;
  select.innerHTML = `<option value="">${escapeHtml(placeholder)}</option>${values.map((value) => `<option value="${escapeHtml(value)}">${escapeHtml(value)}</option>`).join("")}`;
  if (values.includes(currentValue)) {
    select.value = currentValue;
  }
}

function resetDocumentLibraryFilters() {
  [
    documentsSearchInput,
    documentsBrandInput,
    documentsModelInput,
    documentsSystemInput,
    documentsDocTypeInput,
  ].forEach((input) => {
    if (input) {
      input.value = "";
    }
  });
  renderFilteredDocumentLibrary();
}

function renderFilteredDocumentLibrary() {
  if (!documentsListEl) {
    return;
  }
  const searchText = normalizeDocumentSearchText(documentsSearchInput ? documentsSearchInput.value : "");
  const filtered = documentLibraryItems.filter((document) => {
    const brand = document.brand || "未分类品牌";
    const model = document.model || "未分类车系";
    const system = document.system_label || document.system || "未分类系统";
    const docType = document.doc_type_label || document.doc_type || "未分类文档类型";
    if (documentsBrandInput && documentsBrandInput.value && documentsBrandInput.value !== brand) {
      return false;
    }
    if (documentsModelInput && documentsModelInput.value && documentsModelInput.value !== model) {
      return false;
    }
    if (documentsSystemInput && documentsSystemInput.value && documentsSystemInput.value !== system) {
      return false;
    }
    if (documentsDocTypeInput && documentsDocTypeInput.value && documentsDocTypeInput.value !== docType) {
      return false;
    }
    if (searchText) {
      const searchable = normalizeDocumentSearchText([
        document.title,
        document.source_file,
        document.brand,
        document.model,
        document.system,
        document.system_label,
        document.doc_type,
        document.doc_type_label,
        document.year,
      ].filter(Boolean).join(" "));
      if (!searchable.includes(searchText)) {
        return false;
      }
    }
    return true;
  });

  if (documentsSummaryEl) {
    documentsSummaryEl.textContent = `当前筛选到 ${filtered.length} 份正本资料。`;
  }

  if (filtered.length === 0) {
    documentsListEl.innerHTML = '<div class="task-row">当前筛选条件下暂无资料。</div>';
    return;
  }

  documentsListEl.innerHTML = filtered.map((document) => `
    <div class="document-row">
      <div class="document-main">
        <div class="document-title">${escapeHtml(document.title || document.source_file || document.document_id || "未命名资料")}</div>
        <div class="document-meta">
          <span>${escapeHtml(document.brand || "未分类品牌")}</span>
          <span>${escapeHtml(document.model || "未分类车系")}</span>
          <span>${escapeHtml(document.system_label || document.system || "未分类系统")}</span>
          <span>${escapeHtml(document.doc_type_label || document.doc_type || "未分类文档类型")}</span>
          <span>${escapeHtml(document.year || "年份待定")}</span>
          <span>${escapeHtml(formatFileSize(Number(document.file_size_bytes)))}</span>
        </div>
      </div>
      <div class="document-actions">
        ${renderDocumentLibraryOpenLink(document)}
        <button
          type="button"
          class="btn-outline btn-sm document-delete-button"
          data-delete-document-id="${escapeHtml(document.document_id || "")}"
          data-delete-source-uri="${escapeHtml(document.source_uri || "")}"
          data-delete-title="${escapeHtml(document.title || document.source_file || document.document_id || "资料")}"
        >删除正本</button>
      </div>
    </div>
  `).join("");
}

function normalizeDocumentSearchText(value) {
  return String(value || "")
    .toLowerCase()
    .replace(/dm-i/g, "dmi")
    .replace(/dm i/g, "dmi")
    .replace(/[^a-z0-9\u4e00-\u9fff]+/g, "");
}

function renderDocumentLibraryOpenLink(document) {
  const primary = primaryDocumentLink(document, 1);
  if (!primary || !primary.href || primary.href === "#") {
    return "";
  }
  return `
    <a
      class="btn-outline btn-sm document-open-link"
      href="${escapeHtml(primary.href)}"
      ${primary.newTab ? 'target="_blank" rel="noreferrer"' : ""}
    >查看资料</a>
  `;
}

async function handleDocumentLibraryClick(event) {
  const button = event.target.closest("[data-delete-document-id], [data-delete-source-uri]");
  if (!button) {
    return;
  }
  const documentId = button.dataset.deleteDocumentId || "";
  const sourceUri = button.dataset.deleteSourceUri || "";
  const title = button.dataset.deleteTitle || documentId || "资料";
  const confirmed = window.confirm(`确认删除正本资料？\n\n资料：${title}\n\n将删除该资料的正本记录、本地解析结果、检索索引，并尝试删除 OSS 正本文件。`);
  if (!confirmed) {
    return;
  }
  setBusy(button, true, "删除中...");
  uploadStatusEl.textContent = `正在删除正本资料：${title}`;
  try {
    const response = await fetch(`${API_BASE}/documents/delete`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        document_id: documentId,
        source_uri: sourceUri,
        purge_oss: true,
      }),
    });
    const data = await readJson(response);
    if (!response.ok) {
      throw new Error(data.error || "删除失败。");
    }
    uploadStatusEl.textContent = data.warnings && data.warnings.length > 0
      ? `正本资料已删除，但有告警：${data.warnings.join("；")}`
      : `正本资料已删除：${title}`;
    await refreshDocuments({ quiet: true });
    await refreshTasks({ quiet: true });
  } catch (error) {
    uploadStatusEl.textContent = `删除失败：${cleanErrorMessage(error.message)}`;
  } finally {
    setBusy(button, false);
  }
}

async function fetchTaskDetail(taskId) {
  const response = await fetch(`${API_BASE}/tasks/${encodeURIComponent(taskId)}`);
  const data = await readJson(response);
  if (!response.ok) {
    throw new Error(data.error || "读取任务详情失败。");
  }
  return data;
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

function appendIfPresent(body, key, value) {
  const text = String(value || "").trim();
  if (text) {
    body.append(key, text);
  }
}

function fieldValue(input) {
  return input ? input.value : "";
}

async function updateUploadDestinationPreview(options = {}) {
  if (!uploadDestinationPreviewEl) {
    return;
  }
  const file = fileInput.files[0];
  const directory = buildUploadDirectoryPreview();
  const missing = missingUploadDirectoryFields();
  const filename = file ? sanitizeUploadFilename(file.name) : "<待选择文件>";
  const complete = directory !== "raw/inbox";
  uploadDestinationPreviewEl.innerHTML = `
    <strong>预计上传目录</strong>
    <code>${escapeHtml(directory)}/</code>
    <span>${escapeHtml(filename)}</span>
    <em>${complete ? "将按人工声明归入规范目录" : `还缺：${escapeHtml(missing.join("、"))}，将进入临时收件箱`}</em>
  `;
  if (!options.verifyWithApi || !file) {
    return;
  }
  await verifyUploadPreviewWithApi(file.name, directory, filename);
}

async function verifyUploadPreviewWithApi(filename, localDirectory, safeFilename) {
  try {
    const response = await fetch(`${API_BASE}/upload/preview`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        filename,
        metadata: uploadMetadata(),
      }),
    });
    const data = await readJson(response);
    if (!response.ok) {
      throw new Error(data.error || "上传预览校验失败。");
    }
    const serverPrefix = data.prefix || "";
    const matched = serverPrefix === localDirectory;
    const note = matched
      ? "前后端目录校验：一致"
      : `前后端目录校验：不一致（前端 ${localDirectory} / 后端 ${serverPrefix}）`;
    uploadDestinationPreviewEl.innerHTML = `
      <strong>预计上传目录</strong>
      <code>${escapeHtml(localDirectory)}/</code>
      <span>${escapeHtml(safeFilename)}</span>
      <em>${escapeHtml(note)}</em>
    `;
  } catch {
    return;
  }
}

function uploadMetadata() {
  return {
    brand_origin: fieldValue(uploadBrandOriginInput),
    brand: selectedSlug(uploadBrandInput),
    brand_label: fieldValue(uploadBrandInput),
    family: selectedSlug(uploadFamilyInput),
    family_label: fieldValue(uploadFamilyInput),
    model: selectedSlug(uploadModelInput),
    model_label: fieldValue(uploadModelInput),
    year: fieldValue(uploadYearInput),
    system: selectedSlug(uploadSystemInput),
    system_label: fieldValue(uploadSystemInput),
    doc_type: selectedSlug(uploadDocTypeInput),
    doc_type_label: fieldValue(uploadDocTypeInput),
    version: fieldValue(uploadVersionInput),
    title: fieldValue(uploadTitleInput),
  };
}

function buildUploadDirectoryPreview() {
  const brand = selectedSlug(uploadBrandInput);
  const family = selectedSlug(uploadFamilyInput);
  const system = selectedSlug(uploadSystemInput);
  const docType = selectedSlug(uploadDocTypeInput);
  if (!brand || !family || !system || !docType) {
    return "raw/inbox";
  }
  return ["raw", "brand", brand, "series", family, "system", system, "doc_type", docType].filter(Boolean).join("/");
}

function missingUploadDirectoryFields() {
  const fields = [
    ["品牌", selectedSlug(uploadBrandInput)],
    ["车型家族", selectedSlug(uploadFamilyInput)],
    ["文档类型", selectedSlug(uploadDocTypeInput)],
    ["系统", selectedSlug(uploadSystemInput)],
  ];
  return fields.filter(([, value]) => !value).map(([label]) => label);
}

function sanitizeUploadFilename(filename) {
  return String(filename || "")
    .split(/[\\/]/)
    .pop()
    .replace(/[^A-Za-z0-9\u4e00-\u9fff._-]/g, "-")
    .toLowerCase();
}

function slugForUpload(value) {
  const text = String(value || "").trim().toLowerCase();
  const aliases = {
    "比亚迪": "byd",
    "特斯拉": "tesla",
    "奥迪": "audi",
    "宝马": "bmw",
    "奔驰": "benz",
    "秦": "qin",
    "电子驻车": "epb",
    "电子驻车系统": "epb",
    "epb电子驻车": "epb",
    "维修手册": "repair_manual",
    "repair manual": "repair_manual",
  };
  const aliased = aliases[text] || text;
  return aliased.replace(/[^A-Za-z0-9\u4e00-\u9fff_-]/g, "-").replace(/^-+|-+$/g, "");
}

function selectedSlug(input) {
  if (!input) {
    return "";
  }
  const option = input.selectedOptions && input.selectedOptions[0];
  return option && option.dataset.slug ? option.dataset.slug : slugForUpload(input.value);
}

function filterUploadBrandOptions() {
  if (!uploadBrandInput) {
    return;
  }
  const selectedOrigin = uploadBrandOriginInput ? uploadBrandOriginInput.value : "";
  for (const option of uploadBrandInput.options) {
    if (!option.value) {
      option.hidden = false;
      continue;
    }
    const origin = option.dataset.origin || "";
    const originMatches = !selectedOrigin || !origin || origin === selectedOrigin;
    option.hidden = !originMatches;
  }
  const current = uploadBrandInput.selectedOptions[0];
  if (current && current.hidden) {
    uploadBrandInput.value = "";
  }
}

function filterUploadFamilyOptions() {
  if (!uploadBrandInput || !uploadFamilyInput) {
    return;
  }
  const selectedBrand = uploadBrandInput.value;
  const selectedOrigin = uploadBrandOriginInput ? uploadBrandOriginInput.value : "";
  for (const option of uploadFamilyInput.options) {
    if (!option.value) {
      option.hidden = false;
      continue;
    }
    const optionBrand = option.dataset.brand || "";
    const origin = option.dataset.origin || "";
    const brandMatches = !selectedBrand || !optionBrand || optionBrand === selectedBrand;
    const originMatches = !selectedOrigin || !origin || origin === selectedOrigin;
    option.hidden = !(brandMatches && originMatches);
  }
  const current = uploadFamilyInput.selectedOptions[0];
  if (current && current.hidden) {
    uploadFamilyInput.value = "";
  }
}

function filterUploadModelOptions() {
  if (!uploadBrandInput || !uploadModelInput) {
    return;
  }
  const selectedBrand = uploadBrandInput.value;
  const selectedFamily = uploadFamilyInput ? uploadFamilyInput.value : "";
  const selectedOrigin = uploadBrandOriginInput ? uploadBrandOriginInput.value : "";
  for (const option of uploadModelInput.options) {
    if (!option.value) {
      option.hidden = false;
      continue;
    }
    const optionBrand = option.dataset.brand || "";
    const optionFamily = option.dataset.family || "";
    const origin = option.dataset.origin || "";
    const brandMatches = !selectedBrand || !optionBrand || optionBrand === selectedBrand;
    const familyMatches = !selectedFamily || !optionFamily || optionFamily === selectedFamily;
    const originMatches = !selectedOrigin || !origin || origin === selectedOrigin;
    option.hidden = !(brandMatches && familyMatches && originMatches);
  }
  const current = uploadModelInput.selectedOptions[0];
  if (current && current.hidden) {
    uploadModelInput.value = "";
  }
}

function cleanErrorMessage(message) {
  const text = String(message || "未知错误").trim();
  return text.replace(/^Upload failed:\s*/i, "").replace(/^上传失败：\s*/, "");
}

function buildLocalApiRecoveryMessage(prefix, error = "") {
  const portInfo = localLoopPortInfo(window.location);
  const command = portInfo
    ? `WEB_PORT=${portInfo.webPort} API_PORT=${portInfo.apiPort} ./scripts/start_local_web_loop.sh`
    : "./scripts/start_local_web_loop.sh";
  const suffix = error ? `。${error}` : "";
  return `${prefix}：请先在 WSL 运行 ${command}${suffix}`;
}

function localLoopPortInfo(location) {
  const { protocol, hostname, port } = location;
  if (protocol !== "http:" || (hostname !== "127.0.0.1" && hostname !== "localhost")) {
    return null;
  }
  const webPort = Number.parseInt(port || "8000", 10);
  if (!Number.isFinite(webPort)) {
    return null;
  }
  if (webPort === 8000) {
    return { webPort: 8000, apiPort: 8080 };
  }
  if (webPort >= 8010 && webPort <= 8099) {
    return { webPort, apiPort: 8081 + (webPort - 8010) };
  }
  return null;
}

function buildStatusText(verification, traceId) {
  if (lastQueryWasRelaxed) {
    return "已自动放宽条件，显示相关资料";
  }
  return verification && verification.evidence_count > 0 ? "检索完成" : "未找到相关资料";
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
startApiHealthPolling();
loadVehicleCatalogStatus();
loadUploadSchema();
filterUploadBrandOptions();
filterUploadModelOptions();
updateUploadDestinationPreview({ verifyWithApi: true });
registerServiceWorker();

function registerServiceWorker() {
  if (!("serviceWorker" in navigator) || window.location.protocol !== "http:") {
    return;
  }
  navigator.serviceWorker.register("./sw.js").catch(() => {});
}
