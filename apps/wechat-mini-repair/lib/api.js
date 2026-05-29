function getApiBase() {
  const app = getApp();
  return (app && app.globalData && app.globalData.apiBase) || "";
}

function request(path, options = {}) {
  const baseUrl = getApiBase().replace(/\/+$/, "");
  return new Promise((resolve, reject) => {
    wx.request({
      url: `${baseUrl}${path}`,
      method: options.method || "GET",
      data: options.data,
      timeout: options.timeout || 30000,
      header: {
        "Content-Type": "application/json",
        ...(options.header || {}),
      },
      success(response) {
        const data = response.data || {};
        if (response.statusCode >= 200 && response.statusCode < 300) {
          resolve(data);
          return;
        }
        reject(new Error(data.error || `HTTP ${response.statusCode}`));
      },
      fail(error) {
        reject(new Error(error.errMsg || "请求失败"));
      },
    });
  });
}

function health() {
  return request("/mini/health");
}

function queryRepair(payload) {
  return request("/mini/query", {
    method: "POST",
    data: payload,
    timeout: 45000,
  });
}

module.exports = {
  health,
  queryRepair,
};
