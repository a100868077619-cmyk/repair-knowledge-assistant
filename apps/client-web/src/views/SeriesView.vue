<script setup>
import { onMounted, ref } from "vue";
import { useRoute } from "vue-router";
import { getBrandDetail } from "../api";

const route = useRoute();
const detail = ref(null);
const loading = ref(true);
const error = ref("");

const DRILL_LABELS = {
  model_year: "年款",
  model: "车型",
  cc: "排量",
  engine_no: "发动机",
  fuel_type: "燃油类型",
  Chassis_code: "底盘码",
  transmission_detail: "变速器",
  driving_mode: "驱动方式",
  body_type: "车身形式",
  factory: "工厂",
  notes: "备注",
};

onMounted(async () => {
  try {
    detail.value = await getBrandDetail(route.params.brandId);
  } catch (err) {
    error.value = err.message;
  } finally {
    loading.value = false;
  }
});

function yearText(series) {
  if (!series.year_range || series.year_range.length < 2) {
    return series.years.length === 1 ? series.years[0] : "年份待补充";
  }
  const [first, last] = series.year_range;
  return first === last ? first : `${first} – ${last}`;
}
</script>

<template>
  <div class="crumbs">
    <router-link to="/brands">品牌库</router-link> →
    <span class="step-on">② 选择车系</span> → 选择年款/变体 → 资料类型
  </div>
  <section class="panel">
    <p v-if="loading" class="muted">正在读取车系目录…</p>
    <p v-if="error" class="error">车系目录不可用：{{ error }}</p>

    <template v-if="detail">
      <h1>
        {{ detail.brand.name_cn }}
        <small v-if="detail.brand.name_en" class="muted">{{ detail.brand.name_en }}</small>
      </h1>
      <p class="muted">
        {{ detail.brand.series_count }} 个车系
        <template v-if="detail.brand.drill_config.length">
          · 下钻维度：
          <span v-for="dim in detail.brand.drill_config" :key="dim" class="tag">{{ DRILL_LABELS[dim] || dim }}</span>
        </template>
      </p>

      <div class="series-grid">
        <router-link
          v-for="series in detail.series"
          :key="series.series_id"
          class="series-card"
          :to="`/library/${encodeURIComponent(detail.brand.brand_id)}/${encodeURIComponent(series.series_id)}`"
        >
          <b>{{ series.name_cn }}</b>
          <span class="yrs">{{ yearText(series) }}</span>
          <span v-if="series.fuel_types.length" class="yrs">{{ series.fuel_types.slice(0, 3).join(" / ") }}</span>
        </router-link>
      </div>
    </template>
  </section>
</template>

<style scoped>
.crumbs { padding: 0 0 10px; color: var(--muted); font-size: 13px; }
.crumbs .step-on { color: var(--primary); font-weight: 600; }
h1 { margin: 4px 0; color: var(--primary); font-size: 22px; }
h1 small { font-weight: 400; font-size: 15px; margin-left: 6px; }
.series-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(180px, 1fr));
  gap: 10px;
  margin-top: 12px;
}
.series-card {
  border: 1px solid var(--line);
  border-radius: var(--radius-btn);
  padding: 12px;
  background: #fff;
  min-height: 76px;
  display: flex;
  flex-direction: column;
  gap: 5px;
  color: var(--ink);
}
.series-card:hover { border-color: var(--primary); background: var(--primary-soft); }
.series-card b { color: var(--primary); }
.yrs { color: var(--muted); font-size: 12px; }
.error { color: var(--danger); }
</style>
