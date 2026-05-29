const RESULT_STORAGE_KEY = "repair-mini-latest-result";

function saveLatestResult(result) {
  wx.setStorageSync(RESULT_STORAGE_KEY, result);
  const app = getApp();
  if (app && app.globalData) {
    app.globalData.latestQueryResult = result;
  }
}

function loadLatestResult() {
  const app = getApp();
  if (app && app.globalData && app.globalData.latestQueryResult) {
    return app.globalData.latestQueryResult;
  }
  return wx.getStorageSync(RESULT_STORAGE_KEY) || null;
}

function saveLatestPayload(payload) {
  const app = getApp();
  if (app && app.globalData) {
    app.globalData.latestQueryPayload = payload;
  }
}

function loadLatestPayload() {
  const app = getApp();
  return (app && app.globalData && app.globalData.latestQueryPayload) || null;
}

module.exports = {
  saveLatestResult,
  loadLatestResult,
  saveLatestPayload,
  loadLatestPayload,
};
