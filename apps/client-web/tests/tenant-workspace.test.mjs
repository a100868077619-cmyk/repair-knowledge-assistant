import test from "node:test";
import assert from "node:assert/strict";

import {
  KNOWN_CONDITION_FIELDS,
  createFencing,
  describeDenial,
  licenseStateLabel,
  progressLabel,
  renderableConditions,
  splitPendingItems,
  usageSummaryText,
} from "../src/tenant-workspace/logic.js";

test("订阅到期与资料许可到期分层展示，绝不合并", () => {
  const subscription = describeDenial("tenant_subscription_expired");
  const license = describeDenial("license_expired");
  const channel = describeDenial("license_channel_not_licensed");
  assert.equal(subscription.kind, "subscription");
  assert.equal(license.kind, "license");
  assert.equal(channel.kind, "license");
  assert.notEqual(subscription.title, license.title);
  assert.match(subscription.message, /与订阅到期无关|订阅已到期/);
  assert.match(channel.message, /仅授权其它渠道|独立端不能读取/);
});

test("缺权益与已退出成员单独成态", () => {
  assert.equal(describeDenial("tenant_entitlement_missing").kind, "entitlement");
  assert.match(describeDenial("tenant_member_not_active").message, /旧链接|缓存/);
});

test("未知错误码不伪装成已知状态", () => {
  const unknown = describeDenial("some_future_code", "服务暂时不能完成该请求");
  assert.equal(unknown.known, false);
  assert.equal(unknown.kind, "transient");
});

test("旧客户端隐藏不能渲染的必要条件并提示升级，认识的字段正常渲染", () => {
  const conditions = [
    { field: "page_range", value: "P.31-32" },
    { field: "connector_face", value: "插接器观察面 A" },
    { field: "future_obstacle_sensor_calibration", value: "必须执行 X-4211 标定" },
  ];
  const { renderable, hidden, requiresUpgrade } = renderableConditions(conditions);
  assert.deepEqual(
    renderable.map((c) => c.field),
    ["page_range", "connector_face"],
  );
  assert.equal(hidden.length, 1);
  assert.equal(requiresUpgrade, true);
  assert.equal(KNOWN_CONDITION_FIELDS.has("page_range"), true);
});

test("fencing 序号：切换任务后旧序号响应不可写入", () => {
  const fence = createFencing();
  const seqA = fence.next();
  assert.ok(fence.isFresh(seqA));
  const seqB = fence.next(); // 切到另一台车
  assert.ok(!fence.isFresh(seqA)); // 迟到的 A 响应被拒绝
  assert.ok(fence.isFresh(seqB));
  fence.invalidate();
  assert.ok(!fence.isFresh(seqB));
});

test("阅读位置展示明确区分阅读状态与施工状态", () => {
  const empty = progressLabel(null);
  assert.equal(empty.hasPosition, false);
  const withProgress = progressLabel({ chunk_id: "chunk_0042" });
  assert.equal(withProgress.hasPosition, true);
  assert.match(withProgress.label, /非施工状态/);
});

test("待查项拆分：未决在前、已解决计数", () => {
  const { open, resolved, openCount } = splitPendingItems([
    { id: "1", text: "a", resolved_at: null },
    { id: "2", text: "b", resolved_at: "2026-11-26T00:00:00+00:00" },
    { id: "3", text: "c", resolved_at: null },
  ]);
  assert.equal(openCount, 2);
  assert.equal(resolved.length, 1);
  assert.equal(open[0].text, "a");
});

test("not_recorded 许可状态如实展示，不伪装已授权", () => {
  const badge = licenseStateLabel("not_recorded");
  assert.equal(badge.cls, "warn");
  assert.match(badge.label, /未登记/);
  const active = licenseStateLabel("active");
  assert.equal(active.cls, "ok");
});

test("用量摘要强调回执不构成账务结论", () => {
  const text = usageSummaryText({
    event_count: 5,
    deduplicated_count: 2,
    trial_start_candidates: [{ tenant_id: "tenant-a" }],
  });
  assert.match(text, /去重 2 条/);
  assert.match(text, /首次成功打开手册/);
  assert.match(text, /不构成账务结论/);
});
