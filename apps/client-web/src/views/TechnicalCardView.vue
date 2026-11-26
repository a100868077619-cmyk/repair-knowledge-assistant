<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { apiBase, apiUrl, buildTechnicalCard, canBuildTechnicalCard, getBrandDetail, getUploadSchema } from "../api";

/* 动态维修技术卡 - 知识侧最小闭环.
 * Inherits the catalog-selected vehicle, requires an explicit repair
 * intent, and renders every section with an honest status badge:
 * 可用 / 配置待确认 / 未找到 / 访问受限 / 读取失败.
 * Steps/parameters are never model-filled; gaps stay gaps. */

const STATUS_META = {
  ready: { label: "资料可用", cls: "ok" },
  conditional: { label: "配置待确认", cls: "warn" },
  missing: { label: "未找到", cls: "none" },
  restricted: { label: "访问受限", cls: "warn" },
  error: { label: "读取失败", cls: "err" },
};

const CARD_STATUS_TEXT = {
  ready: "技术卡就绪",
  partial: "部分就绪",
  conditional: "待补条件",
  restricted: "访问受限",
  missing: "未找到资料",
  error: "读取失败",
};

const OPEN_STATE_TEXT = {
  cached: "本地缓存",
  oss_fetch: "需从 OSS 拉取",
  unavailable: "暂不可读取",
};

const route = useRoute();
const router = useRouter();

const scope = ref({
  brand_id: String(route.query.brand_id || ""),
  series_id: String(route.query.series_id || ""),
  doc_type: String(route.query.doc_type || ""),
  intent_text: String(route.query.q || ""),
});
const scopeMeta = ref(null); // { brand, series } from catalog tree
const docTypes = ref([]);
const schemaError = ref("");
const card = ref(null);
const loading = ref(false);
const error = ref("");
let latestBuild = 0;

const canBuild = computed(() => canBuildTechnicalCard(scope.value));

const statusMeta = (status) => STATUS_META[status] || { label: status, cls: "none" };
const evidenceLabel = (evidence, applicability) => {
  if ((evidence.items || []).length && evidence.verification?.status !== "verified") return "证据待核验";
  if ((evidence.items || []).length && applicability?.status !== "verified") return "适用性待确认";
  return statusMeta(evidence.status).label;
};
const applicabilityStatusLabel = (review) => review?.status === "verified" ? "已核验" : "待核验";


const selectedSeries = computed(() => {
  if (!scopeMeta.value || !scope.value.series_id) return null;
  return scopeMeta.value.series.find((item) => item.series_id === scope.value.series_id) || null;
});

const vehicleChips = computed(() => {
  const vehicle = card.value?.vehicle;
  if (!vehicle) return [];
  const chips = [];
  if (vehicle.brand_name_cn) chips.push(vehicle.brand_name_en ? `${vehicle.brand_name_cn} ${vehicle.brand_name_en}` : vehicle.brand_name_cn);
  if (vehicle.series_name_cn) chips.push(vehicle.series_name_cn);
  const years = vehicle.year_range || [];
  if (years.length === 2) chips.push(`${years[0]}${years[0] !== years[1] ? "–" + years[1] : ""}款`);
  if ((vehicle.fuel_types || []).length) chips.push(vehicle.fuel_types.slice(0, 3).join(" / "));
  if ((vehicle.engines || []).length) chips.push(`发动机 ${vehicle.engines.slice(0, 3).join(" / ")}`);
  if ((vehicle.chassis_codes || []).length) chips.push(`底盘 ${vehicle.chassis_codes.slice(0, 2).join(" / ")}`);
  return chips;
});

function pageImages(item) {
  return (item.page_images || []).map((img) => ({ ...img, fullUrl: apiUrl(img.url) }));
}

function manualUrl(item) {
  const source = item.source_file;
  return source ? apiUrl(`/manual-open/${encodeURIComponent(source)}`) : "";
}

