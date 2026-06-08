App({
  globalData: {
    // 生产环境指向 ECS API（通过 Nginx 反代）
    // 开发环境可改为 http://127.0.0.1:8080
    apiBase: "https://api.xinhangjia.cn",
    latestQueryPayload: null,
    latestQueryResult: null,
  },
});
