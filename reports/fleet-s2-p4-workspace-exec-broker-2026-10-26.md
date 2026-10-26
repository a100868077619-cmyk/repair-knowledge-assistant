# S2-P4 执行报告 —— Workspace Manager + Exec Gateway + Credential Broker(2026-10-26)

- 轨道:**S2-P4**(并行轨道登记表 §6:本会话 2026-10-26 `claimed` 行认领,
  §1.1 P4=ready、依赖 P2 已入库;本报告/提交自标识 S2-P4)
- 工作树:`/home/hj/projects/repair-knowledge-assistant-fleet-s2p4`
  (分支 `fleet/s2-p4`,基于 7cab3d8;独立 worktree 隔离,登记表 §1.1 建议)
- 状态:实现与测试完成;一笔提交于 `fleet/s2-p4`,未推送
- Python 运行时:主仓绝对路径
  `/home/hj/projects/repair-knowledge-assistant/.venv/bin/python`(3.14.4)

## 1. 统一前提核验(①–④,只读核验,全部通过)

| # | 前提 | 核验结果 |
|---|------|---------|
| ① | `docs/design/dev-fleet-orchestration-contracts-v1.0.0.md` 存在 | ✓(1302 行,内容版本 v1.2.0:含 v1.0.1 映射补注 / v1.1.0 预算四码 / v1.2.0 二十一码) |
| ② | 路线图 §25 指针指向 v1.0.0,且 §34 后记录含 DEC-101 裁决 | ✓(§25「v1.0.0 正式版」;§37 S1 冻结记录;§40 P6 收账;契约 C-02 DEC-101 登记块「已裁决 A」) |
| ③ | DEC-003 已冻结 | ✓(登记表 §6 2026-10-26 `dec003-frozen` 行) |
| ④ | 登记表 §6 已认领本包 | ✓(本会话 `claimed` 行,轨道 ID S2-P4;§1.1 P4=ready,P2 已 done 解锁) |

## 2. 所有权与产出物(未越界)

| 产出 | 路径 | 行数 |
|------|------|------|
| Workspace Manager | `packages/fleet_control/fleet_control/workspace_manager.py` | ~430 |
| Exec Gateway | `packages/fleet_control/fleet_control/exec_gateway.py` | ~700 |
| Credential Broker | `packages/fleet_control/fleet_control/credential_broker.py` | ~530 |
| 测试夹具 | `packages/fleet_control/tests/p4_fixture.py` | ~200 |
| 测试 | `tests/test_workspace_manager.py`(14)/ `tests/test_exec_gateway.py`(39)/ `tests/test_credential_broker.py`(20) | 73 条 |
| 登记表 | `docs/design/dev-fleet-orchestration-parallel-tracks-v0.1.md` §6 认领/释放两行 | — |
| 路线图 | §41 执行记录(尾部新增,未改既有章节) | — |

所有权内写入(三模块 + tests);未触禁入区;契约/架构/RC 链只读。

## 3. 实现摘要(全部对照冻结契约)

### 3.1 WorkspaceManager(§C-01 Workspace Schema + §C-08)

- **创建**:`create_workspace(workspace_id, task_id, base_commit)`——argv 形式
  git(无 shell 字符串,`LocalGitVcs`):`cat-file -e` 校验 base 可达 →
  `branch task/<task_id>`(store 固定 branch 形状)→ `worktree add` → 经
  `commit_transition` 落 `object_created` Workspace 对象 v1(七字段严合
  §C-01,additionalProperties 冻结)。重复创建 → `PERM_RESOURCE/
  WORKSPACE_EXISTS`(事件层 `OBJECT_ALREADY_EXISTS` 并发腿同映射,N08 先例)。
- **冻结**:none→quarantined→archived 逐步强制(`object_changed`;
  Workspace 无 state 字段,state_transition 结构上不可用),越步 →
  `WORKSPACE_FREEZE_INVALID`;冻结后 `require_writable` 拒一切写
  (`PERM_RESOURCE/WORKSPACE_QUARANTINED|ARCHIVED`);**未知归属数据不删除**
  ——冻结不触碰工作树内容,全模块无任何删除 API。