function openReader(item) {
  if (item && item.chunk_id) {
    router.push(`/reader/${encodeURIComponent(item.chunk_id)}`);
  }
}

function openOriginal(doc) {
  window.open(
    apiUrl(`/raw-docs/open?key=${encodeURIComponent(doc.oss_key)}&base=${encodeURIComponent(apiBase())}`),
    "_blank",
    "noopener",
  );
}

async function build(syncRoute = true) {
  if (!canBuild.value) return;
  const requestedScope = { ...scope.value, intent_text: scope.value.intent_text.trim() };
  const buildId = ++latestBuild;
  card.value = null; // old vehicle evidence must not remain visible while refreshing
  loading.value = true;
  error.value = "";
  try {
    if (syncRoute !== false) {
      await router.replace({
        name: "technical-card",
        query: {
          brand_id: requestedScope.brand_id,
          series_id: requestedScope.series_id,
          doc_type: requestedScope.doc_type,
          q: requestedScope.intent_text,
        },
      });
    }
    if (buildId !== latestBuild) return;
    const result = await buildTechnicalCard(requestedScope);
    if (buildId === latestBuild) card.value = result;
  } catch (err) {
    if (buildId === latestBuild) error.value = err.message;
  } finally {
    if (buildId === latestBuild) loading.value = false;
  }
}

// Any edit or route change invalidates previous evidence immediately.
watch(
  () => [scope.value.brand_id, scope.value.series_id, scope.value.doc_type, scope.value.intent_text],
  () => { latestBuild++; card.value = null; error.value = ""; loading.value = false; },
  { flush: "sync" },
);
onBeforeUnmount(() => { latestBuild++; });

// Vue Router reuses this component for /card links from different vehicles.
// Read each new URL as a new scope, never reuse a previous vehicle's card.
watch(
  () => [route.query.brand_id, route.query.series_id, route.query.doc_type, route.query.q],
  async ([brandId, seriesId, docType, query]) => {
    const nextScope = {
      brand_id: String(brandId || ""), series_id: String(seriesId || ""),
      doc_type: String(docType || ""), intent_text: String(query || ""),
    };
    if (Object.keys(nextScope).every((key) => scope.value[key] === nextScope[key])) return;
    scope.value = nextScope;
    scopeMeta.value = null;
    if (nextScope.brand_id) {
      try {
        const detail = await getBrandDetail(nextScope.brand_id);
        if (scope.value.brand_id === nextScope.brand_id) scopeMeta.value = detail;
      } catch {
        // Cannot display the directory labels; the API validates ids independently.
      }
    }
    if (Object.keys(nextScope).every((key) => scope.value[key] === nextScope[key]) && canBuild.value) {
      build(false);
    }
  },
);

onMounted(async () => {
  const initialBrandId = scope.value.brand_id;
  if (initialBrandId) {
    try {
      const detail = await getBrandDetail(initialBrandId);
      if (scope.value.brand_id === initialBrandId) scopeMeta.value = detail;
    } catch {
      if (scope.value.brand_id === initialBrandId) scopeMeta.value = null;
    }
  }
  try {
    const schema = await getUploadSchema();
    docTypes.value = schema.doc_types || [];
  } catch (err) {
    schemaError.value = err.message;
  }
  if (canBuild.value && !loading.value && !card.value) {
    build();
  }
});
</script>

