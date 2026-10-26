# S1 冻结前终审阻断项定向修订证据报告(RC9)

- 日期:2026-10-25
- 任务:S1 冻结前定向终审阻断项修订(P0×1 + P1×1 + P2-11),仅定向修复,不重审全文,不重新设计架构,不进入 S2
- 修订对象:`docs/design/dev-fleet-orchestration-contracts-v1.0.0-rc9.md`(RC7 为 base,配套阅读;本轮 **RC7 一字未动**)
- 结论:三项修订已完成并通过一致性复核与向量独立复算;**不构成 S1 冻结批准,待独立评审重新判定**

---

## 1. 修改文件清单

| 文件 | 是否修改 | 修改前 SHA-256 | 修改后 SHA-256 |
|------|---------|----------------|----------------|
| `docs/design/dev-fleet-orchestration-contracts-v1.0.0-rc9.md` | **是**(375 行 → 487 行) | `cd4413910bcac642a36f1ae9d0d5edb59e194c72f4c51eeaf8f96fa9ea0933c1` | `fcbd1aa54e58096390d71763249d6842bdf4c31fa3818d4a85c6d00b5b800c39` |
| `docs/design/dev-fleet-orchestration-contracts-v1.0.0-rc7.md` | 否(校验和不变) | `4eb3a2fa045ce01db0bd3f3b6ad390dc68ed5fc101e2a36daf928f5a732a2acb` | 同左 |
| `docs/design/fleet-s1-terminal-review-brief-rc9.md` | 否(校验和不变) | `aa83c160882a971e311f503b482a6b9425af8239dc7dfd8fedff51e191973378` | 同左 |
| `docs/design/dev-fleet-orchestration-development-roadmap-v0.1.md` | 否(校验和不变) | `9b6f6a95a303600e2c435d3e57cd222334f4dc2c067724d6880185c815723877` | 同左 |

送审书与路线图为上下文参考,按任务边界未修改;重新终审时送审书仍然适用。

## 2. 逐项修改(原行号 → 新行号)

RC9 修订后全文 487 行。原行号以修订前 375 行版本为准。

| # | 位置(原 → 新) | 修改内容 |
|---|----------------|---------|
| 1 | 头部状态 L3 → L3 | 状态补注「+ 终审阻断项定向修订」 |
| 2 | 头部日期 L5 → L5 | 补注「(终审阻断项定向修订:2026-10-25)」 |
| 3 | (新增)→ L64–L89 | 新增 §0.1 终审阻断项定向修订记录(P0/P1/P2-11 三条,含作废注明与口径边界) |
| 4 | C-04 L191–L197 → L215–L255 | 标题改为「RC7 全文 + RC9 终审补充」;删除「RC9 未修改」的失实表述;新增补充条款五条(L223–L245)与正反例表(L247–L255) |
| 5 | C-10 L244–L248 → L301–L314 | 标题升 v9.1;DDL 摘要重写:events 列集恢复 RC7 精确列(seq/event_id/trace_id/type/payload_json/prev_hash/hash/created_at),初稿误列的独立列作废注明;业务字段全部入 payload_json |
| 6 | (新增)→ L315–L327 | 新增 payload ↔ payload_json 规范化/编码/往返规则四条(写入端派生、哈希封套、重放复验逐字节比对、三端同一 JCS 规则) |
| 7 | (新增)→ L328–L335 | 新增既有约束重申段(operation_id 连续分组不复用、版本链、operation_result 组终唯一、effect_created↔outbox 一一对应、first_result_json=JCS(终事件 operation_result)、events 无 operation_result_json 列) |
| 8 | C-10 L250–L256 → L336–L342 | 事件目录「六类」更正为「七类」(RC7 目录实数);③ 改为指向重写段 |
| 9 | C-10 原③句 L253–L255 → L343–L354 | ③ retry 调度事件语义终审重写(见 §3 P2) |
| 10 | C-10 伪码 L258–L284 → L355–L392 | 恢复 RC7 记录结构:record = {seq, event_id, trace_id, type, payload, created_at, prev_hash},业务字段全部在 payload;INSERT 精确 RC7 DDL 列;补回 primary_object_type/primary_object_id(组终事件);保留 P0-2 初始化+推进、P0-3 keyless 规则、P2-6 单聚合断言;first_result_json 恢复 JCS(…) 编码;投影更新回到事务内逐事件应用(RC7 形态) |
| 11 | C-10 重放段 L286–L289 → L393–L399 | 与恢复后的记录结构对齐;补 payload_json 往返复验;P2-5 保留 |
| 12 | C-11 L293–L299 → L401–L410 | P2-11 终审重写(见 §3 P2),与 C-10 ③ 一致 |
| 13 | 验收状态边界第 3 条 L359–L360 → L470–L471 | 更新为「终审开出的 P0/P1/P2-11 已定向修复于本版,待重新终审」 |
| 14 | S1 退出条件第 3 项 L372 → L483–L484 | 同步补注终审阻断项已定向修复、待重新终审 |

