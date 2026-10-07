<script setup>
import { computed } from "vue";
import { useRoute, useRouter } from "vue-router";
import { apiUrl } from "../api";
import { evidenceNeighbors, findEvidence, getSearchContext } from "../store";

const route = useRoute();
const router = useRouter();

const evidence = computed(() => findEvidence(String(route.params.chunkId)));
const context = computed(() => getSearchContext());
const neighbors = computed(() => evidenceNeighbors(String(route.params.chunkId)));

const pageImages = computed(() => {
  const images = evidence.value?.page_images || [];
  return images.map((item) => ({ ...item, fullUrl: apiUrl(item.url) }));
});

const manualUrl = computed(() => {
  const source = evidence.value?.source_file;
  if (!source) return "";
  return apiUrl(`/manual-open/${encodeURIComponent(source)}`);
});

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
    <a href="#" @click.prevent="goBack">← 返回结果</a>
    <template v-if="evidence">
      · {{ evidence.source_file }}
      <template v-if="evidence.page_start"> · P.{{ evidence.page_start }}<template v-if="evidence.page_end && evidence.page_end !== evidence.page_start">–{{ evidence.page_end }}</template></template>
    </template>
  </div>

  <section v-if="!evidence" class="panel">
    <p>未找到该证据片段（可能来自更早的一次检索，请重新搜索）。</p>
    <button class="btn" @click="goBack">返回</button>
  </section>

  <section v-else class="panel">
    <h1>{{ evidence.section_title || "证据原文" }}</h1>
    <div class="meta">
      <span>📄 {{ evidence.source_file || "来源文档" }}</span>
      <span v-if="context?.verification">验证：{{ context.verification.status }} · 置信度 {{ context.verification.confidence }}</span>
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
  </section>
</template>

<style scoped>
.crumbs { padding: 0 0 10px; color: var(--muted); font-size: 13px; display: flex; gap: 6px; flex-wrap: wrap; }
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
.actions { display: flex; gap: 10px; flex-wrap: wrap; margin: 14px 0; text-decoration: none; }
.section-title { margin: 18px 0 10px; font-size: 16px; color: var(--primary); }
.img-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); gap: 12px; }
.img-grid a { display: flex; flex-direction: column; gap: 6px; color: var(--muted); font-size: 12.5px; }
.img-grid img {
  width: 100%;
  border: 1px solid var(--line);
  border-radius: var(--radius-card);
  background: #fff;
}
.small { font-size: 12.5px; }
</style>
