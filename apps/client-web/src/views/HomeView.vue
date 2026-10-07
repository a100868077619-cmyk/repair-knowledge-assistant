<script setup>
import { onMounted, ref } from "vue";
import { useRouter } from "vue-router";
import { getCatalogTree } from "../api";
import { listRecentQueries } from "../store";

const router = useRouter();
const quickBrands = ref([]);
const recentQueries = ref([]);
const loading = ref(true);
const error = ref("");

onMounted(async () => {
  recentQueries.value = listRecentQueries();
  try {
    const tree = await getCatalogTree();
    quickBrands.value = [...tree.brands]
      .sort((a, b) => (b.series_count || 0) - (a.series_count || 0))
      .slice(0, 8);
  } catch (err) {
    error.value = err.message;
  } finally {
    loading.value = false;
  }
});

function openRecent(query) {
  router.push({ name: "search", query: { q: query } });
}
</script>

<template>
  <section class="panel hero">
    <h1>查资料，从车开始</h1>
    <p class="muted">目录直达或搜索皆可；所有结论都带原文出处与页码。</p>
    <p v-if="loading" class="muted">正在读取目录…</p>
    <p v-if="error" class="error">目录不可用：{{ error }}</p>

    <template v-if="recentQueries.length">
      <h2 class="section-title">最近查询</h2>
      <div class="quick-row">
        <button v-for="query in recentQueries" :key="query" class="recent" @click="openRecent(query)">
          {{ query }}
        </button>
      </div>
    </template>

    <h2 class="section-title">常用品牌</h2>
    <div class="quick-row">
      <router-link
        v-for="brand in quickBrands"
        :key="brand.brand_id"
        class="quick"
        :to="`/library/${encodeURIComponent(brand.brand_id)}`"
      >
        {{ brand.name_cn }}
      </router-link>
    </div>
  </section>
</template>

<style scoped>
.hero h1 { margin: 4px 0 4px; color: var(--primary); font-size: 26px; }
.section-title { margin: 22px 0 10px; font-size: 16px; color: var(--primary); }
.quick-row { display: flex; gap: 10px; flex-wrap: wrap; }
.quick {
  border: 1.5px solid var(--primary);
  background: #fff;
  color: var(--primary);
  border-radius: var(--radius-btn);
  padding: 8px 16px;
  min-height: 40px;
  font-weight: 600;
  display: inline-flex;
  align-items: center;
}
.quick:hover { background: var(--primary); color: #fff; }
.recent {
  border: 1px solid var(--border);
  background: var(--bg-alt);
  color: var(--ink);
  border-radius: var(--radius-btn);
  padding: 8px 14px;
  min-height: 40px;
}
.recent:hover { border-color: var(--primary); color: var(--primary); }
.error { color: var(--danger); }
</style>
