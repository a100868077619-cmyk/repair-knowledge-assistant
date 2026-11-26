/* Unified API adapter — the ONLY place that talks to the backend.
 * P2 (auth/tenant) will extend this layer; views must never call fetch. */

function resolveBase() {
  if (typeof window !== "undefined" && window.CLIENT_API_BASE !== undefined && window.CLIENT_API_BASE !== null) {
    return String(window.CLIENT_API_BASE).replace(/\/$/, "");
  }
  return import.meta.env.DEV ? "/api" : "";
}

export class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.status = status;
  }
}

async function request(path, options = {}) {
  const response = await fetch(`${resolveBase()}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  let payload = null;
  try {
    payload = await response.json();
  } catch {
    payload = null;
  }
  if (!response.ok) {
    throw new ApiError((payload && payload.error) || `HTTP ${response.status}`, response.status);
  }
  return payload;
}

/** Absolute URL for API-served assets (page images, manual-open wrappers). */
export function apiUrl(path) {
  return `${resolveBase()}${path}`;
}

/** API base prefix ("/api" in dev, "" or "/kb/api" in prod), for rewrites
 * inside API-served documents (e.g. harvested-HTML image routing). */
export function apiBase() {
  return resolveBase();
}

export function getCatalogTree() {
  return request("/catalog/tree");
}

const brandDetailCache = new Map();

export async function getBrandDetail(brandId) {
  if (brandDetailCache.has(brandId)) {
    return brandDetailCache.get(brandId);
  }
  const data = await request(`/catalog/tree/${encodeURIComponent(brandId)}`);
  brandDetailCache.set(brandId, data);
  return data;
}

let uploadSchemaCache = null;

export async function getUploadSchema() {
  if (uploadSchemaCache) {
    return uploadSchemaCache;
  }
  uploadSchemaCache = await request("/catalog/upload-schema");
  return uploadSchemaCache;
}

export function matchVehicle(query) {
  return request("/catalog/vehicles/match", {
    method: "POST",
    body: JSON.stringify({ query }),
  });
}

export async function getQueryFilters(scope = {}) {
  const filters = Object.fromEntries(['brand', 'model', 'doc_type'].filter(key => typeof scope[key] === 'string' && scope[key].trim()).map(key => [key, scope[key]]));
  if (scope.brand_id) {
    const detail = await getBrandDetail(scope.brand_id);
    filters.brand = detail.brand.name_cn;
    if (scope.series_id) {
      const series = detail.series.find(item => item.series_id === scope.series_id);
      if (!series) throw new ApiError('所选车系不属于该品牌', 400);
      filters.model = /^[a-z]$/i.test(series.name_cn)
        ? `${detail.brand.name_en || detail.brand.name_cn} ${series.name_cn}`
        : series.name_cn;
    }
  } else if (scope.series_id) {
    throw new ApiError('选择车系前需要选择品牌', 400);
  }
  return filters;
}

export function runQuery(question, filters = {}, { autoRelaxFilters = true } = {}) {
  return request("/query", {
    method: "POST",
    body: JSON.stringify({ question, filters, top_k: 5, auto_relax_filters: autoRelaxFilters }),
  });
}

/** A brand alone is not an exact vehicle. Require both catalog ids and
 * a repair intent or controlled document type before offering a card. */
export function canBuildTechnicalCard(scope = {}) {
  return typeof scope.brand_id === "string" && !!scope.brand_id.trim()
    && typeof scope.series_id === "string" && !!scope.series_id.trim()
    && ((typeof scope.doc_type === "string" && !!scope.doc_type.trim())
      || (typeof scope.intent_text === "string" && !!scope.intent_text.trim()));
}

/** Local-only technical-card demo. It is disabled by default and must never
 * be treated as the middle-platform's per-source authorization flow. */
export function buildTechnicalCard(scope = {}) {
  return request("/technical-card/demo", {
    method: "POST",
    body: JSON.stringify({
      brand_id: typeof scope.brand_id === "string" ? scope.brand_id : "",
      series_id: typeof scope.series_id === "string" ? scope.series_id : "",
      doc_type: typeof scope.doc_type === "string" ? scope.doc_type : "",
      intent_text: typeof scope.intent_text === "string" ? scope.intent_text : "",
      top_k: 5,
    }),
  });
}

export function getManualOutline(sourceFile) {
  return request(`/manuals/outline?source_file=${encodeURIComponent(sourceFile)}`);
}

export function getChunkDetail(chunkId) {
  return request(`/chunks/${encodeURIComponent(chunkId)}`);
}

export function rawDocSearch(query, scope = {}) {
  const params = new URLSearchParams({ q: query });
  for (const key of ['brand_id', 'series_id', 'doc_type']) {
    if (typeof scope[key] === 'string' && scope[key].trim()) params.set(key, scope[key]);
  }
  return request(`/raw-docs/search?${params}`);
}

/* ---------------------------------------------------------------------------
 * 独立租户工作区（第三阶段最小产品）。
 * 演示身份仅在本机回环 demo 门禁开启时可用；生产租户入口需网关断言接口，
 * 该接口未就绪前 /tenant/workspace/*（非 demo）一律 503 fail-closed。
 * ------------------------------------------------------------------------ */

/** 演示身份名册（含 active=false 的已退出成员，用于验证撤权路径）。 */
export function getDemoDirectory() {
  return request("/tenant/workspace/demo/directory");
}

/** 统一的租户工作区调用：demo 模式带 demo_member；视图不直接拼 fetch。 */
export function tenantWorkspace(route, payload = {}, { demoMember } = {}) {
  return request(`/tenant/workspace/demo/${route}`, {
    method: "POST",
    body: JSON.stringify({ demo_member: demoMember || "", ...payload }),
  });
}

export function tenantIdentity(demoMember) {
  return tenantWorkspace("identity", {}, { demoMember });
}

export function createTenantTask(demoMember, task) {
  return tenantWorkspace("tasks/create", task, { demoMember });
}

export function listTenantTasks(demoMember) {
  return tenantWorkspace("tasks/list", {}, { demoMember });
}

export function getTenantTask(demoMember, taskId) {
  return tenantWorkspace("tasks/get", { task_id: taskId }, { demoMember });
}

export function addTenantTaskFact(demoMember, taskId, text, sourceRef = "") {
  return tenantWorkspace(
    "tasks/facts",
    { task_id: taskId, text, source_ref: sourceRef },
    { demoMember },
  );
}

export function addTenantTaskPending(demoMember, taskId, text) {
  return tenantWorkspace("tasks/pending/add", { task_id: taskId, text }, { demoMember });
}

export function resolveTenantTaskPending(demoMember, taskId, itemId) {
  return tenantWorkspace("tasks/pending/resolve", { task_id: taskId, item_id: itemId }, { demoMember });
}

export function setTenantTaskProgress(demoMember, taskId, chunkId) {
  return tenantWorkspace("tasks/progress", { task_id: taskId, chunk_id: chunkId }, { demoMember });
}

export function handoffTenantTask(demoMember, taskId, toMemberId) {
  return tenantWorkspace("tasks/handoff", { task_id: taskId, to_member_id: toMemberId }, { demoMember });
}

export function buildTenantTaskCard(demoMember, payload) {
  return tenantWorkspace("card", payload, { demoMember });
}

/** 通过受控原页入口打开：后端按渠道/租户许可判定并记录用量回执。 */
export function openTenantOriginalWindow(demoMember, ossKey, taskId = "") {
  return tenantWorkspace("open-original", { task_id: taskId, oss_key: ossKey }, { demoMember });
}

export function tenantUsageSummary(demoMember) {
  return tenantWorkspace("usage-summary", {}, { demoMember });
}
