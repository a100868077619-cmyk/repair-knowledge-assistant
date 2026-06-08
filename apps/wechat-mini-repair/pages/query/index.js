const { health, queryRepair } = require("../../lib/api");
const { compactQueryResult } = require("../../lib/format");
const { saveLatestPayload, saveLatestResult, getQueryHistory, clearQueryHistory } = require("../../lib/state");

Page({
  data: {
    apiStatus: "正在检查查询服务...",
    question: "",
    loading: false,
    statusText: "输入维修问题后即可查询。",
    recentQuestion: "",
    quickGroups: [
      {
        title: "故障码快查",
        items: ["C113486", "B1FCD17"],
      },
      {
        title: "页图/手册类",
        items: ["2018年比亚迪秦防盗系统ECU端子图", "AION Y 识别信息"],
      },
      {
        title: "现场常用问法",
        items: ["比亚迪秦窗控系统", "秦行李箱盖调整"],
      },
    ],
    helperTips: [
      "故障码可直接输完整编码。",
      "页图类问题尽量带上车型和系统。",
      "没结果时，回去补品牌、车型或系统。",
    ],
    queryHistory: [],
  },

  onLoad(options) {
    const presetQuestion = options.q ? decodeURIComponent(options.q) : "";
    if (presetQuestion) {
      this.setData({
        question: presetQuestion,
        recentQuestion: presetQuestion,
      });
    }
    this.loadHistory();
    this.checkHealth();
  },

  onShow() {
    this.loadHistory();
    this.checkHealth(true);
  },

  onShareAppMessage() {
    const question = this.data.question || this.data.recentQuestion || "汽修资料检索";
    return {
      title: question,
      path: `/pages/query/index?q=${encodeURIComponent(question)}`,
    };
  },

  loadHistory() {
    this.setData({ queryHistory: getQueryHistory() });
  },

  clearHistory() {
    clearQueryHistory();
    this.setData({ queryHistory: [] });
  },

  async checkHealth(quiet = false) {
    try {
      const data = await health();
      this.setData({
        apiStatus: `查询服务在线，当前 ${data.chunk_count || 0} 个 chunks`,
      });
    } catch (error) {
      if (!quiet) {
        this.setData({
          apiStatus: `查询服务未连接：${error.message || "未知错误"}`,
        });
      }
    }
  },

  handleQuestionInput(event) {
    this.setData({
      question: event.detail.value,
    });
  },

  handleQuickQuestion(event) {
    const question = String(event.currentTarget.dataset.question || "").trim();
    if (!question) {
      return;
    }
    this.setData({
      question,
      recentQuestion: question,
      statusText: "已填入示例问题，可以直接查询。",
    });
  },

  async handleSubmit() {
    const question = String(this.data.question || "").trim();
    if (!question) {
      this.setData({
        statusText: "请先输入维修问题。",
      });
      return;
    }

    const payload = {
      question,
      filters: {},
      auto_override_filters: true,
      auto_relax_filters: true,
      top_k: 5,
    };

    this.setData({
      loading: true,
      statusText: "正在检索资料，云端可能需要十几秒，请稍等...",
      recentQuestion: question,
    });
    saveLatestPayload(payload);

    try {
      const app = getApp();
      const result = compactQueryResult(
        await queryRepair(payload),
        (app && app.globalData && app.globalData.apiBase) || "",
      );
      saveLatestResult(result);
      this.setData({
        statusText: result.evidence.length > 0 ? "检索完成，正在打开结果。" : "暂未找到相关资料。",
      });
      wx.navigateTo({
        url: "/pages/result/index",
      });
    } catch (error) {
      this.setData({
        statusText: `查询失败：${error.message || "未知错误"}`,
      });
    } finally {
      this.setData({
        loading: false,
      });
    }
  },
});