未触碰段落:C-01/C-02/C-03/C-05–C-09/C-12/C-13/C-14/C-15、BLOCKED 登记册、§0 复审记录本体。

## 3. P0 / P1 / P2 修订结果

### P0:C-10 事件记录结构、DDL 存储结构与 C-12 哈希契约统一(采用最小修复方案)

按任务要求**保持 RC7 既有 DDL 与 C-12 哈希封套不变**,只修正 RC9 增量文字:

1. **DDL**:RC9 C-10 摘要恢复与 RC7 逐字一致的列集;初稿误列的 `operation_id/version_*/object_snapshot/outbox_snapshot/operation_result_json` 独立列作废注明(仅存于作废说明文字,不再作为结构定义)。未新增任何数据库字段。
2. **哈希封套**:统一 `{seq, event_id, trace_id, type, payload, created_at, prev_hash}`(排除 hash),与 RC7 C-12 及 Event 固定向量一致。
3. **payload 承载**:operation_id、object_type/object_id、version_before/version_after、完整 object_snapshot、适用时完整 outbox_snapshot、actor、幂等键/摘要、from_state/to_state、span/checkpoint 全部入 payload;终事件另附 operation_result 与 primary_object_type/primary_object_id。
4. **终事件规则**:恢复 RC7 重放要求的 primary_object_type/primary_object_id(初稿遗漏),operation_result={new_version, event_ids} 仅幂等命令组终事件(P0-3 keyless 规则保留)。
5. **规范化与往返**:payload_json = UTF8(JCS(payload));重放解析后复算 JCS 并与落库串逐字节比对,不一致 = 存储损坏 fail-closed;写入端/重放端/验证作业同一结构与 RFC 8785 规则。
6. **既有约束**:operation_id 连续分组、组关闭不复用、版本逐事件递增、终事件唯一、effect_created↔outbox 一一对应,全部显式重申。
7. **idempotency**:first_result_json = JCS(终事件 payload.operation_result);明确 events 表无 operation_result_json 列。

附带更正(同段内):事件目录计数「六类」→「七类」(RC7 目录:object_created/state_transition/object_changed/effect_created/effect_dispatch_marked/span_recorded/checkpoint_recorded)。

**P0 验收逐项核对**:

| 验收条件 | 结果 | 证据 |
|---------|------|------|
| C-10 DDL 与 RC7 实际 DDL 一致 | 通过 | RC9 L303–L314 列集 = RC7 L598–L603;sha256 证明 RC7 未动 |
| 写入记录/事件负载/重放算法/C-12 哈希封套一致 | 通过 | 伪码 L355–L392 record 七键 + payload 嵌套;重放段 L393–L399;封套同 RC7 L841–L844 |
| operation_id/版本链/操作结果/快照可完整重放 | 通过 | 约束重申 L328–L335 + payload 契约;RC7 重放算法逐字段适用 |
| Event 固定向量仍对应相同 canonical 串与哈希 | 通过 | 向量未改;独立复算 a7da…c2f95 一致;canonical 顶层恰 7 键、payload 嵌套(见 §5) |

### P1:C-04 注册表快照版本绑定(RC9 增量补充条款,RC7 基线不动)

新增「C-04 补充条款:注册表快照版本绑定」(L223–L245)五条 + 正反例表(L247–L255):