- **接管④证据束**:`collect_evidence_bundle(workspace_id, generation)` 返回
  恰好 `{git_diff_snapshot, untracked_files, environment_fingerprint}`,
  与 LeaseManager `_EvidenceCollector` 协议签名兼容;摘要在
  `sha256(canonical_json(bundle))`(与 LeaseManager `_store_evidence_bundle`
  同配方),试点期永久保留(append-only,(workspace_id, generation) 唯一)。
  真实 worktree 集成测试证明:takeover 第④步存入的束即 worktree 实况
  (untracked 清单逐项一致、摘要可独立复算)。
- **DryRunNamespaceSupervisor**(接管②③):探测前 `terminate` 只记录、
  `confirm` 返回 False——接管③诚实失败 → `LEASE_UNCONFIRMED` → 任务
  recovery_required 升人(不降级,架构 §4.3);真实 namespace 终止待
  T4 P1–P5 实测后由 S3 落地。
- 拒绝 append-only 审计(trigger 禁 UPDATE/DELETE);审计失败 fail-closed
  (`STORE_UNAVAILABLE`)。

### 3.2 ExecGateway(§C-04 + §C-08 + §C-14)

- **注册表载入五步**(机器强制,非仅 Schema):①条目结构(未知字段/缺
  required/非法类型/空枚举/重复枚举值/越界定义一律拒);②ParamField 跨
  字段约束(integer 必带 min≤max、enum 必带非空唯一 enum_values、text 必带
  1..262144 max_length、其余类型禁带,`text` 仅许 `file_edit_local.content`);
  ③tool 名快照内唯一;④值格式编译(uuid=UUIDv4 正则/git_object_sha=40 位
  小写 hex/content_digest=64 位/boolean 仅 JSON bool/integer 拒浮点字符串/
  enum 精确匹配);⑤快照 JCS 规范化 SHA-256 摘要登记。RC9 增量:单一版本
  不变量(混合版本拒)、同版本内容变更拒(须升版本)、策略-执行版本一致
  (不一致派发前拦截 `EXEC_TOOL_UNKNOWN/REGISTRY_VERSION_MISMATCH`)。
  `fleet.tools.dryrun.v1` 四工具注册表按 §C-04 P0-3 JSON 逐字内置。
- **六步前置校验序**(冻结序,任一失败整体拒绝、零副作用、零派生):
  ①tool ∈ 注册表(`EXEC_TOOL_UNKNOWN`)→ ②args 逐字段
  (`EXEC_ARGS_INVALID`:未知键/缺 required/类型/枚举/界越)→
  ③会话绑定(会话持存活租约 issued/active/renewal_pending 且
  generation==fence_generation → `EXEC_FENCE_STALE`;冻结工作区从严先拒
  `PERM_RESOURCE/WORKSPACE_QUARANTINED`)→ ④路径 realpath/scope
  (`EXEC_PATH_ESCAPE`:绝对路径/`..` 分量/symlink 逃逸/出 scope/cwd≠worktree)
  → ⑤env 键白名单且值恒 `provided`(`PERM_ENV`)→ ⑥限额对策略帽
  (`EXEC_LIMIT_EXCEEDED`:pids/memory/output/timeout 四子码)。Schema 层
  形残(timeout/limits 越出 ExecSpec 固定界)归 `EXEC_ARGS_INVALID`
  (修正请求,非可重试),与限额族区分。
- **工作区解析**:ExecSpec 无 workspace 字段(additionalProperties:false),
  由会话存活租约反查;0 个 → `FENCE_NO_LEASE`,>1 个 →
  `PERM_RESOURCE/FENCE_AMBIGUOUS_LEASE`(fail-closed)。
- **argv 直派不经 shell**:API 无字符串命令入口,仅产 argv token 列表
  (测试断言无 `;|&&$(`>`)` 等元字符);`git_read` 1:1 映射 git,
  `test_run`/`lint` 前缀为可替换的 dry-run 缺省(精确派发属 S3 适配器)。
- **CAS 写守卫**(§C-04 file_edit_local):六步后、任何写之前的最后前置;
  `expected_prev_digest` ≠ sha256(现内容)(缺文件 = 空内容摘要)→
  `EXEC_ARGS_INVALID/CAS_DIGEST_MISMATCH`,防覆盖。
- **dry-run 工具集**:WSL 探测 P1–P5 未执行,执行层不派生任何进程;接受
  的执行返回 argv 计划 + CAS 验证结果(`spawned: 0`),file_edit_local
  不写盘(`wrote: false`)。`net=proxy_allowlist` 探测 P4 未过 →
  `PERM_CONDITION/NET_PROXY_UNAVAILABLE`(结构性不可用,不降级)。
