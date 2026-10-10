<script setup>
import { computed, onMounted, ref } from "vue";
import { useRoute, useRouter } from "vue-router";
import { getBrandDetail, getUploadSchema } from "../api";

const route = useRoute();
const router = useRouter();
const detail = ref(null);
const docTypes = ref([]);
const loading = ref(true);
const error = ref("");

const series = computed(() => {
  if (!detail.value) return null;
  return detail.value.series.find((s) => s.series_id === route.params.seriesId) || null;
});

const ENERGY_LABELS = {
  BEV: "纯电",
  PHEV: "插混",
  EREV: "增程",
  FCEV: "氢燃料",
  ICE_GAS: "汽油",
  ICE_DIESEL: "柴油",
  HEV: "油混",
  UNKNOWN: "待确认",
};

onMounted(async () => {
  try {
    const [brandDetail, schema] = await Promise.all([
      getBrandDetail(route.params.brandId),
      getUploadSchema(),
    ]);
    detail.value = brandDetail;
    docTypes.value = schema.doc_types || [];
  } catch (err) {
    error.value = err.message;
  } finally {
    loading.value = false;
  }
});

function searchDocType(docType) {
  const brand = detail.value?.brand?.name_cn || "";
  const seriesName = series.value?.name_cn || "";
  const englishBrand = detail.value?.brand?.name_en || "";
  const modelScope = /^[a-z]$/i.test(seriesName)
    ? `${englishBrand || brand} ${seriesName}`
    : seriesName;
  router.push({
    name: "search",
    query: {
      q: `${brand} ${seriesName} ${docType.label}`.trim(),
      brand, model: modelScope, brand_id: detail.value.brand.brand_id,
      series_id: series.value.series_id, doc_type: docType.value, doc_label: docType.label,
    },
  });
}

function openTechnicalCard(docType) {
  router.push({
    name: "technical-card",
    query: {
      brand_id: detail.value.brand.brand_id,
      series_id: series.value.series_id,
      doc_type: docType.value,
    },
  });
}
</script>

<template>
  <div class="crumbs">
    <router-link to="/brands">品牌库</router-link> →
    <router-link v-if="detail" :to="`/library/${encodeURIComponent(detail.brand.brand_id)}`">
      {{ detail.brand.name_cn }}
    </router-link> →
    <span class="step-on">④ {{ series ? series.name_cn : "车型" }}</span>
  </div>
  <section class="panel">
    <p v-if="loading" class="muted">正在读取车型信息…</p>
    <p v-if="error" class="error">车型信息不可用：{{ error }}</p>
    <p v-if="!loading && !error && !series" class="error">未找到该车系。</p>

    <template v-if="series">
      <h1>{{ series.name_cn }}</h1>
      <div class="veh-info">
        <span class="kv" v-if="series.year_range.length === 2">年款范围<b>{{ series.year_range[0] }}<template v-if="series.year_range[0] !== series.year_range[1]"> – {{ series.year_range[1] }}</template></b></span>
        <span class="kv" v-if="series.fuel_types.length">燃油类型<b>{{ series.fuel_types.slice(0, 4).join(" / ") }}</b></span>
        <span class="kv" v-if="series.chassis_codes.length">底盘码<b>{{ series.chassis_codes.slice(0, 3).join(" / ") }}</b></span>
        <span class="kv" v-if="series.factories.length">工厂<b>{{ series.factories[0] }}</b></span>
        <span class="kv">变体数<b>{{ series.variant_count || series.models.length }}</b></span>
      </div>

      <h2 class="section-title">车型 / 变体</h2>
      <div class="model-row">
        <span v-for="model in series.models" :key="model.model_id" class="model-chip">
          {{ model.name_cn }}
          <em>{{ ENERGY_LABELS[model.energy_type] || model.energy_type }}</em>
        </span>
      </div>

      <h2 class="section-title">资料类型</h2>
      <p class="muted small">点击资料类型即带条件检索证据；未命中会返回"未找到精准资料"而不会凑数。「技术卡」按当前车型生成动态维修技术卡。</p>
      <div class="doc-grid">
        <div
          v-for="doc in docTypes"
          :key="doc.value"
          class="doc-card"
          role="button"
          tabindex="0"
          @click="searchDocType(doc)"
          @keyup.enter="searchDocType(doc)"
        >
          <b>{{ doc.label }}</b>
          <small class="muted">{{ doc.value }}</small>
          <button class="doc-card-card-link" @click.stop="openTechnicalCard(doc)">技术卡 →</button>
        </div>
      </div>
    </template>
  </section>
</template>

<style scoped>
.crumbs { padding: 0 0 10px; color: var(--muted); font-size: 13px; }
.crumbs .step-on { color: var(--primary); font-weight: 600; }
h1 { margin: 4px 0 10px; color: var(--primary); font-size: 22px; }
.section-title { margin: 20px 0 8px; font-size: 16px; color: var(--primary); }
.small { font-size: 12.5px; }
.veh-info { display: flex; gap: 12px; flex-wrap: wrap; }
.kv {
  background: var(--primary-soft);
  border-radius: var(--radius-btn);
  padding: 8px 12px;
  font-size: 12.5px;
  color: var(--muted);
}
.kv b { display: block; font-size: 14px; color: var(--ink); margin-top: 2px; }
.model-row { display: flex; gap: 8px; flex-wrap: wrap; }
.model-chip {
  border: 1px solid var(--border);
  border-radius: var(--radius-btn);
  padding: 6px 12px;
  background: #fff;
  font-size: 13.5px;
}
.model-chip em { color: var(--muted); font-style: normal; margin-left: 6px; font-size: 12px; }
.doc-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(160px, 1fr));
  gap: 10px;
}
.doc-card {
  border: 1px solid var(--line);
  border-radius: var(--radius-btn);
  padding: 12px;
  background: #fff;
  text-align: left;
  min-height: 70px;
  color: var(--ink);
  display: flex;
  flex-direction: column;
  gap: 4px;
  cursor: pointer;
}
.doc-card:hover { border-color: var(--primary); background: var(--primary-soft); }
.doc-card b { color: var(--primary); }
.doc-card small { font-size: 11.5px; }
.doc-card-card-link {
  border: 0;
  background: none;
  padding: 2px 0;
  margin-top: 2px;
  align-self: flex-start;
  color: var(--primary-light);
  font-size: 12.5px;
  cursor: pointer;
  text-decoration: underline;
}
.error { color: var(--danger); }
</style>
