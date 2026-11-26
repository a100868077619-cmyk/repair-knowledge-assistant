import { createApp, h } from "vue";
import { createMemoryHistory, createRouter, RouterView } from "vue-router";
import TechnicalCardView from "../src/views/TechnicalCardView.vue";

const resultNode = document.getElementById("result");
const nativeFetch = window.fetch.bind(window);
async function publishResult(payload) {
  const port = new URLSearchParams(window.location.search).get("resultPort");
  if (!port) return;
  await nativeFetch(`http://127.0.0.1:${port}/result`, {
    method: "POST",
    mode: "no-cors",
    headers: { "Content-Type": "text/plain;charset=UTF-8" },
    body: JSON.stringify(payload),
  });
}
const BRAND_AION = "brand.aion";
const BRAND_BYD = "brand.byd";
const SERIES_Y = "series.y_1be14f2e";
const SERIES_V = "series.v_5c95c52d";
const SERIES_TANG = "series.tang.browser-fixture";
const requests = [];

function response(payload) {
  return { ok: true, status: 200, json: async () => payload };
}

function brandDetail(brandId) {
  if (brandId === BRAND_AION) {
    return {
      brand: { brand_id: BRAND_AION, name_cn: "埃安", name_en: "AION" },
      series: [
        { series_id: SERIES_Y, name_cn: "Y", aliases: [], year_range: [], fuel_types: [], engines: [], chassis_codes: [], variant_count: 0 },
        { series_id: SERIES_V, name_cn: "V", aliases: [], year_range: [], fuel_types: [], engines: [], chassis_codes: [], variant_count: 0 },
      ],
    };
  }
  return {
    brand: { brand_id: BRAND_BYD, name_cn: "比亚迪", name_en: "BYD" },
    series: [{ series_id: SERIES_TANG, name_cn: "唐", aliases: [], year_range: [], fuel_types: [], engines: [], chassis_codes: [], variant_count: 0 }],
  };
}

function cardFor(payload, marker) {
  const isByd = payload.brand_id === BRAND_BYD;
  const model = payload.series_id === SERIES_Y ? "Y" : payload.series_id === SERIES_V ? "V" : "唐";
  return {
    schema_version: "fixture",
    card_status: "partial",
    generated_at: "browser-test",
    scope: { brand_id: payload.brand_id, series_id: payload.series_id, doc_type: payload.doc_type, intent_text: payload.intent_text },
    vehicle: {
      status: "conditional",
      brand_id: payload.brand_id,
      brand_name_cn: isByd ? "比亚迪" : "埃安",
      brand_name_en: isByd ? "BYD" : "AION",
      series_id: payload.series_id,
      series_name_cn: model,
      year_range: [],
      fuel_types: [],
      engines: [],
      chassis_codes: [],
      pending_confirmations: ["浏览器测试：配置未核验"],
      message: "浏览器测试卡片；车辆配置待确认。",
    },
    applicability: {
      status: "conditional",
      message: "浏览器测试：具体实车配置尚未核验。",
      unverified_fields: ["VIN", "model_year", "engine", "fuel_type", "variant"],
      directory_missing_fields: ["model_year", "engine", "fuel_type", "variant"],
    },
    source_rights_review: {
      status: "not_recorded",
      message: "测试数据没有授权/许可字段。",
    },
    intent: {
      status: "ready",
      doc_type: "repair_manual",
      doc_type_label: "维修手册",
      text: payload.intent_text,
      resolved_system: null,
      system_candidates: [],
      dtc_codes: [],
      message: payload.intent_text,
    },
    evidence: {
      status: "ready",
      message: "浏览器测试证据",
      strict: true,
      filters: { brand: isByd ? "比亚迪" : "埃安", model },
      items: [{
        chunk_id: "chunk-" + marker,
        section_title: "测试证据",
        source_file: marker + ".pdf",
        page_start: 1,
        page_end: 1,
        text: marker,
        page_images: [],
      }],
      material_units: [],
      verification: { status: "verified", confidence: 1, issues: [] },
      trace_id: "trace-browser-test",
    },
    originals: { status: "missing", message: "测试未加载原件", results: [], total: 0 },
    notices: [],
  };
}

