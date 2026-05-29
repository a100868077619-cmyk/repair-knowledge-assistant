function cleanText(value) {
  return String(value || "").trim();
}

function pageRangeLabel(pageStart, pageEnd) {
  const start = Number(pageStart);
  const end = Number(pageEnd);
  if (Number.isFinite(start) && Number.isFinite(end) && start > 0 && end > 0) {
    return start === end ? `第 ${start} 页` : `第 ${start}-${end} 页`;
  }
  if (Number.isFinite(start) && start > 0) {
    return `第 ${start} 页`;
  }
  return "页码待确认";
}

function resultTitle(item) {
  const document = item && item.document ? item.document : {};
  return document.title || item.source_file || "维修资料页面";
}

function resultMeta(item) {
  const document = item && item.document ? item.document : {};
  const parts = [
    document.brand || item.brand,
    document.model || item.model,
    document.year || item.year,
    document.system || item.system,
  ].filter(Boolean);
  return parts.length ? parts.join(" / ") : "资料归属待确认";
}

function normalizePageImages(item, apiBase) {
  const images = Array.isArray(item.page_images) ? item.page_images : [];
  return images.map((image) => ({
    page: image.page || "",
    label: image.label || (image.page ? `第 ${image.page} 页` : "原文页图"),
    url: `${apiBase}${image.url}`,
  }));
}

function compactEvidenceItem(item, apiBase) {
  const pageImages = normalizePageImages(item, apiBase);
  const primaryImage = pageImages.length > 0 ? pageImages[0] : null;
  return {
    title: resultTitle(item),
    meta: resultMeta(item),
    pageLabel: pageRangeLabel(item.page_start, item.page_end),
    snippet: cleanText(item.text),
    sourceFile: item.source_file || "",
    documentTitle: item && item.document && item.document.title ? item.document.title : "",
    manualLink: item && item.document && item.document.manual_link ? item.document.manual_link : (item.source_uri || ""),
    primaryImage,
    pageImages,
    extraImageCount: pageImages.length > 1 ? pageImages.length - 1 : 0,
    pageImageUrls: pageImages.map((image) => image.url),
    pageImageNotice: item.page_image_notice || "",
  };
}

function compactQueryResult(data, apiBase) {
  const evidence = Array.isArray(data.evidence) ? data.evidence : [];
  const verification = data.verification || {};
  return {
    question: data.question || "",
    traceId: data.trace_id || "",
    verification: {
      status: verification.status || "unknown",
      confidence: typeof verification.confidence === "number" ? verification.confidence : null,
      evidenceCount: typeof verification.evidence_count === "number" ? verification.evidence_count : evidence.length,
      issues: Array.isArray(verification.issues) ? verification.issues : [],
    },
    clarification: data.query_clarification || null,
    evidence: evidence.map((item) => compactEvidenceItem(item, apiBase)),
  };
}

module.exports = {
  compactQueryResult,
  pageRangeLabel,
};