<template>
  <div class="crumbs">
    <router-link to="/brands">品牌库</router-link>
    <template v-if="scopeMeta">
      →
      <router-link :to="`/library/${encodeURIComponent(scope.brand_id)}`">{{ scopeMeta.brand.name_cn }}</router-link>
      <template v-if="selectedSeries">
        →
        <router-link :to="`/library/${encodeURIComponent(scope.brand_id)}/${encodeURIComponent(scope.series_id)}`">
          {{ selectedSeries.name_cn }}
        </router-link>
      </template>
    </template>
    → <span class="step-on">动态维修技术卡</span>
  </div>

  <section class="panel">
    <header class="card-head">
      <div>
        <h1>动态维修技术卡</h1>
        <p class="muted small">
          本机索引演示（API 需显式启用且仅允许回环地址访问）；未接入中台逐来源授权，资料权利未核验，不可用于生产维修决策或对外提供受限资料。
        </p>
      </div>
      <span v-if="card" class="card-badge" :class="statusMeta(card.card_status === 'ready' ? 'ready' : card.card_status).cls">
        {{ CARD_STATUS_TEXT[card.card_status] || card.card_status }} · {{ card.generated_at }}
      </span>
    </header>

    <!-- 车辆与维修项目（生成前/重新生成） -->
    <div class="scope-editor">
      <div class="scope-line">
        <b>当前车辆：</b>
        <template v-if="scopeMeta">
          {{ scopeMeta.brand.name_cn }}
          <template v-if="selectedSeries">/ {{ selectedSeries.name_cn }}</template>
        </template>
        <template v-else>
          <span class="warn-text">未选择</span>
          <router-link class="btn btn-sm" to="/brands">去品牌库选择</router-link>
        </template>
      </div>
      <div class="intent-row">
        <select v-model="scope.doc_type" aria-label="资料类型">
          <option value="">资料类型（可选）</option>
          <option v-for="doc in docTypes" :key="doc.value" :value="doc.value">{{ doc.label }}</option>
        </select>
        <input
          v-model="scope.intent_text"
          placeholder="维修项目或查询意图，例：更换制动液 / 大灯调整"
          @keyup.enter="build"
        />
        <button class="btn btn-cta" :disabled="!canBuild || loading" @click="build">
          {{ loading ? "生成中…" : card ? "重新生成" : "生成技术卡" }}
        </button>
      </div>
      <p v-if="schemaError" class="muted small">资料类型清单加载失败：{{ schemaError }}</p>
      <p v-if="!canBuild" class="muted small">
        需要先在品牌库选择品牌与车系，并明确维修项目（资料类型或自然语言意图）后才能生成技术卡。
      </p>
    </div>

    <div v-if="card && card.source_rights_review" class="rights-review">
      <b>资料许可/授权：{{ card.source_rights_review.status === "verified" ? "已核验" : "未核验" }}</b>
      <p>{{ card.source_rights_review.message || "当前索引未提供可核验的许可/授权依据；系统不据此认定允许公开发布、转售或向第三方提供。" }}</p>
    </div>

    <p v-if="error" class="error">技术卡生成失败：{{ error }}</p>
    <p v-if="loading && !card" class="muted">正在按当前车辆与维修项目严格检索…（可能需要数秒）</p>

    <template v-if="card">
      <!-- ① 车辆身份与配置 -->
      <article class="tc-section">
        <header>
          <h2>① 车辆身份与配置</h2>
          <span class="badge" :class="statusMeta(card.vehicle.status).cls">{{ statusMeta(card.vehicle.status).label }}</span>
        </header>
        <p class="muted">{{ card.vehicle.message }}</p>
        <div v-if="vehicleChips.length" class="chip-row">
          <span v-for="(chip, i) in vehicleChips" :key="i" class="veh-chip">{{ chip }}</span>
        </div>
        <ul v-if="(card.vehicle.pending_confirmations || []).length" class="pending">
          <li v-for="(item, i) in card.vehicle.pending_confirmations" :key="i">待确认：{{ item }}</li>
        </ul>
        <p class="muted small">身份来源：目录选择（非 VIN 核验）。变更车辆请回到品牌库重新选择，本卡不会自动切换车型。</p>
      </article>

      <!-- ② 维修项目与意图 -->
      <article class="tc-section">
        <header>
          <h2>② 维修项目与意图</h2>
          <span class="badge" :class="statusMeta(card.intent.status).cls">{{ statusMeta(card.intent.status).label }}</span>
        </header>
        <p class="muted">{{ card.intent.message }}</p>
        <p v-if="card.intent.doc_type_label" class="small">
          资料类型：<b>{{ card.intent.doc_type_label }}</b>（{{ card.intent.doc_type }}）
        </p>
        <p v-if="card.intent.resolved_system" class="small">
          已映射维修系统：<b>{{ card.intent.resolved_system.system_name_cn }}</b>
          <span class="muted">（词表推断，已作为严格检索条件）</span>
        </p>
        <div v-else-if="(card.intent.system_candidates || []).length > 1" class="cand-note">
          匹配到多个维修系统，未自动限定：
          <span v-for="s in card.intent.system_candidates" :key="s.system_id" class="veh-chip">{{ s.system_name_cn }}</span>
        </div>
        <div v-if="(card.intent.dtc_codes || []).length" class="chip-row">
          <span v-for="code in card.intent.dtc_codes" :key="code" class="veh-chip dtc">故障码 {{ code }}</span>
          <span class="muted small">{{ card.intent.dtc_codes.length === 1 ? "已限定" : "多个故障码未自动限定" }}</span>
        </div>
      </article>

      <!-- ③ 适用资料（证据） -->
      <article class="tc-section">
        <header>
          <h2>③ 适用资料（证据）</h2>
          <span class="badge" :class="statusMeta(card.evidence.status).cls">{{ evidenceLabel(card.evidence, card.applicability) }}</span>
        </header>
        <p class="muted">{{ card.evidence.message }}</p>
        <p v-if="card.applicability" class="applicability-note">
          <b>实车适用性：{{ applicabilityStatusLabel(card.applicability) }}</b>
          {{ card.applicability.message }}
        </p>
        <p v-if="card.evidence.strict" class="muted small">
          严格限定条件：{{ Object.entries(card.evidence.filters || {}).map(([k, v]) => `${k}=${v}`).join(" · ") }}（未命中不放宽）
        </p>

        <template v-if="(card.evidence.items || []).length">
          <div v-if="card.evidence.verification" class="veri">
            验证状态：<b :class="card.evidence.verification.status === 'verified' ? 'ok' : 'warn'">
              {{ card.evidence.verification.status }}
            </b>
            <span class="muted small">置信度 {{ card.evidence.verification.confidence }} · trace {{ card.evidence.trace_id }}</span>
          </div>
          <article
            v-for="item in card.evidence.items"
            :key="item.chunk_id"
            class="result-card"
            role="button"
            tabindex="0"
            @click="openReader(item)"
            @keyup.enter="openReader(item)"
          >
            <h3>{{ item.section_title || card.intent.doc_type_label || "证据片段" }}</h3>
            <div class="src">
              📄 {{ item.source_file || item.document?.title || "来源文档" }}
              <template v-if="item.page_start"> · P.{{ item.page_start }}<template v-if="item.page_end && item.page_end !== item.page_start">–{{ item.page_end }}</template></template>
              <template v-if="item.material_unit"> · 材料单元：{{ item.material_unit.title || item.material_unit.material_unit_id }}</template>
            </div>
            <p class="evi-text">{{ item.text }}</p>
            <div v-if="pageImages(item).length" class="img-row">
              <a v-for="img in pageImages(item).slice(0, 3)" :key="img.page" :href="img.fullUrl" target="_blank" rel="noopener" @click.stop>
                <img :src="img.fullUrl" :alt="img.label" loading="lazy" />
                <span>P.{{ img.page }}</span>
              </a>
            </div>
            <p v-else-if="item.page_image_notice" class="muted small">页面图受限：{{ item.page_image_notice }}</p>
            <p v-else class="muted small">本条证据暂无页面原图（非本地 PDF 或渲染受限）。</p>
            <div class="actions" @click.stop>
              <button class="btn btn-sm" @click="openReader(item)">打开阅读器</button>
              <a v-if="manualUrl(item)" class="btn btn-sm" :href="manualUrl(item)" target="_blank" rel="noopener">查看整本手册</a>
            </div>
          </article>
        </template>
      </article>

      <!-- ④ 原件阅读 -->
      <article class="tc-section">
        <header>
          <h2>④ 原件阅读</h2>
          <span class="badge" :class="statusMeta(card.originals.status).cls">{{ statusMeta(card.originals.status).label }}</span>
        </header>
        <p class="muted">{{ card.originals.message }}</p>
        <template v-if="(card.originals.results || []).length">
          <p class="muted small">共 {{ card.originals.total }} 份，展示前 {{ card.originals.results.length }} 份。</p>
          <div v-for="doc in card.originals.results" :key="doc.oss_key" class="doc-row">
            <div class="doc-info">
              <b>{{ doc.title }}</b>
              <span class="src">
                {{ doc.brand }} / {{ doc.series }}<template v-if="doc.year"> · {{ doc.year }}款</template> · {{ doc.doc_type }}
                <template v-if="(doc.chapters || []).length"> · {{ doc.chapters.slice(0, -1).join(" / ") }}</template>
              </span>
              <span v-if="doc.applicability" class="muted small">
                适用性待核验：{{ doc.applicability.source_year ? `原件索引标注 ${doc.applicability.source_year} 款；` : "原件年款未记录；" }}当前实车配置未核验
              </span>
            </div>
            <span class="open-state" :class="doc.open_state">{{ OPEN_STATE_TEXT[doc.open_state] || doc.open_state }}</span>
            <button class="btn btn-sm" :disabled="doc.open_state === 'unavailable'" @click="openOriginal(doc)">打开原件</button>
          </div>
        </template>
      </article>

      <!-- 警示与边界 -->
      <article v-if="(card.notices || []).length" class="tc-section notices">
        <h2>警示与边界</h2>
        <ul>
          <li v-for="(notice, i) in card.notices" :key="i">{{ notice }}</li>
        </ul>
      </article>

      <footer class="legend muted small">
        状态说明：<span class="badge ok">资料可用</span> 证据内容通过核验（不等于实车适用性或授权已核验）；
        <span class="badge warn">配置待确认</span> 需确认车辆配置或维修项目 ；
        <span class="badge none">未找到</span> 完整检索后未命中（不等于没有资料）；
        <span class="badge warn">访问受限</span> 来源存在但当前环境暂无法读取 ；
        <span class="badge err">读取失败</span> 检索或读取发生故障，可重试。
      </footer>
    </template>
  </section>
