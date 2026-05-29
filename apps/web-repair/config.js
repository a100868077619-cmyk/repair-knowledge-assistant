// 生产环境：API 固定走同域名反代 /kb/api
// 本地开发可通过 URL 参数 api_base 覆盖，或在 app.js 中回退到 127.0.0.1:8080
window.REPAIR_API_BASE = "/kb/api";
