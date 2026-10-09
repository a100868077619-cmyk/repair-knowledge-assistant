<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { apiBase, apiUrl, getQueryFilters, matchVehicle, rawDocSearch, runQuery } from "../api";
import { addRecentQuery, saveSearchContext } from "../store";

const route = useRoute();
const router = useRouter();
const question = ref("");
const mode = ref("evidence"); // evidence = 证据检索 / docs = 文档直查
const intent = ref(null);
const results = ref(null);
const docResults = ref(null);
const verification = ref(null);
const loading = ref(false);
const error = ref("");
const filters = computed(() => Object.fromEntries(['brand', 'model', 'doc_type'].filter(key => typeof route.query[key] === 'string' && route.query[key].trim()).map(key => [key, route.query[key]])));
let latestSearch = 0;
onBeforeUnmount(() => { latestSearch++; });

async function clearFilters() {
  await router.replace({name:'search',query:{q:question.value.trim(),mode:mode.value}});
  await search();
}

async function search() {
  const q = question.value.trim();
  if (!q) return;
  await router.replace({ name: "search", query: { ...route.query, q, mode: mode.value } });
  const searchId = ++latestSearch;
  const scope = {...route.query};
  loading.value = true;
  error.value = "";
  results.value = null;
  docResults.value = null;
  intent.value = null;
  verification.value = null;
  try {
    if (mode.value === "docs") {
      const docs = await rawDocSearch(q, scope);
      if (searchId !== latestSearch) return;
      docResults.value = docs;
      addRecentQuery(q);
      return;
    }
    const queryFilters = await getQueryFilters(scope);
    const [queryResult, matchResult] = await Promise.all([
      runQuery(q, queryFilters, {autoRelaxFilters:Object.keys(queryFilters).length === 0}),
      matchVehicle(q),
    ]);
    if (searchId !== latestSearch) return;
    results.value = queryResult;
    verification.value = queryResult.verification || null;
    intent.value = matchResult;
    saveSearchContext({
      question: q,
      evidence: queryResult.evidence || [],
      verification: verification.value,
      materialUnits: queryResult.material_units || [],
    });
    addRecentQuery(q);
  } catch (err) {
    if (searchId === latestSearch) error.value = err.message;
  } finally {
    if (searchId === latestSearch) loading.value = false;
  }
}

function openRawDoc(ossKey) {
  window.open(
    apiUrl(`/raw-docs/open?key=${encodeURIComponent(ossKey)}&base=${encodeURIComponent(apiBase())}`),
    "_blank",
    "noopener",
  );
}

function switchMode(next) {
  if (mode.value === next) return;
  mode.value = next;
  if (question.value.trim()) {
    search();
  }
}

function openReader(item) {
  if (item && item.chunk_id) {
    router.push(`/reader/${encodeURIComponent(item.chunk_id)}`);
  }
}

onMounted(() => {
  question.value = String(route.query.q || "");
  mode.value = route.query.mode === "docs" ? "docs" : "evidence";
  if (question.value) {
    search();
  }
});

watch(
  () => route.query.q,
  (value) => {
    question.value = String(value || "");
  },
);
</script>