window.CLIENT_API_BASE = "/api";
window.fetch = async (input, options = {}) => {
  const url = String(input);
  if (url.startsWith("/api/catalog/tree/")) {
    return response(brandDetail(decodeURIComponent(url.split("/").pop())));
  }
  if (url === "/api/catalog/upload-schema") {
    return response({ doc_types: [{ value: "repair_manual", label: "维修手册" }] });
  }
  if (url === "/api/technical-card/demo") {
    const payload = JSON.parse(options.body || "{}");
    const entry = { payload, release: null };
    requests.push(entry);
    if (payload.series_id === SERIES_Y) {
      return new Promise((resolve) => {
        entry.release = () => resolve(response(cardFor(payload, "EVIDENCE_AION_Y_OLD")));
      });
    }
    if (payload.series_id === SERIES_V && payload.intent_text === "发动机") {
      return new Promise((resolve) => {
        entry.release = () => resolve(response(cardFor(payload, "EVIDENCE_AION_V_OLD_QUERY")));
      });
    }
    const marker = payload.brand_id === BRAND_BYD
      ? "EVIDENCE_BYD_TANG_CURRENT"
      : "EVIDENCE_AION_V_CURRENT";
    return response(cardFor(payload, marker));
  }
  throw new Error("Unexpected browser-harness fetch: " + url);
};

function assertState(condition, message) {
  if (!condition) throw new Error(message);
}
function pageText() {
  return document.getElementById("app").innerText || "";
}
async function waitFor(predicate, label, timeoutMs = 5000) {
  const started = Date.now();
  while (Date.now() - started < timeoutMs) {
    if (predicate()) return;
    await new Promise((resolve) => setTimeout(resolve, 15));
  }
  throw new Error("Timed out waiting for " + label + "; requests=" + requests.length + "; page=" + pageText().slice(-500));
}

try {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: "/card", name: "technical-card", component: TechnicalCardView }],
  });
  await router.push({
    path: "/card",
    query: { brand_id: BRAND_AION, series_id: SERIES_Y, doc_type: "repair_manual", q: "制动液" },
  });
  await router.isReady();
  const app = createApp({ render: () => h(RouterView) });
  app.use(router);
  app.mount("#app");

  await waitFor(() => requests.length >= 1, "initial AION Y request");
  assertState(requests.length === 1, "initial route should issue exactly one card request");

  await router.replace({
    path: "/card",
    query: { brand_id: BRAND_AION, series_id: SERIES_V, doc_type: "repair_manual", q: "制动液" },
  });
  await waitFor(() => requests.length >= 2 && pageText().includes("EVIDENCE_AION_V_CURRENT"), "AION V card");
  assertState(!pageText().includes("EVIDENCE_AION_Y_OLD"), "switching Y→V must not show Y evidence");
  assertState(requests[1].payload.series_id === SERIES_V, "V route must request the V catalog id");
  assertState(pageText().includes("资料许可/授权"), "source-rights review state must be visible");
  assertState(pageText().includes("实车适用性：待核验"), "vehicle applicability state must be visible");

  await router.replace({
    path: "/card",
    query: { brand_id: BRAND_AION, series_id: SERIES_V, doc_type: "repair_manual", q: "发动机" },
  });
  await waitFor(() => requests.length >= 3, "changed repair intent request");
  assertState(!pageText().includes("EVIDENCE_AION_V_CURRENT"), "changing intent must clear the previous card while the new request is pending");
  assertState(pageText().includes("正在按当前车辆与维修项目严格检索"), "pending query should expose loading state");

  await router.replace({
    path: "/card",
    query: { brand_id: BRAND_BYD, series_id: SERIES_TANG, doc_type: "repair_manual", q: "制动液" },
  });
  await waitFor(() => requests.length >= 4 && pageText().includes("EVIDENCE_BYD_TANG_CURRENT"), "BYD Tang card");
  assertState(requests[3].payload.brand_id === BRAND_BYD, "brand switch must request the new brand id");
  assertState(!pageText().includes("EVIDENCE_AION_V_CURRENT"), "switching brand must not show old AION evidence");

  requests[2].release();
  requests[0].release();
  await waitFor(() => pageText().includes("EVIDENCE_BYD_TANG_CURRENT"), "latest card after stale requests resolve");
  await new Promise((resolve) => setTimeout(resolve, 80));
  assertState(pageText().includes("EVIDENCE_BYD_TANG_CURRENT"), "late responses must not replace the latest card");
  assertState(!pageText().includes("EVIDENCE_AION_Y_OLD"), "late Y response must be discarded");
  assertState(!pageText().includes("EVIDENCE_AION_V_OLD_QUERY"), "late V query response must be discarded");

  app.unmount();
  resultNode.dataset.status = "pass";
  resultNode.textContent = "PASS: series switch, brand switch, intent change, immediate invalidation, and stale-response fencing";
  await publishResult({ status: "pass", message: resultNode.textContent });
} catch (error) {
  resultNode.dataset.status = "fail";
  resultNode.textContent = "FAIL: " + (error && error.stack ? error.stack : String(error));
  try {
    await publishResult({ status: "fail", message: resultNode.textContent });
  } catch {
    // The browser runner will report a missing result if the local result channel fails.
  }
}
