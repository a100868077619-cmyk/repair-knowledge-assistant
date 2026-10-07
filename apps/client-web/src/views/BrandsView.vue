<script setup>
import { computed, onMounted, ref } from "vue";
import { getCatalogTree } from "../api";

const tree = ref(null);
const loading = ref(true);
const error = ref("");
const activeOwnership = ref("domestic_passenger");
const activeLetter = ref("");

const OWNERSHIP_ORDER = ["domestic_passenger", "joint_venture", "import", "commercial"];

onMounted(async () => {
  try {
    tree.value = await getCatalogTree();
  } catch (err) {
    error.value = err.message;
  } finally {
    loading.value = false;
  }
});

const ownershipTabs = computed(() => {
  if (!tree.value) return [];
  return OWNERSHIP_ORDER
    .map((code) => ({
      code,
      label: (tree.value.ownership_labels || {})[code] || code,
      count: tree.value.brands.filter((b) => b.ownership === code).length,
    }))
    .filter((tab) => tab.count > 0);
});

const letters = computed(() => {
  if (!tree.value) return [];
  const set = new Set(
    tree.value.brands
      .filter((b) => b.ownership === activeOwnership.value && b.initial)
      .map((b) => b.initial),
  );
  return [...set].sort();
});

const visibleBrands = computed(() => {
  if (!tree.value) return [];
  return tree.value.brands.filter(
    (b) =>
      b.ownership === activeOwnership.value &&
      (!activeLetter.value || b.initial === activeLetter.value),
  );
});
</script>

<template>
  <div class="crumbs">品牌库 · <b v-if="tree">{{ tree.brands.length }} 个品牌</b></div>
  <section class="panel">
    <h1>品牌库</h1>
    <p class="muted">按归属或首字母浏览，选择品牌进入资料库。</p>

    <p v-if="loading" class="muted">正在读取品牌目录…</p>
    <p v-if="error" class="error">品牌目录不可用：{{ error }}</p>

    <template v-if="tree">
      <div class="origin-tabs">
        <button
          v-for="tab in ownershipTabs"
          :key="tab.code"
          :class="{ on: activeOwnership === tab.code }"
          @click="activeOwnership = tab.code; activeLetter = ''"
        >
          {{ tab.label }}（{{ tab.count }}）
        </button>
      </div>

      <div class="letters">
        <button :class="{ on: !activeLetter }" @click="activeLetter = ''">全部</button>
        <button
          v-for="letter in letters"
          :key="letter"
          :class="{ on: activeLetter === letter }"
          @click="activeLetter = letter"
        >
          {{ letter }}
        </button>
      </div>

      <div class="brand-grid">
        <router-link
          v-for="brand in visibleBrands"
          :key="brand.brand_id"
          class="brand-card"
          :to="`/library/${encodeURIComponent(brand.brand_id)}`"
        >
          <span class="initial">{{ brand.initial || brand.name_cn.slice(0, 1) }}</span>
          <span class="meta">
            <b>{{ brand.name_cn }}</b>
            <small v-if="brand.name_en">{{ brand.name_en }}</small>
            <small class="muted">{{ brand.series_count }} 车系</small>
          </span>
        </router-link>
      </div>
    </template>
  </section>
</template>

<style scoped>
h1 { margin: 4px 0; color: var(--primary); font-size: 22px; }
.crumbs { padding: 0 0 10px; color: var(--muted); font-size: 13px; }
.crumbs b { color: var(--ink); }
.origin-tabs { display: flex; gap: 6px; margin: 12px 0; flex-wrap: wrap; }
.origin-tabs button {
  border: 1px solid var(--border);
  background: #fff;
  border-radius: var(--radius-btn);
  padding: 7px 14px;
  min-height: 36px;
  color: var(--ink);
}
.origin-tabs button.on { background: var(--primary); border-color: var(--primary); color: #fff; }
.letters { display: flex; gap: 4px; flex-wrap: wrap; margin-bottom: 14px; }
.letters button {
  border: 0;
  background: none;
  color: var(--primary);
  min-width: 30px;
  min-height: 30px;
  border-radius: var(--radius-btn);
}
.letters button:hover, .letters button.on { background: var(--primary-soft); }
.brand-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(180px, 1fr));
  gap: 10px;
}
.brand-card {
  display: flex;
  gap: 10px;
  align-items: center;
  border: 1px solid var(--line);
  border-radius: var(--radius-btn);
  padding: 10px;
  background: #fff;
  min-height: 62px;
  color: var(--ink);
}
.brand-card:hover { border-color: var(--primary); background: var(--primary-soft); }
.initial {
  width: 38px;
  height: 38px;
  border-radius: var(--radius-btn);
  background: var(--primary);
  color: #fff;
  display: grid;
  place-items: center;
  font-weight: 700;
  flex: none;
}
.meta { display: flex; flex-direction: column; line-height: 1.35; }
.meta small { color: var(--muted); font-size: 12px; }
.error { color: var(--danger); }
</style>
