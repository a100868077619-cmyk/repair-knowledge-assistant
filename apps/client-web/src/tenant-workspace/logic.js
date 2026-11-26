/* 独立租户工作区 - 可单测的纯逻辑（无 fetch、无 Vue）。
 * 边界与后端一致：演示身份不是生产接口；许可/订阅到期分开展示；
 * 重要条件不允许因客户端版本丢失 —— 不认识的必要条件必须隐藏并提示升级，
 * 绝不静默省略或误渲染。 */

export const KNOWN_CONDITION_FIELDS = new Set([
  "page_range", // 跨页图/页码范围
  "page_images", // 原页图
  "doc_type", // 资料类型
  "year_range", // 年款范围
  "engine", // 发动机/动力配置
  "chassis_code", // 底盘代码
  "connector_face", // 插接器观察面
  "footnote", // 参数脚注
  "torque", // 力矩
  "fluid_capacity", // 油液用量
  "part_number", // 件号
  "voltage", // 电压
  "measurement_unit", // 实测单位
]);

export const DENIAL_META = {
  tenant_subscription_expired: {
    kind: "subscription",
    title: "订阅已到期",
    message: "知识库订阅已到期：任务记录仍可查看，但不能再取得技术卡与原页内容。",
  },
  tenant_entitlement_missing: {
    kind: "entitlement",
    title: "缺知识库权益",
    message: "当前账号未开通知识库权益，不能取得受限内容；请联系企业管理员开通。",
  },
  tenant_member_not_active: {
    kind: "entitlement",
    title: "成员已退出",
    message: "该成员已不在职：旧链接、缓存页面与交接关系都不能再取得受限内容。",
  },
  license_expired: {
    kind: "license",
    title: "资料许可已到期",
    message: "这份资料的单独许可已到期（与订阅到期无关）；续订该资料后方可重新打开。",
  },
  license_channel_not_licensed: {
    kind: "license",
    title: "本渠道未获授权",
    message: "该资料仅授权其它渠道展示（如仅中台）；独立端不能读取。",
  },
  license_tenant_not_licensed: {
    kind: "license",
    title: "本企业未获授权",
    message: "该资料未授权给当前企业；不能读取。",
  },
  license_not_recorded: {
    kind: "license",
    title: "资料许可未登记",
    message: "索引中未见该资料的可追溯许可记录；系统按规则拒绝展示，不推断授权。",
  },
  tenant_task_vehicle_mismatch: {
    kind: "task",
    title: "车辆不匹配",
    message: "请求的车辆与任务登记车辆不一致，已拒绝以避免串车数据。",
  },
  tenant_task_version_stale: {
    kind: "task",
    title: "任务已被更新",
    message: "该任务刚被其它请求更新；请刷新后重试，本端不会用过期内容覆盖。",
  },
  tenant_handoff_cross_tenant: {
    kind: "task",
    title: "不能跨租户交接",
    message: "交接对象必须与你在同一企业租户内。",
  },
};

/** 把后端错误码翻译成分层展示：订阅到期 / 资料许可到期 / 缺权益 /
 * 任务冲突 / 其它。未知码不伪装成已知状态。 */
export function describeDenial(code, fallbackMessage = "") {
  const meta = DENIAL_META[code];
  if (meta) {
    return { code, ...meta, known: true };
  }
  return {
    code,
    kind: "transient",
    title: "请求未完成",
    message: fallbackMessage || "服务暂时不能完成该请求；可重试或联系管理员。",
    known: false,
  };
}

/** 旧客户端不能完整表达的新必要条件：只渲染白名单字段，
 * 未识别字段隐藏原值并计数提示升级，绝不错误展示。 */
export function renderableConditions(conditions, knownFields = KNOWN_CONDITION_FIELDS) {
  const list = Array.isArray(conditions) ? conditions : [];
  const renderable = [];
  const hidden = [];
  for (const condition of list) {
    const field = condition && typeof condition.field === "string" ? condition.field : "";
    if (field && knownFields.has(field) && condition.value !== undefined && condition.value !== null) {
      renderable.push(condition);
    } else {
      hidden.push(condition);
    }
  }
  return { renderable, hidden, requiresUpgrade: hidden.length > 0 };
}

/** 迟到响应 fencing：任务/卡片切换时递增序号，只有当前序号可写入状态。 */
export function createFencing() {
  let latest = 0;
  return {
    next() {
      latest += 1;
      return latest;
    },
    invalidate() {
      latest += 1;
      return latest;
    },
    isFresh(seq) {
      return seq === latest;
    },
  };
}

/** 恢复上次阅读位置的展示文案；阅读进度不是施工状态。 */
export function progressLabel(progress) {
  if (!progress || !progress.chunk_id) {
    return { hasPosition: false, label: "尚未开始阅读" };
  }
  return {
    hasPosition: true,
    label: `上次读到 ${progress.chunk_id}（仅阅读位置，非施工状态）`,
  };
}

/** 待查项展示：未决在前、已解决折叠计数。 */
export function splitPendingItems(items) {
  const list = Array.isArray(items) ? items : [];
  const open = list.filter((item) => !item.resolved_at);
  const resolved = list.filter((item) => item.resolved_at);
  return { open, resolved, openCount: open.length };
}

/** 卡片许可状态展示：not_recorded 必须如实显示，不伪装已授权。 */
export function licenseStateLabel(sourceLicenseState) {
  if (sourceLicenseState === "not_recorded") {
    return {
      cls: "warn",
      label: "逐来源许可未登记（演示）",
      note: "本次卡片未附逐来源许可判定；生产开放前须由网关给出允许清单。",
    };
  }
  if (sourceLicenseState === "active") {
    return { cls: "ok", label: "逐来源许可已判定", note: "" };
  }
  return {
    cls: "warn",
    label: `许可状态：${sourceLicenseState}`,
    note: "未知的许可状态按未登记处理。",
  };
}

/** 用量回执摘要（非账务）：去重计数与试用起点候选。 */
export function usageSummaryText(summary) {
  if (!summary) return "";
  const dedup = summary.deduplicated_count || 0;
  const trial = (summary.trial_start_candidates || []).length;
  return `本次会话回执 ${summary.event_count || 0} 条（去重 ${dedup} 条）；试用起点候选 ${trial} 条（首次成功打开手册，失败/拒绝不计）。回执不构成账务结论。`;
}