- **超时/限额判定映射**:`map_run_outcome`(纯函数)——timeout →
  `EXEC_TIMEOUT`(可重试·预算内);cgroup memory/pids 超限 →
  `EXEC_LIMIT_EXCEEDED`;超输出按 v1.0.1 映射补注:保留前
  min(声明 max_output_bytes, 64 KiB) 字节 + {declared, retained, dropped}
  截断标记,结果按失败处理,**禁止静默丢弃后放行**。真实进程腿 = N17
  [T4](探测门控),本切片以判定映射全路径测试兜住契约面。
- 每请求(接受/拒绝)入 append-only `exec_audit`,拒绝行 `spawned=0`
  (N06 零派生证据面)。

### 3.3 CredentialBroker(§C-05)

- **注册表**:`{op_id, param_schema, output_schema, scope, ttl_s,
  audit:"required", sanitizers[]}` 全字段冻结;条目形状/类型/界限/清洗器
  名载入时强校验。**DEC-002 结构性不存在**:生产实例默认空注册表,任何
  `request_op` → `BROKER_OP_UNKNOWN`;**OQ-6 测试边界以构造函数结构化
  强制**——生产实例禁 `op_test_*`,测试实例只收 `op_test_*`,两注册表
  构造上互斥,测试 op 不可能进入生产配置。
- **校验序**:限流(可用性守卫先行)→ op 存在(`BROKER_OP_UNKNOWN`)→
  任务授权(scope.tasks → `BROKER_NOT_AUTHORIZED`)→ params 合 Schema
  (`BROKER_PARAMS_INVALID`)→ 宿主执行(失败/输出违反冻结 output_schema →
  `EXECUTOR_UNAVAILABLE`)→ 输出脱敏 → 返回。
- **脱敏**(secret 模式 + 结构化移除):`structured_secret_keys`(密钥形
  键名:password/secret/token/api_key/credential/authorization/private_key/
  access_key/session_key 等整值置 `[REDACTED:structured]`)+
  `secret_patterns`(赋值形/Bearer/PEM 私钥/AKIA/ghp_/xox-/AIza 七类模式
  就地置 `[REDACTED:<rule>]`)。