<template>
  <section class="panel">
    <div class="mode-tabs">
      <button :class="{ on: mode === 'evidence' }" @click="switchMode('evidence')">证据检索</button>
      <button :class="{ on: mode === 'docs' }" @click="switchMode('docs')">文档直查</button>
    </div>

    <p v-if="Object.keys(filters).length" class="scope-bar">
      已限定：{{ filters.brand }} {{ filters.model }} {{ route.query.doc_label || filters.doc_type || '' }}
      <button @click="clearFilters">清除筛选</button>
    </p>
    <div class="search-row">
      <input
        v-model="question"
        :placeholder="mode === 'docs' ? '文档标题或关键词，例：制动液 / 唐电路' : '输入问题，例：宝马1系 保养灯复位'"
        @keyup.enter="search"
      />
      <button class="btn btn-cta" @click="search">搜索</button>
    </div>

    <!-- 文档直查模式 -->
    <template v-if="mode === 'docs'">
      <p v-if="loading" class="muted">检索中…</p>
      <p v-if="error" class="error">查询失败：{{ error }}</p>
      <template v-if="docResults">
        <p class="muted small">
          命中 {{ docResults.total }} 个文档（直接定位原件，不经过证据链验证）
        </p>
        <article v-for="doc in docResults.results" :key="doc.oss_key" class="doc-card" @click="openRawDoc(doc.oss_key)">
          <h3>{{ doc.title }}</h3>
          <div class="src">
            {{ doc.brand }} · {{ doc.series }}<template v-if="doc.year"> · {{ doc.year }}款</template> · {{ doc.doc_type }}
            <template v-if="doc.chapters.length"> · {{ doc.chapters.slice(0, -1).join(' / ') }}</template>
          </div>
          <button class="btn btn-sm" @click.stop="openRawDoc(doc.oss_key)">打开文档</button>
        </article>
        <p v-if="docResults.total === 0 && !loading" class="muted">
          未命中存储的原文档。当前索引仅覆盖已按目录树存入 OSS 的原件。
        </p>
      </template>
    </template>

    <!-- 证据检索模式 -->
    <template v-else>

    <div v-if="intent && intent.vehicle_intent && intent.vehicle_intent.matched" class="intent-bar">
      已识别：
      <span class="tag">{{ intent.vehicle_intent.best.brand_name_cn }}</span>
      <span v-if="intent.vehicle_intent.best.series_name_cn" class="tag">
        {{ intent.vehicle_intent.best.series_name_cn }}
      </span>
      <span v-if="intent.vehicle_intent.best.model_name_cn" class="tag">
        {{ intent.vehicle_intent.best.model_name_cn }}
      </span>
      <span class="muted small">识别仅作排序建议，不改写你的过滤条件</span>
    </div>

    <p v-if="loading" class="muted">检索中…（证据链验证可能需要数秒）</p>
    <p v-if="error" class="error">查询失败：{{ error }}</p>

    <template v-if="verification && verification.status === 'insufficient_evidence'">
      <div class="refuse">
        <b>未找到精准资料</b>
        <p class="muted">
          当前条件下没有足够的有效证据，系统不返回其他车型或弱相关页面凑数。
          建议补充具体车系/系统/故障码后重试。
        </p>
      </div>
    </template>

    <template v-if="results && results.evidence && results.evidence.length">
      <div class="veri">
        验证状态：<b :class="verification && verification.status === 'verified' ? 'ok' : 'warn'">
          {{ verification ? verification.status : "unknown" }}
        </b>
        <span v-if="verification" class="muted small">置信度 {{ verification.confidence }}</span>
      </div>
      <article
        v-for="(item, index) in results.evidence"
        :key="item.chunk_id || index"
        class="result-card"
        role="button"
        tabindex="0"
        @click="openReader(item)"
        @keyup.enter="openReader(item)"
      >
        <h3>{{ item.section_title || item.doc_type || "证据片段" }}</h3>
        <div class="src">
          📄 {{ item.source_file || item.document_title || "来源文档" }}
          <template v-if="item.page_start"> · P.{{ item.page_start }}<template v-if="item.page_end && item.page_end !== item.page_start">–{{ item.page_end }}</template></template>
        </div>
        <p class="evi-text">{{ (item.text || "").slice(0, 320) }}<span v-if="(item.text || '').length > 320">…</span></p>
      </article>
    </template>
    <p v-else-if="results && !results.evidence" class="muted">未检索到相关证据。</p>
    </template>
  </section>
</template>

<style scoped>
.search-row { display: flex; gap: 8px; }
.search-row input {
  flex: 1;
  border: 1px solid var(--border);
  border-radius: var(--radius-btn);
  padding: 9px 12px;
  font: inherit;
  min-height: 42px;
}
.intent-bar {
  display: flex;
  gap: 8px;
  align-items: center;
  background: var(--primary-soft);
  border: 1px solid var(--border);
  border-radius: var(--radius-btn);
  padding: 10px 14px;
  margin: 14px 0 4px;
  flex-wrap: wrap;
  font-size: 13.5px;
}
.small { font-size: 12.5px; }
.scope-bar { display:flex; gap:12px; align-items:center; flex-wrap:wrap; font-size:13px; color:var(--primary); }
.scope-bar button { border:1px solid var(--border); background:white; border-radius:var(--radius-btn); padding:5px 8px; color:var(--primary); cursor:pointer; }
.veri { margin: 14px 0 10px; font-size: 14px; }
.ok { color: var(--success); }
.warn { color: var(--warning); }
.refuse {
  border: 1px solid var(--border);
  border-left: 4px solid var(--danger);
  border-radius: var(--radius-btn);
  padding: 14px;
  margin-top: 14px;
  background: #fff;
}
.result-card {
  border: 1px solid var(--line);
  border-left: 4px solid var(--primary);
  border-radius: var(--radius-btn);
  background: #fff;
  padding: 14px;
  margin-bottom: 12px;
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
}
.error { color: var(--danger); }
.mode-tabs { display: flex; gap: 6px; margin-bottom: 12px; }
.mode-tabs button {
  border: 1px solid var(--border);
  background: #fff;
  color: var(--ink);
  border-radius: var(--radius-btn);
  padding: 7px 14px;
  min-height: 36px;
}
.mode-tabs button.on { background: var(--primary); border-color: var(--primary); color: #fff; font-weight: 600; }
.doc-card {
  border: 1px solid var(--line);
  border-left: 4px solid var(--accent-blue);
  border-radius: var(--radius-btn);
  background: #fff;
  padding: 14px;
  margin-bottom: 12px;
  cursor: pointer;
}
.doc-card:hover { border-color: var(--accent-blue); background: var(--primary-soft); }
.doc-card h3 { margin: 0 0 6px; color: var(--primary); font-size: 16px; }
.btn-sm { min-height: 32px; padding: 5px 12px; margin-top: 8px; }
</style>
