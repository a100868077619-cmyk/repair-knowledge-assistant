const { loadLatestResult } = require("../../lib/state");

Page({
  data: {
    images: [],
    current: 0,
    title: "原文页图",
    metaText: "",
  },

  onLoad(options) {
    const result = loadLatestResult();
    const evidenceIndex = Number(options.index || 0);
    const imageIndex = Number(options.imageIndex || 0);
    const images = result && result.evidence && result.evidence[evidenceIndex]
      ? result.evidence[evidenceIndex].pageImages || []
      : [];
    const current = Math.max(0, Math.min(imageIndex, images.length - 1));
    this.setData({
      images,
      current,
      title: images[current] ? images[current].label : "原文页图",
      metaText: this.buildMetaText(images, current),
    });
  },

  onShareAppMessage() {
    return {
      title: this.data.title || "原文页图",
      path: "/pages/query/index",
    };
  },

  handleSwiperChange(event) {
    const current = Number(event.detail.current || 0);
    const image = this.data.images[current];
    this.setData({
      current,
      title: image ? image.label : "原文页图",
      metaText: this.buildMetaText(this.data.images, current),
    });
  },

  buildMetaText(images, current) {
    if (!Array.isArray(images) || images.length === 0) {
      return "暂无页图";
    }
    const image = images[current] || images[0];
    if (image && image.page) {
      return `第 ${image.page} 页 | ${current + 1} / ${images.length}`;
    }
    return `${current + 1} / ${images.length}`;
  },

  previewCurrent() {
    const images = this.data.images || [];
    const current = this.data.current || 0;
    if (!images.length) {
      return;
    }
    wx.previewImage({
      current: images[current].url,
      urls: images.map((item) => item.url),
    });
  },

  goPrev() {
    const current = this.data.current || 0;
    if (current <= 0) {
      return;
    }
    this.setData({
      current: current - 1,
      title: this.data.images[current - 1] ? this.data.images[current - 1].label : "原文页图",
      metaText: this.buildMetaText(this.data.images, current - 1),
    });
  },

  goNext() {
    const current = this.data.current || 0;
    const images = this.data.images || [];
    if (current >= images.length - 1) {
      return;
    }
    this.setData({
      current: current + 1,
      title: images[current + 1] ? images[current + 1].label : "原文页图",
      metaText: this.buildMetaText(images, current + 1),
    });
  },

  backToResults() {
    wx.navigateBack({
      delta: 1,
      fail() {
        wx.redirectTo({
          url: "/pages/result/index",
        });
      },
    });
  },
});
