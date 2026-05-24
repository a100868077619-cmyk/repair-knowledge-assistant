export function evaluateDuplicateUploadAction({
  hasFile,
  duplicateDecision,
  duplicateCandidates,
  selectedCandidate,
}) {
  if (!hasFile) {
    return {
      action: "blocked",
      message: "请先选择一个支持的汽修资料文件。",
    };
  }
  if (duplicateDecision === "cancel") {
    return {
      action: "cancelled",
      message: "本次上传已取消。",
    };
  }
  if (duplicateDecision === "reuse") {
    if (!selectedCandidate) {
      return {
        action: "blocked",
        message: "请先在可能重复资料中选择一条可复用记录。",
      };
    }
    return {
      action: "reuse",
      message: `已复用已有资料：${selectedCandidate.title || selectedCandidate.source_file || selectedCandidate.document_id}。没有重复上传 OSS。`,
    };
  }
  if (Array.isArray(duplicateCandidates) && duplicateCandidates.length > 0 && duplicateDecision !== "continue") {
    return {
      action: "blocked",
      message: "发现可能重复资料。请选择“继续上传新版本”“复用已有资料”或“取消”。",
    };
  }
  return {
    action: "upload",
    message: "",
  };
}