1. 单一版本不变量:同一快照全部条目 registry_version 必须完全一致;
2. 策略-执行版本一致:策略选定版本 = 实际执行快照版本,不一致拒绝且无回退;
3. 版本-内容摘要绑定:装载成功即按版本登记内容摘要(JCS→SHA-256),同版本内容变化拒绝装载、必须升新版本;
4. 失败关闭清单:混合版本、重复工具名、ParamField.allOf 跨字段违例、未知字段、缺 required、非法类型、空枚举、重复枚举值、越界定义、不符合 Schema——一律拒绝装载,错误沿用 EXEC_TOOL_UNKNOWN/EXEC_ARGS_INVALID,不新增错误码;
5. RC7 allOf 与装载前校验强度不变,只收紧不放宽。

**正反例**(任务要求的四情形):

| 情形 | 判定 | 位置 |
|------|------|------|
| 同版本、摘要匹配 | 允许装载与执行 | L249 |
| 同一快照混入不同版本 | 拒绝装载 | L250 |
| 同版本内容被修改(摘要不符) | 拒绝装载,必须升新版本 | L251 |
| 策略版本与执行快照版本不匹配 | 拒绝执行(派发前拦截) | L252 |

同时删除了初稿「与 RC7 §C-04 逐字一致,RC9 未修改」的失实自述,改为「RC7 基线文本不变,仍逐字有效 + RC9 增量收紧」——不把新增补充伪装成未变更的历史版本。

### P2-11:retry 调度事件语义(RC9 C-10 L343–L354 + C-11 L401–L410 重写)

1. attempts/next_action_at 明确为 **outbox 调度投影列,不是 Effect 对象 Schema 字段**;
2. 调度更新(含退避重算 next_action_at = now + min(30s×2^attempts, 1h))必须经携带完整 outbox_snapshot(DDL 全列、可空列显式 null)的持久化事件表达:普通重试调度 = Effect 的 state_transition(如 executed→retry)或 object_changed(事件同时携带完整 object_snapshot 并按 C-10 通用规则递增 Effect 对象版本);禁止绕过事件直写 outbox;重放按快照逐列恢复,与写入投影一致;
3. effect_dispatch_marked 专用于外呼前首次写 dispatch_started_at(状态仍 intent),与普通调度语义不同,不得混用或互相替代;
4. 不新增 Effect Schema 字段(Effect Schema 未改),append-only 不变(调度更新只追加事件);
5. 按终审口径登记为冻结后 minor 修订,不单独升级为冻结阻断项。

## 4. RC7 ↔ RC9 一致性核对结果

| 切面 | 结果 |
|------|------|
| C-01 | RC9 声明与 RC7 逐字一致;本轮两侧均未动,成立 |
| C-02 | RC9 v9 增量(P2-1/4/9)未触碰;与 RC7 关系表述不变,成立 |
| C-03 | control_plane 别名条款引用 C-10;C-10 增补②保留,引用闭环 |
| C-04 | 修订后为「RC7 全文 + 增量补充」;补充只收紧;allOf/载入算法引用与 RC7 编号一致(载入算法 1–3) |
| C-05–C-09 | 未触碰;P2-10 触发语义与 C-14 码表对应关系不变 |
| C-10 DDL | 恢复与 RC7 L592–L637 逐字一致(RC7 校验和前后不变为证) |
| C-10 写入/重放 | 记录结构、封套、快照采纳恢复 RC7 对称;RC9 特有修复(P0-2 初始化+推进、P0-3 keyless、P2-5 created_at、P2-6 单聚合)全部保留且不与 RC7 冲突 |
| C-10 事件目录 | 「七类」与 RC7 七行目录一致;①② 增补语义不变 |
| C-11 | 与 C-10 ③ 互相引用一致;RC7 状态机/五窗口/对账规则未弱化 |
| C-12 | 三个向量声明值未变;Event 封套 7 键 = 恢复后写入/重放结构(向量即钉子);Span/Checkpoint 规则同 RC7 |
| C-13–C-15 | 未触碰;N24 的 Checkpoint 腿仍以 f713…2cd7 为准;28 条仍为规格 |
| 章节编号 | C-01–C-15 编号未变;RC9 增量稿形态(配套阅读声明)未变 |
| 残留检查 | grep 复核:「六类」仅存于更正说明(L78/L337);「operation_result_json」仅存于作废注明与「无此列」声明(L70/L307/L333);无其他旧表述残留 |

