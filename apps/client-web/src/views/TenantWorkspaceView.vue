<script setup>
import { computed, onMounted, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import {
  apiUrl,
  apiBase,
  getCatalogTree,
  getBrandDetail,
  getDemoDirectory,
  getUploadSchema,
  tenantIdentity,
  listTenantTasks,
  getTenantTask,
  createTenantTask,
  addTenantTaskFact,
  addTenantTaskPending,
  resolveTenantTaskPending,
  setTenantTaskProgress,
  handoffTenantTask,
  buildTenantTaskCard,
  tenantUsageSummary,
} from "../api";
import {
  createFencing,
  describeDenial,
  licenseStateLabel,
  progressLabel,
  splitPendingItems,
  usageSummaryText,
} from "../tenant-workspace/logic.js";

/* 独立租户工作区（第三阶段最小产品，演示身份）。
 * 与中台入口共享同一套技术卡管道与证据结构；本页只做独立租户的最小闭环：
 * 身份 → 选车 + 任务描述 → 自动准备技术卡 → 手机打开原页 →
 * 确认事实/待查项 → 同租户交接。临时任务没有工单业务状态。 */

const STATUS_META = {
  ready: { label: "资料可用", cls: "ok" },
  conditional: { label: "配置待确认", cls: "warn" },
  missing: { label: "未找到", cls: "none" },
  restricted: { label: "访问受限", cls: "warn" },
  error: { label: "读取失败", cls: "err" },
};

const route = useRoute();
const router = useRouter();

/* ---- 身份（演示） ---- */
const demoMembers = ref([]);
const demoMember = ref(String(route.query.member || ""));
const identity = ref(null);
const identityError = ref(null);
const directoryError = ref("");

/* ---- 任务 ---- */
const tasks = ref([]);
const activeTask = ref(null);
const taskBusy = ref(false);
const taskError = ref(null);
const newVehicle = ref({ brand_id: "", series_id: "" });
const newIntent = ref("");
const newVisibility = ref("task_private");
const brands = ref([]);
const seriesOptions = ref([]);
const factsText = ref("");
const factsSource = ref("");
const pendingText = ref("");
const handoffTarget = ref("");
const usage = ref(null);

/* ---- 技术卡 ---- */
const card = ref(null);
const cardLoading = ref(false);
const cardError = ref(null);
const cardFence = createFencing();
const taskFence = createFencing();

const docTypes = ref([]);

const pending = computed(() => splitPendingItems(activeTask.value?.pending_items));
const progress = computed(() => progressLabel(activeTask.value?.reading_progress));

async function loadDirectory() {
  directoryError.value = "";
  try {
    const directory = await getDemoDirectory();
    demoMembers.value = (directory.members || []).filter((member) => member.active);
  } catch (err) {
    directoryError.value = describeDenial(err.status ? err.message : "", err.message).message;
  }
}

async function selectMember(memberId) {
  demoMember.value = memberId;
  identity.value = null;
  identityError.value = null;
  tasks.value = [];
  closeTask();
  if (!memberId) return;
  try {
    identity.value = await tenantIdentity(memberId);
  } catch (err) {
    identityError.value = describeDenial(err.message, err.message);
    return;
  }
  await refreshTasks();
  refreshUsage();
}

async function refreshTasks() {
  if (!demoMember.value) return;
  try {
    const result = await listTenantTasks(demoMember.value);
    tasks.value = result.tasks || [];
  } catch (err) {
    taskError.value = describeDenial(err.message, err.message);
  }
}

async function refreshUsage() {
  if (!demoMember.value) return;
  try {
    usage.value = await tenantUsageSummary(demoMember);
  } catch {
    usage.value = null; // 用量摘要失败不影响维修主流程
  }
}

async function loadSeries(brandId) {
  seriesOptions.value = [];
  newVehicle.value.series_id = "";
  if (!brandId) return;
  try {
    const detail = await getBrandDetail(brandId);
    seriesOptions.value = detail.series || [];
  } catch {
    seriesOptions.value = []; // 目录加载失败时只能手输，后端仍会校验
  }
}

async function createTask() {
  taskError.value = null;
  if (!newVehicle.value.brand_id || !newVehicle.value.series_id || !newIntent.value.trim()) return;
  taskBusy.value = true;
  try {
    const brand = brands.value.find((item) => item.brand_id === newVehicle.value.brand_id);
    const series = seriesOptions.value.find((item) => item.series_id === newVehicle.value.series_id);
    const task = await createTenantTask(demoMember.value, {
      vehicle: {
        brand_id: newVehicle.value.brand_id,
        series_id: newVehicle.value.series_id,
        display: `${brand?.name_cn || ""} ${series?.name_cn || ""}`.trim(),
      },
      intent_text: newIntent.value.trim(),
      visibility: newVisibility.value,
    });
    newIntent.value = "";
    await refreshTasks();
    openTask(task);
  } catch (err) {
    taskError.value = describeDenial(err.message, err.message);
  } finally {
    taskBusy.value = false;
  }
}

async function openTask(task) {
  const seq = taskFence.next();
  cardFence.invalidate();
  card.value = null;
  cardError.value = null;
  taskError.value = null;
  handoffTarget.value = "";
  try {
    const detail = await getTenantTask(demoMember.value, task.task_id);
    if (taskFence.isFresh(seq)) activeTask.value = detail;
  } catch (err) {
    if (taskFence.isFresh(seq)) taskError.value = describeDenial(err.message, err.message);
  }
}

function closeTask() {
  taskFence.invalidate();
  cardFence.invalidate();
  activeTask.value = null;
  card.value = null;
  cardError.value = null;
}

async function buildCard() {
  if (!activeTask.value) return;
  const task = activeTask.value;
  const seq = cardFence.next();
  card.value = null; // 换任务/重新生成时旧证据立即失效
  cardLoading.value = true;
  cardError.value = null;
  try {
    const result = await buildTenantTaskCard(demoMember.value, {
      task_id: task.task_id,
      brand_id: task.vehicle.brand_id,
      series_id: task.vehicle.series_id,
      intent_text: task.intent_text,
      operation_id: `card_${task.task_id}_${seq}`,
    });
    if (cardFence.isFresh(seq)) card.value = result;
  } catch (err) {
    if (cardFence.isFresh(seq)) cardError.value = describeDenial(err.message, err.message);
  } finally {
    if (cardFence.isFresh(seq)) cardLoading.value = false;
  }
}

async function addFact() {
  if (!activeTask.value || !factsText.value.trim()) return;
  taskError.value = null;
  try {
    activeTask.value = await addTenantTaskFact(
      demoMember.value,
      activeTask.value.task_id,
      factsText.value.trim(),
      factsSource.value.trim(),
    );
    factsText.value = "";
    factsSource.value = "";
  } catch (err) {
    taskError.value = describeDenial(err.message, err.message);
  }
}

async function addPending() {
  if (!activeTask.value || !pendingText.value.trim()) return;
  taskError.value = null;
  try {
    activeTask.value = await addTenantTaskPending(
      demoMember.value,
      activeTask.value.task_id,
      pendingText.value.trim(),
    );
    pendingText.value = "";
  } catch (err) {
    taskError.value = describeDenial(err.message, err.message);
  }
}

async function resolvePending(item) {
  if (!activeTask.value) return;
  try {
    activeTask.value = await resolveTenantTaskPending(
      demoMember.value,
      activeTask.value.task_id,
      item.id,
    );
  } catch (err) {
    taskError.value = describeDenial(err.message, err.message);
  }
}

async function handoff() {
  if (!activeTask.value || !handoffTarget.value) return;
  taskError.value = null;
  try {
    activeTask.value = await handoffTenantTask(
      demoMember.value,
      activeTask.value.task_id,
      handoffTarget.value,
    );
    await refreshTasks();
    handoffTarget.value = "";
  } catch (err) {
    taskError.value = describeDenial(err.message, err.message);
  }
}

async function recordProgress(item) {
  if (!activeTask.value || !item.chunk_id) return;
  try {
    activeTask.value = await setTenantTaskProgress(
      demoMember.value,
      activeTask.value.task_id,
      item.chunk_id,
    );
  } catch {
    // 进度记录失败不阻断阅读
  }
}

function openReader(item) {
  if (item && item.chunk_id) {
    recordProgress(item); // 恢复位置用；阅读状态不是施工状态
    router.push(`/reader/${encodeURIComponent(item.chunk_id)}`);
  }
}

/** 原页打开走租户受控入口：后端按渠道/租户许可判定并记录用量回执。
 * 拒绝时新窗口显示 JSON 错误码（分层许可态）。 */
function openOriginal(doc) {
  const params = new URLSearchParams({
    demo_member: demoMember.value,
    task_id: activeTask.value?.task_id || "",
    oss_key: doc.oss_key,
    base: apiBase(),
  });
  window.open(apiUrl(`/tenant/workspace/demo/open-original?${params}`), "_blank", "noopener");
}

function pageImages(item) {
  return (item.page_images || []).map((img) => ({ ...img, fullUrl: apiUrl(img.url) }));
}

const licenseBadge = computed(() => licenseStateLabel(card.value?.source_license_state));

const handoffCandidates = computed(() =>
  demoMembers.value.filter(
    (member) =>
      member.tenant_id === identity.value?.tenant?.tenant_id &&
      member.member_id !== demoMember.value,
  ),
);

watch(demoMember, () => {
  /* 切换身份立即失效旧卡与旧任务，防止跨身份内容残留 */
  closeTask();
});

onMounted(async () => {
  await loadDirectory();
  try {
    const tree = await getCatalogTree();
    brands.value = tree.brands || [];
  } catch {
    brands.value = [];
  }
  try {
    const schema = await getUploadSchema();
    docTypes.value = schema.doc_types || [];
  } catch {
    docTypes.value = [];
  }
  if (demoMember.value) {
    await selectMember(demoMember.value);
  }
});
</script>

<template>
  <div class="crumbs">
    <router-link to="/">首页</router-link>
    → <span class="step-on">独立租户工作区（演示）</span>
  </div>

  <section class="panel">
    <header class="ws-head">
      <div>
        <h1>独立租户工作区</h1>
        <p class="muted small">
          只购知识库的门店入口：选车 + 描述任务即可开始查证。演示身份仅限本机；实际租户开放需中台网关身份/权益接口就绪。
        </p>
      </div>
    </header>

    <!-- 身份 -->
    <article class="ws-section identity">
      <h2>当前身份</h2>
      <p v-if="directoryError" class="error">演示身份名册不可用：{{ directoryError }}</p>
      <div class="member-row">
        <select
          v-model="demoMember"
          aria-label="选择演示身份"
          @change="selectMember(demoMember)"
        >
          <option value="">— 选择演示身份 —</option>
          <option v-for="member in demoMembers" :key="member.member_id" :value="member.member_id">
            {{ member.tenant_name }} · {{ member.store_name }} · {{ member.member_name }}
          </option>
        </select>
        <span class="muted small">切换身份立即失效旧卡旧任务</span>
      </div>
      <p v-if="identityError" class="error">
        {{ identityError.title }}：{{ identityError.message }}
      </p>
      <div v-if="identity" class="id-card">
        <div class="id-line">
          <b>{{ identity.tenant.tenant_name }}</b> · {{ identity.store.store_name }} ·
          {{ identity.member.member_name }}
          <span v-for="role in identity.member.roles" :key="role" class="tag">{{ role }}</span>
        </div>
        <div class="id-line">
          <span class="tag" :class="identity.entitlements.knowledge_base ? 'ok' : 'bad'">
            {{ identity.entitlements.knowledge_base ? "知识库权益已开通" : "缺知识库权益" }}
          </span>
          <span class="tag" :class="identity.tenant.subscription_state === 'active' ? 'ok' : 'bad'">
            {{ identity.tenant.subscription_state === "active" ? "订阅有效" : "订阅已到期" }}
          </span>
          <span class="tag">{{ identity.demo_mode ? "演示渠道" : identity.channel }}</span>
        </div>
        <p v-if="!identity.entitlements.knowledge_base" class="muted small warn-text">
          缺权益时不能取得受限内容：任务列表、技术卡与原页都会被拒绝。
        </p>
        <ul v-if="(identity.notices || []).length" class="muted small">
          <li v-for="(notice, i) in identity.notices" :key="i">{{ notice }}</li>
        </ul>
      </div>
    </article>

    <template v-if="identity && identity.entitlements.knowledge_base">
      <!-- 任务列表 + 新建 -->
      <article class="ws-section">
        <h2>维修任务</h2>
        <div class="task-new">
          <div class="row">
            <select v-model="newVehicle.brand_id" aria-label="选择品牌" @change="loadSeries(newVehicle.brand_id)">
              <option value="">选择品牌</option>
              <option v-for="brand in brands" :key="brand.brand_id" :value="brand.brand_id">
                {{ brand.name_cn }}
              </option>
            </select>
            <select v-model="newVehicle.series_id" aria-label="选择车系">
              <option value="">选择车系</option>
              <option v-for="series in seriesOptions" :key="series.series_id" :value="series.series_id">
                {{ series.name_cn }}
              </option>
            </select>
          </div>
          <div class="row">
            <input
              v-model="newIntent"
              placeholder="描述维修任务，例：更换制动液 / 发动机故障灯亮"
              @keyup.enter="createTask"
            />
            <select v-model="newVisibility" aria-label="可见范围">
              <option value="task_private">仅本人</option>
              <option value="store_private">本店可见</option>
              <option value="enterprise_shared">企业共享</option>
            </select>
            <button class="btn btn-cta" :disabled="taskBusy || !newVehicle.series_id || !newIntent.trim()" @click="createTask">
              {{ taskBusy ? "创建中…" : "新建任务" }}
            </button>
          </div>
          <p class="muted small">临时任务默认仅本人可见；没有车主授权、完工、交车、质检或回访等工单状态。</p>
        </div>

        <p v-if="taskError" class="error">{{ taskError.title }}：{{ taskError.message }}</p>

        <ul class="task-list">
          <li
            v-for="task in tasks"
            :key="task.task_id"
            role="button"
            tabindex="0"
            :class="{ active: activeTask && activeTask.task_id === task.task_id }"
            @click="openTask(task)"
            @keyup.enter="openTask(task)"
          >
            <div class="task-main">
              <b>{{ task.vehicle.display || `${task.vehicle.brand_id} / ${task.vehicle.series_id}` }}</b>
              <span class="muted">{{ task.intent_text }}</span>
            </div>
            <div class="task-side">
              <span class="tag">{{ { task_private: "仅本人", store_private: "本店", enterprise_shared: "企业共享" }[task.visibility] }}</span>
              <span v-if="!task.is_creator" class="tag">交接自 {{ task.created_by }}</span>
              <span class="muted small">{{ task.pending_items.filter((i) => !i.resolved_at).length }} 项待查</span>
            </div>
          </li>
        </ul>
        <p v-if="!tasks.length" class="muted small">暂无可见任务：新建一个，或请同事把任务交接给你。</p>
      </article>

      <!-- 任务详情 -->
      <template v-if="activeTask">
        <article class="ws-section task-detail">
          <header class="detail-head">
            <div>
              <h2>{{ activeTask.vehicle.display || "维修任务" }}</h2>
              <p class="muted small">
                {{ activeTask.intent_text }} · 可见范围：{{
                  { task_private: "仅本人", store_private: "本店", enterprise_shared: "企业共享" }[activeTask.visibility]
                }}
              </p>
              <p class="muted small">{{ progress.label }}</p>
            </div>
            <button class="btn btn-sm" @click="closeTask">关闭</button>
          </header>

          <p v-if="taskError" class="error">{{ taskError.title }}：{{ taskError.message }}</p>

          <!-- 技术卡 -->
          <div class="card-block">
            <div class="row">
              <button class="btn btn-cta" :disabled="cardLoading" @click="buildCard">
                {{ cardLoading ? "正在严格检索…" : card ? "重新生成技术卡" : "生成技术卡" }}
              </button>
              <span v-if="card" class="tag" :class="STATUS_META[card.card_status === 'ready' ? 'ready' : card.card_status]?.cls">
                {{ card.card_status }}
              </span>
              <span v-if="card" class="tag" :class="licenseBadge.cls">{{ licenseBadge.label }}</span>
            </div>
            <p v-if="licenseBadge.note" class="muted small">{{ licenseBadge.note }}</p>
            <p v-if="cardError" class="error">{{ cardError.title }}：{{ cardError.message }}</p>
            <p v-if="card?.usage" class="muted small">
              用量回执：{{ card.usage.deduplicated ? "命中去重（同一底层操作，不重复计量）" : "新操作已记录" }}
              <code class="op-id">{{ card.usage.operation_id }}</code>
            </p>

            <template v-if="card">
              <div class="evidence" v-for="item in card.evidence.items || []" :key="item.chunk_id">
                <h3 role="button" tabindex="0" @click="openReader(item)" @keyup.enter="openReader(item)">
                  {{ item.section_title || "证据片段" }}
                  <span class="muted small">
                    {{ item.source_file || "" }}
                    <template v-if="item.page_start">· P.{{ item.page_start }}<template v-if="item.page_end && item.page_end !== item.page_start">-{{ item.page_end }}</template></template>
                  </span>
                </h3>
                <p class="evi-text">{{ item.text }}</p>
                <div v-if="pageImages(item).length" class="img-row">
                  <a v-for="img in pageImages(item).slice(0, 3)" :key="img.page" :href="img.fullUrl" target="_blank" rel="noopener" @click.stop>
                    <img :src="img.fullUrl" :alt="img.label" loading="lazy" />
                    <span>P.{{ img.page }}</span>
                  </a>
                </div>
                <button class="btn btn-sm" @click="openReader(item)">打开阅读器（记录阅读位置）</button>
              </div>
              <p v-if="!(card.evidence.items || []).length" class="muted small">
                {{ card.evidence.message || "未检索到证据：这不代表该车型没有资料。" }}
              </p>
              <div v-if="(card.originals.results || []).length" class="origins">
                <h4>原件阅读（按渠道/租户许可判定）</h4>
                <div v-for="doc in card.originals.results" :key="doc.oss_key" class="doc-row">
                  <span class="doc-title">{{ doc.title }}</span>
                  <button class="btn btn-sm" @click="openOriginal(doc)">打开原页</button>
                </div>
              </div>
              <ul v-if="(card.notices || []).length" class="muted small notices">
                <li v-for="(notice, i) in card.notices" :key="i">{{ notice }}</li>
              </ul>
            </template>
          </div>

          <!-- 确认事实 -->
          <div class="facts-block">
            <h3>已确认事实（{{ activeTask.confirmed_facts.length }}）</h3>
            <ul>
              <li v-for="fact in activeTask.confirmed_facts" :key="fact.id">
                <b>{{ fact.text }}</b>
                <span v-if="fact.source_ref" class="muted small">（{{ fact.source_ref }}）</span>
                <span class="muted small">— {{ fact.confirmed_by }}</span>
              </li>
            </ul>
            <div class="row">
              <input v-model="factsText" placeholder="补充实测值/配置，例：制动液规格 DOT4" @keyup.enter="addFact" />
              <input v-model="factsSource" class="narrow" placeholder="来源（可选）" />
              <button class="btn" :disabled="!factsText.trim()" @click="addFact">记录事实</button>
            </div>
          </div>

          <!-- 待查项 -->
          <div class="pending-block">
            <h3>待查项（{{ pending.openCount }} 未决）</h3>
            <ul>
              <li v-for="item in pending.open" :key="item.id">
                {{ item.text }}
                <button class="btn btn-sm" @click="resolvePending(item)">标记已查</button>
              </li>
              <li v-for="item in pending.resolved" :key="item.id" class="resolved">
                ✓ {{ item.text }}
              </li>
            </ul>
            <div class="row">
              <input v-model="pendingText" placeholder="记录待查项，例：确认加注量上限" @keyup.enter="addPending" />
              <button class="btn" :disabled="!pendingText.trim()" @click="addPending">添加待查</button>
            </div>
          </div>

          <!-- 交接 -->
          <div class="handoff-block">
            <h3>交接给同租户成员</h3>
            <div class="row">
              <select v-model="handoffTarget" aria-label="选择交接对象">
                <option value="">— 选择成员 —</option>
                <option v-for="member in handoffCandidates" :key="member.member_id" :value="member.member_id">
                  {{ member.store_name }} · {{ member.member_name }}
                </option>
              </select>
              <button class="btn" :disabled="!handoffTarget" @click="handoff">确认交接</button>
            </div>
            <p class="muted small">
              授权不随任务转移：接手人打开受限内容时仍按其本人身份与当次许可判定取得授权。
            </p>
          </div>
        </article>
      </template>
    </template>

    <footer v-if="usage" class="muted small usage-line">{{ usageSummaryText(usage) }}</footer>
  </section>
</template>

<style scoped>
.crumbs { padding: 0 0 10px; color: var(--muted); font-size: 13px; }
.crumbs .step-on { color: var(--primary); font-weight: 600; }
h1 { margin: 4px 0 6px; color: var(--primary); font-size: 22px; }
.ws-section {
  border: 1px solid var(--line);
  border-radius: var(--radius-card);
  background: #fff;
  padding: 14px 16px;
  margin-bottom: 14px;
}
.ws-section h2 { margin: 0 0 10px; font-size: 16px; color: var(--primary); }
.ws-section h3 { margin: 12px 0 6px; font-size: 14.5px; color: var(--ink); }
.small { font-size: 12.5px; }
.muted { color: var(--muted); }
.warn-text { color: var(--warning); }
.error { color: var(--danger); font-size: 13.5px; }
.member-row, .row { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; margin: 6px 0; }
.row input { flex: 1; min-width: 200px; }
.row input.narrow { flex: 0 1 160px; min-width: 120px; }
.row select, .row input, .member-row select {
  border: 1px solid var(--border);
  border-radius: var(--radius-btn);
  padding: 9px 12px;
  font: inherit;
  min-height: 42px;
}
.tag {
  display: inline-block;
  border: 1px solid var(--border);
  border-radius: 999px;
  padding: 2px 10px;
  font-size: 12px;
  color: var(--muted);
  background: #fff;
  margin-right: 4px;
}
.tag.ok { color: var(--success); border-color: var(--success); }
.tag.bad { color: var(--danger); border-color: var(--danger); }
.tag.warn { color: var(--warning); border-color: var(--warning); }
.tag.none { color: var(--muted); }
.tag.err { color: var(--danger); border-color: var(--danger); }
.id-card { border-left: 3px solid var(--primary); background: var(--bg-alt); border-radius: 6px; padding: 10px 12px; margin-top: 8px; }
.id-line { display: flex; align-items: center; flex-wrap: wrap; gap: 6px; margin: 4px 0; font-size: 14px; }
.task-list { list-style: none; margin: 10px 0 0; padding: 0; }
.task-list li {
  display: flex;
  justify-content: space-between;
  gap: 10px;
  flex-wrap: wrap;
  border: 1px solid var(--line);
  border-radius: var(--radius-btn);
  padding: 10px 12px;
  margin-top: 8px;
  cursor: pointer;
}
.task-list li:hover, .task-list li.active { border-color: var(--primary); background: var(--primary-soft); }
.task-main { display: flex; flex-direction: column; gap: 2px; }
.task-side { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.detail-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 10px; flex-wrap: wrap; }
.card-block, .facts-block, .pending-block, .handoff-block {
  border-top: 1px dashed var(--line);
  margin-top: 12px;
  padding-top: 10px;
}
.facts-block ul, .pending-block ul { margin: 4px 0; padding-left: 18px; font-size: 13.5px; line-height: 1.9; }
.pending-block li.resolved { color: var(--muted); }
.pending-block li button { margin-left: 8px; }
.evidence {
  border: 1px solid var(--line);
  border-left: 4px solid var(--primary);
  border-radius: var(--radius-btn);
  padding: 12px;
  margin: 10px 0;
}
.evidence h3 { margin: 0 0 6px; cursor: pointer; font-size: 15px; color: var(--primary); }
.evi-text { background: var(--bg-alt); border-radius: var(--radius-btn); padding: 10px; line-height: 1.7; white-space: pre-wrap; margin: 6px 0; }
.img-row { display: flex; gap: 10px; flex-wrap: wrap; margin: 8px 0; }
.img-row a { display: flex; flex-direction: column; gap: 4px; color: var(--muted); font-size: 12px; }
.img-row img { width: 130px; border: 1px solid var(--line); border-radius: var(--radius-btn); background: #fff; }
.origins h4 { margin: 8px 0 4px; font-size: 13.5px; }
.doc-row { display: flex; align-items: center; justify-content: space-between; gap: 8px; flex-wrap: wrap; border: 1px solid var(--line); border-radius: var(--radius-btn); padding: 8px 10px; margin-top: 6px; }
.doc-title { font-size: 13.5px; }
.op-id { font-size: 11px; color: var(--muted); }
.notices { border-left: 3px solid var(--warning); background: #fffdf6; padding: 6px 10px; margin-top: 8px; }
.usage-line { line-height: 1.8; }
.btn-sm { min-height: 32px; padding: 5px 12px; }
</style>
