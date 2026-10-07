<script setup>
import { computed, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { apiUrl, getChunkDetail, getManualOutline } from "../api";
import { evidenceNeighbors, findEvidence, getSearchContext } from "../store";

const route = useRoute();
const router = useRouter();

const evidence = ref(null);
const context = computed(() => getSearchContext());
const neighbors = computed(() =>
  evidence.value ? evidenceNeighbors(evidence.value.chunk_id) : { prev: null, next: null, index: -1, total: 0 },
);
const outline = ref(null);
const outlineError = ref("");
const outlineFilter = ref("");
const loading = ref(false);
const error = ref("");

const activeSectionTitle = computed(() => {
  if (!outline.value || !evidence.value) return "";
  for (const section of outline.value.sections) {
    if (section.entries.some((entry) => entry.chunk_id === evidence.value.chunk_id)) {
      return section.title;
    }
  }
  return "";
});

const filteredSections = computed(() => {
  if (!outline.value) return [];
  const keyword = outlineFilter.value.trim().toLowerCase();
  if (!keyword) return outline.value.sections;
  return outline.value.sections
    .map((section) => ({
      ...section,
      entries: section.entries.filter(
        (entry) =>
          String(entry.title || "").toLowerCase().includes(keyword) ||
          String(section.title || "").toLowerCase().includes(keyword),
      ),
    }))
    .filter((section) => section.entries.length > 0);
});

const pageImages = computed(() => {
  const images = evidence.value?.page_images || [];
  return images.map((item) => ({ ...item, fullUrl: apiUrl(item.url) }));
});

const manualUrl = computed(() => {
  const source = evidence.value?.source_file;
  if (!source) return "";
  return apiUrl(`/manual-open/${encodeURIComponent(source)}`);
});

async function loadChunk(chunkId) {
  loading.value = true;
  error.value = "";
  const cached = findEvidence(chunkId);
  if (cached) {
    evidence.value = cached;
    loading.value = false;
    return;
  }
  try {
    evidence.value = await getChunkDetail(chunkId);
  } catch (err) {
    error.value = err.message;
    evidence.value = null;
  } finally {
    loading.value = false;
  }
}

async function loadOutline(sourceFile) {
  outline.value = null;
  outlineError.value = "";
  if (!sourceFile) return;
  try {
    outline.value = await getManualOutline(sourceFile);
  } catch {
    outlineError.value = "该手册暂无章节目录。";
  }
}

watch(
  () => route.params.chunkId,
  (chunkId) => {
    if (!chunkId) return;
    loadChunk(String(chunkId)).then(() => {
      if (evidence.value?.source_file) {
        loadOutline(evidence.value.source_file);
      }
    });
  },
  { immediate: true },
);

function goBack() {
  if (context.value?.question) {
    router.push({ name: "search", query: { q: context.value.question } });
  } else {
    router.push({ name: "home" });
  }
}
</script>

<template>
  <div class="crumbs">
    <a href="#" @click.prevent="goBack">← 返回</a>
    <template v-if="evidence">
      · {{ evidence.source_file }}
      <template v-if="evidence.page_start"> · P.{{ evidence.page_start }}<template v-if="evidence.page_end && evidence.page_end !== evidence.page_start">–{{ evidence.page_end }}</template></template>
    </template>
  </div>

  <div class="reader-layout">
    <aside v-if="outline || outlineError" class="outline panel">
      <strong>章节目录</strong>
      <p class="muted small">{{ outline ? `${outline.chunk_count} 个片段 · ${outline.sections.length} 个章节` : outlineError }}</p>
      <input
        v-if="outline"
        v-model="outlineFilter"
        class="outline-filter"
        placeholder="过滤章节或标题…"
      />
      <div v-if="outline" class="tree">
        <details
          v-for="section in filteredSections"
          :key="section.title"
          :open="section.title === activeSectionTitle || !!outlineFilter"
        >
          <summary>
            {{ section.title }}
            <span class="muted small">P.{{ section.page_start }}<template v-if="section.page_end && section.page_end !== section.page_start">–{{ section.page_end }}</template></span>
          </summary>
          <button
            v-for="entry in section.entries"
            :key="entry.chunk_id"
            class="node"
            :class="{ active: entry.chunk_id === evidence?.chunk_id }"
            @click="router.push(`/reader/${encodeURIComponent(entry.chunk_id)}`)"
          >
            {{ entry.title }}
            <small>P.{{ entry.page_start }}</small>
          </button>
        </details>
      </div>
    </aside>

    <section class="main panel">
      <p v-if="loading" class="muted">加载中…</p>
      <p v-if="error" class="error">加载失败：{{ error }}</p>

      <template v-if="evidence">
        <h1>{{ evidence.section_title || "证据原文" }}</h1>
        <div class="meta">
          <span>📄 {{ evidence.source_file || "来源文档" }}</span>
          <span v-if="context?.verification && findEvidence(evidence.chunk_id)">
            验证：{{ context.verification.status }} · 置信度 {{ context.verification.confidence }}
          </span>
          <span v-if="neighbors.total > 0">{{ neighbors.index + 1 }} / {{ neighbors.total }}</span>
        </div>

        <div v-if="evidence.material_unit" class="unit">
          所属材料单元：<b>{{ evidence.material_unit.title || evidence.material_unit.material_unit_id }}</b>
          <span v-if="evidence.material_unit.page_range" class="muted">
            （P.{{ evidence.material_unit.page_range[0] }}–{{ evidence.material_unit.page_range[1] }} 跨页成组）
          </span>
        </div>

        <p class="evi-text">{{ evidence.text }}</p>

        <div class="actions">
          <a v-if="manualUrl" class="btn" :href="manualUrl" target="_blank" rel="noopener">查看整本手册</a>
          <a
            v-if="pageImages.length"
            class="btn"
            :href="pageImages[0].fullUrl"
            target="_blank"
            rel="noopener"
          >
            页面原图
          </a>
          <router-link
            v-if="neighbors.prev"
            class="btn"
            :to="`/reader/${encodeURIComponent(neighbors.prev.chunk_id)}`"
          >← 上一条</router-link>
          <router-link
            v-if="neighbors.next"
            class="btn"
            :to="`/reader/${encodeURIComponent(neighbors.next.chunk_id)}`"
          >下一条 →</router-link>
        </div>

        <h2 v-if="pageImages.length" class="section-title">页面原图（可点击放大）</h2>
        <div class="img-grid">
          <a v-for="img in pageImages" :key="img.page" :href="img.fullUrl" target="_blank" rel="noopener">
            <img :src="img.fullUrl" :alt="img.label" loading="lazy" />
            <span>P.{{ img.page }}</span>
          </a>
        </div>
        <p v-if="!pageImages.length" class="muted small">本条证据暂无页面原图（非本地 PDF 或渲染受限）。</p>
      </template>
      <p v-else-if="!loading && !error">未找到该证据片段，请重新搜索。</p>
    </section>
  </div>
</template>

<style scoped>
.crumbs { padding: 0 0 10px; color: var(--muted); font-size: 13px; display: flex; gap: 6px; flex-wrap: wrap; }
.reader-layout { display: flex; gap: 16px; align-items: flex-start; }
.outline { width: 280px; flex: none; position: sticky; top: 68px; max-height: calc(100vh - 90px); overflow-y: auto; }
.main { flex: 1; min-width: 0; }
h1 { margin: 4px 0 8px; color: var(--primary); font-size: 20px; }
.meta { display: flex; gap: 14px; flex-wrap: wrap; font-size: 13px; color: var(--muted); margin-bottom: 10px; }
.unit { background: var(--primary-soft); border-radius: var(--radius-btn); padding: 8px 12px; font-size: 13.5px; margin-bottom: 12px; }
.evi-text {
  background: var(--bg-alt);
  border-radius: var(--radius-card);
  border-left: 4px solid var(--primary);
  padding: 14px;
  line-height: 1.8;
  white-space: pre-wrap;
}
.actions { display: flex; gap: 10px; flex-wrap: wrap; margin: 14px 0; }
.section-title { margin: 18px 0 10px; font-size: 16px; color: var(--primary); }
.img-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); gap: 12px; }
.img-grid a { display: flex; flex-direction: column; gap: 6px; color: var(--muted); font-size: 12.5px; }
.img-grid img {
  width: 100%;
  border: 1px solid var(--line);
  border-radius: var(--radius-card);
  background: #fff;
}
.tree { font-size: 13.5px; margin-top: 8px; }
.outline-filter {
  width: 100%;
  border: 1px solid var(--border);
  border-radius: var(--radius-btn);
  padding: 7px 10px;
  font: inherit;
  font-size: 13px;
  margin-bottom: 8px;
}
.tree summary { cursor: pointer; padding: 6px 4px; font-weight: 600; color: var(--ink); display: flex; justify-content: space-between; gap: 8px; }
.tree .node {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 2px;
  width: 100%;
  text-align: left;
  border: 0;
  background: none;
  padding: 7px 8px 7px 16px;
  border-radius: var(--radius-btn);
  color: var(--ink);
}
.tree .node:hover { background: var(--primary-soft); }
.tree .node.active { background: var(--primary); color: #fff; }
.tree .node.active small { color: rgba(255, 255, 255, 0.8); }
.tree .node small { color: var(--muted); font-size: 11.5px; }
.small { font-size: 12px; }
.error { color: var(--danger); }
@media (max-width: 860px) {
  .reader-layout { flex-direction: column; }
  .outline { width: 100%; position: static; max-height: 260px; }
}
</style>