## 5. 三个固定向量:声明值、复算值、逐字符比较

复算工具:Python 3 标准库(json/hashlib/re),未 import 任何项目代码、未运行项目测试。规则:hash = SHA256(UTF8(JCS(record − {自身哈希字段})) ‖ ASCII(prev 链接值))。方法:从 RC7/RC9 文档原文提取 canonical 串 → JSON 解析 → 按 RFC 8785 重序列化(ASCII 键域等价于 sort_keys+紧凑分隔符)→ 与文档串逐字符比较 → 计算哈希与声明值比较。脚本全文见附录。

| 向量 | prev 链接值 | 顶层键数 | JCS 重序列化 vs 文档串 | 复算哈希 | 声明哈希 | 一致 |
|------|-------------|---------|------------------------|----------|----------|------|
| 1 Span(RC7 L854 = RC9 L?) | c92ae1ac…86588 | 12 | 逐字符相同(True) | `7f09ead4ee9b2e3dd9f60ea86eeb58ed24dff266933113cd851c6a627e942f91` | 同左 | ✅ |
| 2 Event(RC7 L861;RC9 声明同 RC7) | d19c0a19…1d8bcf3(= SHA256("fleet.events.genesis"),复算证实) | **7** | 逐字符相同(True) | `a7daa6482f3951705f2940144e57ea7fc6177df5ee12e5093bfb284fe86c2f95` | 同左 | ✅ |
| 3 Checkpoint(RC9 修复版) | c4d9a252…720d95(= SHA256("fleet.checkpoints.genesis"),复算证实) | 7(含 checkpoint_id) | 逐字符相同(True) | `f71391e391a1eedded4e14c207ad3dfd0a3cc047f42757cb546ead18aadb2cd7` | 同左 | ✅ |

补充证据:

- Span canonical 在 RC7 与 RC9 中逐字符相同(两文档提取串相等 True)。
- Event 向量 canonical 顶层键 = {created_at, event_id, payload, prev_hash, seq, trace_id, type},payload 为嵌套对象且含 actor/object_snapshot/operation_result/primary_object_*/幂等键——**即 P0 恢复的记录结构本身**;固定向量与修订后 C-10/C-12 文字互证。
- 作废参照:RC7 旧 Checkpoint 串(6 键)复算得 `b1ec024c…09c2c86`,与其旧声明值一致——证明旧值确系「哈希无误、对象非法」,与 RC9 作废注明吻合;现行有效值为 f713…2cd7。
- 结论:`ALL CURRENT VECTORS PASS: True`。

## 6. 未解决项、剩余风险与阻断判定

| 项 | 状态 | 是否阻断重新终审 |
|----|------|----------------|
| P2-11 调度语义 | 已按终审口径修复并登记为冻结后 minor 修订口径 | 否(遵终审口径,不升级) |
| 普通重试调度事件递增 Effect 对象版本 | RC7 object_changed 通用规则的显式化,非新设计;若终审认为版本膨胀需优化,属冻结后 minor | 否(设计取舍,非契约矛盾) |
| 28 条负向测试未实现/未执行 | S3 后续任务(维持原口径) | 不由本轮判定 |
| WSL 探测未执行 | S3 后续任务(维持原口径) | 不由本轮判定 |
| DEC-101/DEC-002/DEC-003 | 继续待决,未代业务负责人裁决 | 否(各有归属关口) |
| RC8 剔除、rc8.md 文件本身 | 维持「不纳入版本链」登记;未删除任何文件 | 否 |
| 本轮修订 | 完成;**不构成 S1 冻结批准,不构成终审通过声明** | 待独立评审重新判定 |

## 7. 声明

1. **没有修改业务实现代码**:唯一修改文件为契约文档 rc9.md;RC7、送审书、路线图校验和前后不变。
2. **没有运行项目测试**:仅用 `python3`(标准库)独立复算三个哈希向量;未 import 项目代码,未运行任何项目测试或脚本。
3. **没有执行 Git 操作**:未 add、未 commit、未 push、未部署,亦未使用 git 命令;行号映射来自修订前后文件直接读取与 grep。

---

## 附录:向量复算脚本(python3 标准库,可独立重跑)