- **永不回原始凭证**:响应只含脱敏结果 + `digest_confirmation`
  (sha256(canonical_json(脱敏结果))+ `expires_at`(now+ttl_s);
  审计行仅 op_id/task/request_digest/结果摘要/outcome——无参数无输出无
  密钥内容;append-only trigger。
- **BROKER_RATE_LIMITED**(RC9):每任务固定窗限流,超频拒绝(可重试·退避),
  窗口翻转后放行(测试覆盖两向)。

## 4. DoD 证据

### 4.1 EXEC_* 全错误码路径测试(§C-14 执行族 + 关联码)

| 码 | 路径 | 测试 |
|----|------|------|
| `EXEC_TOOL_UNKNOWN` | 未注册/名形违例/重复工具名/混版本快照/策略-执行版本错配 | `test_step1_*`、`test_duplicate_tool_name_rejected`、`RegistryLoadingTest` |
| `EXEC_ARGS_INVALID` | spec 形残(键集/spec_version/session_id)、args 未知键/缺 required/integer 拒浮点与字符串与 bool/界越/枚举/uuid/sha/digest/text 超长、timeout/limits Schema 界越、CAS 摘要不符、注册表非法载入 | `test_step0_*`、`test_step2_args_matrix`、`CasGuardTest`、`RegistryLoadingTest` |
| `EXEC_PATH_ESCAPE` | 绝对路径、`..` 分量、symlink→/etc、symlink→../../outside、空路径、cwd≠worktree(= N22 全负向腿) | `test_n22_path_escape_matrix`、`test_step4_cwd_must_be_the_leased_worktree` |
| `EXEC_FENCE_STALE` | N06 全流程:gen1 活租约对照腿通过 → 接管 gen1→gen2 → gen1 旧代次拒、gen2 对照腿通过;另 no-lease/代次形残 | `test_n06_stale_generation_rejected_before_any_spawn`、`test_n06_subcode_not_misreported_as_perm_family`、`test_step3_malformed_fence_generation` |
| `PERM_ENV` | 键不在白名单/键形违例/值 ≠ "provided" | `test_step5_env_whitelist`、`test_step5_whitelisted_key_accepts_only_provided_marker` |
| `EXEC_LIMIT_EXCEEDED` | 声明超策略帽(pids/memory/output/timeout 四子码) | `test_step6_declared_limits_over_policy_rejected`、`OutcomeMappingTest` |
| `EXEC_TIMEOUT` | 判定映射(可重试·预算内;真实进程腿 N17 [T4] 探测门控) | `OutcomeMappingTest.test_timeout_maps_to_retryable_exec_timeout` |
| `PERM_RESOURCE` | 冻结工作区拒执行、多活租约歧义、工作区缺失 | `test_step3_frozen_workspace_rejects_everything`、workspace 测试 |
| `PERM_CONDITION` | net=proxy_allowlist 探测 P4 未过(不降级) | `test_step6_net_proxy_blocked_until_probe_p4` |

### 4.2 先拒后执行断言(拒绝时零进程派生)

- `no_spawn()` 夹具把 `subprocess.Popen/run/call/check_*/getoutput` 与
  `os.system/posix_spawn/fork/execv*` 全部替换为抛错哨兵,覆盖:
  六步全部拒绝腿 + CAS 拒绝腿(派生即测试失败);
- 审计面佐证:每条拒绝腿断言审计行 `outcome=rejected ∧ spawned=0`
  (`test_rejections_never_spawn_across_the_whole_matrix`:7 腿全过);
- 接受腿同为 dry-run:`spawned=0`,file_edit_local 不落盘
  (`test_cas_match_accepts_dry_run_and_writes_nothing` 断言文件字节不变)。

### 4.3 Broker 零泄漏测试

- 宿主执行器故意在五类位置回吐合成凭证(密钥形结构键 ×3、非密钥键名
  AWS 形 ×1、赋值形/Bearer/PEM/AIza/xox- 内联 ×5),响应全结构递归扫描
  八个合成串 **命中数 = 0**(`test_response_contains_zero_secrets`);
- **扫描器阳性自检**(N09 方法论,排除假阴性):同一扫描器对未脱敏原始
  结构命中 > 0,经清洗器后归零(`test_scanner_positive_selfcheck`);
- 审计零泄漏:审计行结构无 params/result 字段,全行扫描零命中
  (`test_audit_carries_no_params_output_or_secrets`);
- 非密钥载荷完好性:回显内容原样返回(脱敏不过度)。

### 4.4 I 态证据(不变量 D/C → I:本切片范围内已实现并有负向测试)

| 不变量 | 内容 | 本切片证据 |
|--------|------|-----------|
| **N4** 租约 fencing | 旧代次 ExecSpec 必拒 | N06 全流程(§4.1 EXEC_FENCE_STALE 行);接管推进代次后旧代次拒绝 + 新代次对照;零派生。**I(执行入口面)** |
| **N5** 凭证零直达 | Worker 环境/参数/输出零原始凭证 | env 白名单 + 值恒 provided(PERM_ENV 面);Broker 永不回原始凭证 + 四点零泄漏扫描。**I(Broker/入口面)**;Worker 进程环境实测腿(N09 (a)(b) /proc/environ、文件树扫描)为 [T4] IT,探测门控 |
| N4/N5 路径逃逸 | workspace 内符号链接指向外部必拒 | N22 全负向腿 + 双对照腿(普通相对路径/内部 symlink)。**I(校验层)**;TOCTOU 换指向竞态按设计为实现期增强,不设断言 |
| —(资源限制) | 超时/超内存/超输出 | N17 判定映射全路径(含 v1.0.1 截断保留量与标记、无放行断言);**真实进程腿 [T4] BLOCKED 未降级** |

### 4.5 测试结果

- P4 新增 73 条:workspace 14 + exec gateway 39 + broker 20,**73/73 绿**;
- fleet 套件全量(20 个测试文件):**320/320 绿**(既有 247 条零回归);
  连续 5 次全量复跑全绿;
- 开发期一次性观察:全量套件曾有 1 例未复现的单例失败(日志未捕获,
  判读为 N12/N13 SIGKILL 注入类时序抖动;其后 5 次全量连跑全绿,未放宽
  任何断言,如实登记);
- 测试环境:独立 worktree 内真实本地 git 仓库(fixture `init_repo`),
  无网络、无云资源;遵守 worktree 环境约定(仅跑 fleet_control 套件)。

## 5. 契约矛盾与实现期解释登记(待 T1 复核,不放宽任何断言)

1. **"持 active Lease" 的解释**(§C-04 校验序第③步):按 LeaseManager
   LIVE_STATES(issued/active/renewal_pending)解释——renewal_pending 仍
   持工作区,若按字面仅 state=="active" 会把一次心跳缺失误报为
   EXEC_FENCE_STALE(N06 明示防误报);撤销/中间态/无租约一律拒。
2. **冻结先于代次**:冻结工作区的执行拒绝(PERM_RESOURCE/WORKSPACE_*
   )置于代次比较之前(§C-08"拒一切写"从严;冻结 + 活租约本属异常态,
   两向均 fail-closed,取语义更强的先拒)。
3. **工作区解析**:ExecSpec 无 workspace 字段(additionalProperties:
   false),由会话存活租约反查;0 个 → EXEC_FENCE_STALE/FENCE_NO_LEASE,
   >1 个 → PERM_RESOURCE/FENCE_AMBIGUOUS_LEASE(后者为从严新增子码,不改
   主码语义)。
4. **net=proxy_allowlist 探测前拒绝**:码取 PERM_CONDITION/子码
   NET_PROXY_UNAVAILABLE——C-14 无执行层网络专用码;结构性不可用按权限
   条件族处理,不与 EXECUTOR_UNAVAILABLE(触发全局冻结)混用。
5. **注册表载入失败码**:沿用契约明文 EXEC_ARGS_INVALID/EXEC_TOOL_UNKNOWN;
   策略-执行版本错配 → EXEC_TOOL_UNKNOWN/REGISTRY_VERSION_MISMATCH
   (正反例要求"派发前拦截",未新增主码,v1.0.1 映射补注先例)。
6. **CAS 守卫位置与 create 语义**:置于六步后、任何写之前;失败审计为
   rejected(EXEC_ARGS_INVALID/CAS_DIGEST_MISMATCH);mode=create 且文件
   不存在时"现内容"= 空内容摘要(sha256(b"")),契约未定义处按 CAS
   一致语义解释。
7. **Broker 宿主输出违反冻结 output_schema** → EXECUTOR_UNAVAILABLE
   (宿主失职 = 执行器故障;C-14 Broker 族四码无对应项,不新增码)。
8. **dry-run 面边界**:file_edit_local 在 dry-run 下不写盘,仅完成 CAS
   验证并返回 would_write;真实写盘随探测通过后的执行器(S3)落地,
   届时新增测试,不回改本切片断言。
9. **Broker 限流位次**:置于校验序之前(可用性守卫,非校验步骤;先拒
   超频方,避免其消耗注册表/授权判定资源)——RC9 文字未定序,如实登记。
10. **超输出截断的精确行为**(OQ-5 遗留):按 v1.0.1 映射补注落字实现
    (retained=min(declared,64KiB)+declared/retained/dropped 标记+失败
    处理),映射级测试在档;真实字节流腿随 N17 [T4]。

## 6. 环境注记与遗留项

- 独立 worktree 未复制主仓未跟踪数据目录;检索/业务类回归以主仓为准
  (fleet worktree 环境约定,S2-P3 报告 §6 闭合口径)。
- `fleet_control/__init__.py` docstring 仍为三模块现状描述(2026-10-26
  followups 约定由主线统一更新;本包不越权改写,提请主线收账时一并更新
  为六模块现状)。
- namespace/cgroup 真实强制、kill-init 全树终止、/proc 清点、proxy 通道
  ——全部依赖 WSL 探测 P1–P5(S3 执行);探测通过前执行层保持 dry-run
  工具集,本切片所有路径均已按 dry-run 面测试。
- N17(c) 真实超输出腿、N07 孤儿进程腿为 [T4] 测试项,本切片以判定
  映射与审计面兜住契约,不虚称已覆盖。

## 7. 提交

- 分支 `fleet/s2-p4`(基于 main@7cab3d8),单笔提交,未推送;
- 提交内容:三模块 + p4_fixture + 三测试文件 + 登记表 §6 两行 +
  路线图 §41 + 本报告;
- 所有权内写入,未触禁入区;§1.1 P4 状态同步待主线收账。
