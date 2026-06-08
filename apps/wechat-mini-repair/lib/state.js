const RESULT_STORAGE_KEY = "repair-mini-latest-result";
const HISTORY_KEY = "repair-mini-query-history";
const MAX_HISTORY = 30;

function saveLatestResult(result) {
  wx.setStorageSync(RESULT_STORAGE_KEY, result);
  const app = getApp();
  if (app && app.globalData) {
    app.globalData.latestQueryResult = result;
  }
  // 同时保存到查询历史
  if (result && result.question) {
    addQueryHistory(result.question);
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

function getQueryHistory() {
  return wx.getStorageSync(HISTORY_KEY) || [];
}

function addQueryHistory(question) {
  if (!question || !question.trim()) return;
  let history = getQueryHistory();
  // 去重：如果已存在则移到最前
  history = history.filter(h => h.question !== question);
  history.unshift({ question, time: Date.now() });
  if (history.length > MAX_HISTORY) history = history.slice(0, MAX_HISTORY);
  wx.setStorageSync(HISTORY_KEY, history);
}

function clearQueryHistory() {
  wx.removeStorageSync(HISTORY_KEY);
}

module.exports = {
  saveLatestResult,
  loadLatestResult,
  saveLatestPayload,
  loadLatestPayload,
  getQueryHistory,
  addQueryHistory,
  clearQueryHistory,
};