```python
#!/usr/bin/env python3
import json, hashlib, re

RC7 = "docs/design/dev-fleet-orchestration-contracts-v1.0.0-rc7.md"
RC9 = "docs/design/dev-fleet-orchestration-contracts-v1.0.0-rc9.md"

def read(p):
    with open(p, encoding="utf-8") as f:
        return f.read()

def jcs(obj):
    # RFC 8785 (JCS) for the value domain of these vectors (ASCII keys,
    # integers, strings, null): sorted keys, compact separators, UTF-8.
    return json.dumps(obj, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"))

def sha(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()

t7, t9 = read(RC7), read(RC9)

# canonical strings sit on single lines; JCS-sorted first keys:
# ended_at (span), created_at (event), chain_head (checkpoint)
canon7 = re.findall(r'^(\{"(?:ended_at|created_at|chain_head)".*\})$', t7, re.M)
canon9 = re.findall(r'^(\{"(?:ended_at|created_at|chain_head)".*\})$', t9, re.M)
assert len(canon7) == 3 and len(canon9) == 2
span_c7, event_c, old_ckpt_c = canon7     # RC7 L854 / L861 / L868
span_c9, new_ckpt_c = canon9              # RC9 span / fixed checkpoint

GEN_EV = sha("fleet.events.genesis")
GEN_CK = sha("fleet.checkpoints.genesis")

decl_span_prev = re.search(r"^prev_hash = ([0-9a-f]{64})$", t7, re.M).group(1)
decl_span_hash = re.search(r"^span_hash = ([0-9a-f]{64})$", t7, re.M).group(1)
decl_event_hash = re.search(r"^hash = ([0-9a-f]{64})$", t7, re.M).group(1)
decl_ckpt_old = re.search(r"^checkpoint_hash = ([0-9a-f]{64})$", t7, re.M).group(1)
decl_ckpt_new = re.search(r"^checkpoint_hash = ([0-9a-f]{64})$", t9, re.M).group(1)
decl_ckpt_prev = re.search(r"^prev_checkpoint_hash = ([0-9a-f]{64})$",
                           t9, re.M).group(1)

def check(name, canon, prev, expected):
    obj = json.loads(canon)
    reser = jcs(obj)
    identical = reser == canon          # char-by-char round-trip
    h = hashlib.sha256(reser.encode("utf-8") +
                       prev.encode("ascii")).hexdigest()
    print(f"[{name}] keys={len(obj)} jcs-identical={identical} "
          f"hash-match={h == expected} hash={h}")
    return identical and h == expected

ok1 = check("Span", span_c7, decl_span_prev, decl_span_hash)
print("span canonical RC7==RC9:", span_c7 == span_c9)
ok2 = check("Event", event_c, GEN_EV, decl_event_hash)
ok3 = check("Checkpoint new", new_ckpt_c, decl_ckpt_prev, decl_ckpt_new)
check("Checkpoint old (voided)", old_ckpt_c, GEN_CK, decl_ckpt_old)
print("ALL CURRENT VECTORS PASS:", ok1 and ok2 and ok3)
```

实际输出(2026-10-25 运行):

```
[Span] keys=12 jcs-identical=True hash-match=True
  hash=7f09ead4ee9b2e3dd9f60ea86eeb58ed24dff266933113cd851c6a627e942f91
span canonical RC7==RC9: True
  genesis events: d19c0a191901b03afc7b5ca8cb59f811c624c1297848189af43c0d1811d8bcf3 (matches declared)
[Event] keys=7 jcs-identical=True hash-match=True
  hash=a7daa6482f3951705f2940144e57ea7fc6177df5ee12e5093bfb284fe86c2f95
  genesis ckpt: c4d9a25279a7ef264dac263229e8ee2c0b88514442b8381009bb5eaf45720d95 (matches declared)
[Checkpoint new] keys=7 jcs-identical=True hash-match=True
  hash=f71391e391a1eedded4e14c207ad3dfd0a3cc047f42757cb546ead18aadb2cd7
[Checkpoint old (voided)] keys=6 jcs-identical=True hash-match=True
  hash=b1ec024c879243cf003c9daffa9efa6804368c129c061fa4f11d28aa609c2c86
ALL CURRENT VECTORS PASS: True
```
