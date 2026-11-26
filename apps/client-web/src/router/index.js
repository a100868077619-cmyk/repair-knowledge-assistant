import { createRouter, createWebHistory } from "vue-router";
import HomeView from "../views/HomeView.vue";
import BrandsView from "../views/BrandsView.vue";
import SeriesView from "../views/SeriesView.vue";
import ModelView from "../views/ModelView.vue";
import SearchView from "../views/SearchView.vue";
import ReaderView from "../views/ReaderView.vue";
import TechnicalCardView from "../views/TechnicalCardView.vue";
import TenantWorkspaceView from "../views/TenantWorkspaceView.vue";

export const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: "/", name: "home", component: HomeView },
    { path: "/brands", name: "brands", component: BrandsView },
    { path: "/library/:brandId", name: "series", component: SeriesView },
    { path: "/library/:brandId/:seriesId", name: "model", component: ModelView },
    { path: "/search", name: "search", component: SearchView },
    { path: "/reader/:chunkId", name: "reader", component: ReaderView },
    { path: "/card", name: "technical-card", component: TechnicalCardView },
    { path: "/tenant", name: "tenant-workspace", component: TenantWorkspaceView },
  ],
});