</template>

<style scoped>
.crumbs { padding: 0 0 10px; color: var(--muted); font-size: 13px; }
.crumbs .step-on { color: var(--primary); font-weight: 600; }
h1 { margin: 4px 0 6px; color: var(--primary); font-size: 22px; }
.card-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; flex-wrap: wrap; }
.card-badge {
  border-radius: 999px;
  padding: 6px 14px;
  font-size: 13px;
  font-weight: 600;
  border: 1px solid var(--border);
  background: #fff;
  white-space: nowrap;
}
.card-badge.ok { color: var(--success); border-color: var(--success); }
.card-badge.warn { color: var(--warning); border-color: var(--warning); }
.card-badge.err { color: var(--danger); border-color: var(--danger); }
.scope-editor {
  border: 1px solid var(--line);
  border-radius: var(--radius-card);
  background: var(--bg-alt);
  padding: 14px;
  margin: 14px 0 18px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.scope-line { font-size: 14px; display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.warn-text { color: var(--warning); }
.intent-row { display: flex; gap: 8px; flex-wrap: wrap; }
.intent-row select,
.intent-row input {
  border: 1px solid var(--border);
  border-radius: var(--radius-btn);
  padding: 9px 12px;
  font: inherit;
  min-height: 42px;
}
.intent-row select { max-width: 220px; }
.intent-row input { flex: 1; min-width: 240px; }
.tc-section {
  border: 1px solid var(--line);
  border-radius: var(--radius-card);
  padding: 14px 16px;
  margin-bottom: 14px;
  background: #fff;
}
.tc-section > header { display: flex; justify-content: space-between; align-items: center; gap: 10px; flex-wrap: wrap; }
.tc-section h2 { margin: 0 0 8px; font-size: 16px; color: var(--primary); }
.badge {
  display: inline-block;
  border-radius: 999px;
  padding: 3px 12px;
  font-size: 12.5px;
  font-weight: 600;
  border: 1px solid var(--border);
  color: var(--muted);
  background: #fff;
}
.badge.ok { color: var(--success); border-color: var(--success); }
.badge.warn { color: var(--warning); border-color: var(--warning); }
.badge.err { color: var(--danger); border-color: var(--danger); }
.chip-row { display: flex; gap: 8px; flex-wrap: wrap; margin: 8px 0; }
.veh-chip {
  background: var(--primary-soft);
  border-radius: var(--radius-btn);
  padding: 6px 12px;
  font-size: 13px;
  color: var(--ink);
}
.applicability-note, .rights-review {
  border-left: 3px solid var(--warning);
  border-radius: 6px;
  background: var(--bg-alt);
  padding: 8px 10px;
  margin: 8px 0;
  font-size: 12.5px;
}
.rights-review p { margin: 4px 0 0; }
.pending { margin: 6px 0 0; padding-left: 18px; color: var(--warning); font-size: 13px; }
.cand-note { font-size: 13px; color: var(--muted); margin-top: 6px; display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.veh-chip.dtc { border: 1px dashed var(--warning); background: #fff; }
.small { font-size: 12.5px; }
.veri { margin: 10px 0; font-size: 14px; }
.ok { color: var(--success); }
.warn { color: var(--warning); }
.result-card {
  border: 1px solid var(--line);
  border-left: 4px solid var(--primary);
  border-radius: var(--radius-btn);
  background: #fff;
  padding: 14px;
  margin: 10px 0;
  cursor: pointer;
}
.result-card:hover { border-color: var(--primary); background: var(--primary-soft); }
.result-card h3 { margin: 0 0 6px; color: var(--primary); font-size: 16px; }
.src { font-size: 12.5px; color: var(--muted); margin-bottom: 8px; }
.evi-text {
  background: var(--bg-alt);
  border-radius: var(--radius-btn);
  padding: 12px;
  line-height: 1.7;
  margin: 8px 0 0;
  white-space: pre-wrap;
}
.img-row { display: flex; gap: 10px; flex-wrap: wrap; margin-top: 10px; }
.img-row a { display: flex; flex-direction: column; gap: 4px; color: var(--muted); font-size: 12px; }
.img-row img { width: 150px; border: 1px solid var(--line); border-radius: var(--radius-btn); background: #fff; }
.actions { display: flex; gap: 8px; flex-wrap: wrap; margin-top: 10px; }
.btn-sm { min-height: 32px; padding: 5px 12px; }
.doc-row {
  display: flex;
  align-items: center;
  gap: 12px;
  border: 1px solid var(--line);
  border-radius: var(--radius-btn);
  padding: 10px 12px;
  margin-top: 8px;
  flex-wrap: wrap;
}
.doc-info { flex: 1; min-width: 220px; display: flex; flex-direction: column; gap: 3px; }
.open-state { font-size: 12px; color: var(--muted); border: 1px dashed var(--border); border-radius: 999px; padding: 3px 10px; }
.open-state.cached { color: var(--success); border-color: var(--success); }
.open-state.oss_fetch { color: var(--primary); border-color: var(--primary); }
.open-state.unavailable { color: var(--warning); border-color: var(--warning); }
.notices { border-left: 4px solid var(--warning); background: #fffdf6; }
.notices ul { margin: 4px 0 0; padding-left: 18px; line-height: 1.8; font-size: 13.5px; }
.legend { line-height: 2.2; }
.legend .badge { margin: 0 2px; }
.error { color: var(--danger); }
</style>
