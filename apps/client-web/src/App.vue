<script setup>
import { ref } from "vue";
import { useRouter } from "vue-router";

const router = useRouter();
const question = ref("");

const navItems = [
  { label: "首页", to: "/" },
  { label: "品牌库", to: "/brands" },
];

function submitSearch() {
  const q = question.value.trim();
  if (q) {
    router.push({ name: "search", query: { q } });
  }
}

function focusSearch() {
  window.scrollTo({ top: 0 });
  const input = document.querySelector(".search input");
  if (input) {
    input.focus();
  }
}
</script>

<template>
  <header class="topbar">
    <router-link class="brandmark" to="/">
      <span class="mark">修</span>
      <span>维修知识库</span>
    </router-link>
    <nav class="tabs">
      <router-link
        v-for="item in navItems"
        :key="item.to"
        :to="item.to"
        :class="{ active: $route.path === item.to }"
      >
        {{ item.label }}
      </router-link>
    </nav>
    <div class="search">
      <input
        v-model="question"
        placeholder="车型 / 车系 / VIN / 故障码，例：宝马1系 保养灯复位"
        @keyup.enter="submitSearch"
      />
      <button type="button" @click="submitSearch">搜索</button>
    </div>
    <div class="top-right">
      <!-- P2: real tenant context; demo workspace stays loopback-only -->
      <router-link class="tenant-chip muted" to="/tenant">独立租户工作区（演示）</router-link>
      <span class="muted">简体中文</span>
      <span class="avatar">客</span>
    </div>
  </header>
  <main class="page-wrap">
    <router-view />
  </main>

  <nav class="bottom-nav" aria-label="主导航">
    <router-link to="/"><span class="ico">⌂</span>首页</router-link>
    <router-link to="/brands"><span class="ico">☰</span>品牌库</router-link>
    <button type="button" class="nav-search" @click="focusSearch">
      <span class="ico">⌕</span>搜索
    </button>
    <router-link to="/"><span class="ico">★</span>最近</router-link>
  </nav>
</template>

<style scoped>
.topbar {
  position: sticky;
  top: 0;
  z-index: 10;
  background: var(--primary);
  color: #fff;
  display: flex;
  align-items: center;
  gap: 18px;
  padding: 0 20px;
  height: 56px;
}
.brandmark {
  display: flex;
  align-items: center;
  gap: 8px;
  font-weight: 700;
  color: #fff;
  letter-spacing: 0.04em;
}
.brandmark .mark {
  width: 26px;
  height: 26px;
  border-radius: 6px;
  background: #fff;
  color: var(--primary);
  display: grid;
  place-items: center;
  font-size: 13px;
  font-weight: 700;
}
.tabs { display: flex; gap: 4px; }
.tabs a {
  color: #c9d6e8;
  padding: 8px 14px;
  border-radius: var(--radius-btn);
  min-height: 36px;
  display: inline-flex;
  align-items: center;
}
.tabs a.active, .tabs a:hover { background: rgba(255, 255, 255, 0.16); color: #fff; }
.search { flex: 1; max-width: 520px; margin-left: auto; display: flex; }
.search input {
  flex: 1;
  border: 0;
  border-radius: var(--radius-btn) 0 0 var(--radius-btn);
  padding: 9px 12px;
  font: inherit;
  min-width: 120px;
}
.search button {
  border: 0;
  background: var(--primary-light);
  color: #fff;
  border-radius: 0 var(--radius-btn) var(--radius-btn) 0;
  padding: 0 16px;
  min-height: 38px;
}
.top-right { display: flex; align-items: center; gap: 10px; font-size: 13px; }
.tenant-chip {
  border: 1px solid rgba(255, 255, 255, 0.28);
  border-radius: 999px;
  padding: 4px 12px;
}
.avatar {
  width: 30px;
  height: 30px;
  border-radius: 50%;
  background: var(--primary-light);
  display: grid;
  place-items: center;
  font-size: 13px;
}
.bottom-nav {
  display: none;
}
@media (max-width: 860px) {
  .search { display: none; }
  .top-right .muted { display: none; }
  .tabs { display: none; }
  .bottom-nav {
    position: fixed;
    bottom: 0;
    left: 0;
    right: 0;
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    background: #fff;
    border-top: 1px solid var(--line);
    z-index: 20;
    padding: 4px 0 max(4px, env(safe-area-inset-bottom));
  }
  .bottom-nav a,
  .bottom-nav .nav-search {
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 2px;
    color: var(--muted);
    font-size: 12px;
    padding: 6px 0;
    min-height: 52px;
    justify-content: center;
    background: none;
    border: 0;
    text-decoration: none;
  }
  .bottom-nav a.router-link-exact-active { color: var(--primary); font-weight: 700; }
  .bottom-nav .ico { font-size: 18px; }
  :global(.page-wrap) { padding-bottom: 80px; }
}
</style>
