const { loadLatestResult } = require("../../lib/state");

Page({
  data: {
    result: null,
    emptyText: "暂无查询结果。",
    issueSummary: "",
    emptyTips: [
      "先试完整故障码，例如 C113486。",
      "补上品牌或车型，例如 比亚迪秦 / AION Y。",
      "页图类问题可直接写系统或资料类型，例如 ECU端子图。",
    ],
  },

  onLoad() {
    this.loadResult();
  },

  onShow() {
    this.loadResult();
  },

  onShareAppMessage() {
    const result = this.data.result;
    const question = result && result.question ? result.question : "汽修资料检索";
    return {
      title: question,
      path: `/pages/query/index?q=${encodeURIComponent(question)}`,
    };
  },

  loadResult() {
    const result = loadLatestResult();
    const issues = result && result.verification && Array.isArray(result.verification.issues)
      ? result.verification.issues
      : [];
    this.setData({
      result: result || null,
      issueSummary: issues.length > 0
        ? issues.map((item) => item.message || item.code || "规则提示").join("；")
        : "",
    });
  },

  openImageViewer(event) {
    const index = Number(event.currentTarget.dataset.index || 0);
    const imageIndex = Number(event.currentTarget.dataset.imageIndex || 0);
    wx.navigateTo({
      url: `/pages/image-viewer/index?index=${index}&imageIndex=${imageIndex}`,
    });
  },

  previewImage(event) {
    const url = event.currentTarget.dataset.url;
    const urls = Array.isArray(event.currentTarget.dataset.urls)
      ? event.currentTarget.dataset.urls
      : String(event.currentTarget.dataset.urls || "").split(",").filter(Boolean);
    if (!url) {
      return;
    }
    wx.previewImage({
      current: url,
      urls: urls.length > 0 ? urls : [url],
    });
  },

  copyQuestion() {
    const result = this.data.result;
    const question = result && result.question ? result.question : "";
    if (!question) {
      return;
    }
    wx.setClipboardData({
      data: question,
    });
  },

  useCurrentQuestion() {
    const result = this.data.result;
    const question = result && result.question ? result.question : "";
    if (!question) {
      return;
    }
    wx.navigateTo({
      url: `/pages/query/index?q=${encodeURIComponent(question)}`,
    });
  },
});
