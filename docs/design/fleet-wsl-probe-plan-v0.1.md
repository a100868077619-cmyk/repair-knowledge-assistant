# WSL 能力探测方案 P1–P5(Fleet WSL Probe Plan)v0.1

- 状态:**D 态(草案,仅设计)**——本轮未运行任何探测命令;全部命令文本
  为 S3 执行规格,执行前须用户授权确认
- 轨道:T4(登记表 `dev-fleet-orchestration-parallel-tracks-v0.1.md` §6 已认领;
  本文件为其唯一所有权产物)
- 执行归属:S3(探测执行 + 证据落盘);本方案仅设计,不实现探测脚本本体
- 基准:
  - 架构稿 v0.3.3(`dev-fleet-orchestration-architecture.md`)§4.3:写权限
    四层防线、WSL 能力验证协议 P1–P5、接管五步、"实测为准,不以内核版本
    推断"、"任一必需能力不可用 → 执行层保持 BLOCKED,不降级运行"
  - 契约 RC7(`dev-fleet-orchestration-contracts-v1.0.0-rc7.md`):
    §C-04(ExecSpec Schema、路径 realpath 限定、net ∈ {none,
    proxy_allowlist}、limits 强制)、§C-08(接管五步规范顺序、
    LEASE_UNCONFIRMED → recovery_required)、C-14(错误码全量目录)、
    BLOCKED 登记册("WSL 能力探测:未执行(S3)"行)
  - 路线图 §9(S3):退出条件"目标 WSL 环境的隔离能力经实测,不以理论
    语义替代环境证据";负向测试 N06/N07/N09/N17/N22 与本探测的映射见 §9
- 集成点:S3 执行依据;BLOCKED 状态变更经 T1 写入契约 BLOCKED 登记册
  (本轨禁直改契约文档)

---

## 0. 范围与总纪律

1. **只设计,不执行**:本文档所有命令块均为规格文本。任何一条在 S3 之前
   运行即违反登记表 §0 轨道纪律。
2. **实测为准**:判据一律基于命令退出码、输出匹配、计数器增量与权限断言
   的**实际观测值**;`uname -r`、版本号查询仅作环境指纹记录,**不构成任何
   通过判据**(架构 §4.3 要求)。
3. **不降级**:任一必需能力实测不可用 → 执行层对应功能保持 BLOCKED;
   禁止以"部分可用""理论上等价"替代(架构 §4.3、附录 B 四态语义)。
4. **环境变更最小化**:夹具只使用 `/tmp/fleet-probe-*` 与
   `/srv/fleet/probe-*` 前缀路径、临时系统身份与临时 netns/cgroup 子树;
   不触碰仓库工作树、不写云资源、不安装软件包(缺工具 → 判 INCONCLUSIVE
   走 BLOCKED,不现场安装;开放问题 Q3)。P3 对宿主 cgroup 树的
   `cgroup.subtree_control` 写操作是唯一宿主级环境变更,执行授权须显式
   覆盖(开放问题 Q2)。
5. **无密钥**:夹具内容全部为合成占位串(`synthetic-*`);禁用真实凭证、
   禁将任何宿主真实配置写入指纹文件。
6. **超时铁律**(C-14):每条命令有超时;每探测项整体时限 ≤ 10 分钟;
   超时按该项 INCONCLUSIVE 处置,不得默认放行。
7. **可清理**:每探测项含清理步骤;清理不净记入指纹 `cleanup.residual`,
   并视为该项 INCONCLUSIVE(残留即环境未恢复)。
8. **判定三值**:`pass`(全部断言通过)/ `fail`(能力断言实测为假)/
   `inconclusive`(夹具、权限或工具缺失导致无法判定)。`inconclusive`
   **不等于通过**;进入 §2 总控时与 `fail` 同样触发整体 BLOCKED,但处置
   分类不同(Q3 重测政策)。

## 1. 通用约定

- 执行身份:S3 执行会话在 WSL 仓库根
  `/home/hj/projects/repair-knowledge-assistant` 操作;探测本身不读写
  仓库内容,证据落盘至 `reports/fleet/probes/<UTC日期>/`(该目录属探测
  证据,不入代码路径)。
- 需 root 的命令统一经 `sudo`;`sudo -n true` 失败 → 全部探测
  INCONCLUSIVE(执行前提缺失,非能力失败)。
- 判据表述约定:`exit=N` 为精确退出码;`exit≠0` 为非零退出码;
  `stderr~PATTERN` 为 stderr 正则匹配;`counter delta` 为 /proc 或
  cgroup 计数器前后差;`state-equal` 为前后状态相等断言。
- 每探测项的断言编号:P<n>-A<m>。指纹 JSON 中逐条记录
  `{id, expr, expected, actual, result}`(格式见 §8)。

---

## 2. 探测总控流程(任一失败 → 整体 BLOCKED)

```
S0 前置自查(不产生 pass/fail,只产生 前提/INCONCLUSIVE)
   工具清单:sudo(un)、runuser、unshare(util-linux)、ip(iproute2)、
            nft(nftables)、git、curl、python3、stat、nslookup/dig
   `sudo -n true` 成功;证据目录可写
   ── 任一缺失/失败 → 该依赖探测项 INCONCLUSIVE → 整体 BLOCKED
      (缺项记录进指纹;不现场安装,见 Q3)

S1 P1 任务级 uid 隔离            (§3)   产出身份夹具 fleet-u01/u02/cp
S2 P2 namespace 与 kill-init     (§4)   产出 namespace 语义证据
S3 P3 cgroup v2 限额             (§5)   使用 S1 身份附着
S4 P4 网络仅经代理               (§6)   夹具独立,顺序执行保持环境干净
S5 P5 受控 git 入口              (§7)   使用 S1 身份

每项内流程:环境指纹前置记录 → 夹具搭建 → 断言组逐条执行 → 清理 →
           指纹落盘 P<n>.fp.json + P<n>.raw.log(sha256 见 §8)

汇总:manifest.json = { plan_version, executed_at_utc,
                        verdicts: {P1..P5: pass|fail|inconclusive},
                        overall: pass | BLOCKED,
                        bundle_sha256 }
overall = pass ⇔ P1 ∧ P2 ∧ P3 ∧ P4 ∧ P5 全部 pass
任一 fail / inconclusive → overall = BLOCKED → 公共失败处置(§2.1)
```

顺序依据:P3/P5 依赖 P1 创建的系统身份;P4 与 P2 刻意解耦(独立 netns,
避免一夹具污染两判定),但仍按序执行以便失败项不影响后续证据收集——
**即使 P2 失败,仍继续执行 P3–P5 收集全部证据**,整体判定在汇总时进行。

### 2.1 公共失败处置(各探测项 ④ 引用此路径)

1. **功能侧**:执行层保持 BLOCKED——SandboxAdapter 与 CredentialBroker
   按 §9 映射表不启用;相关阶段(S3 执行层实现/真实合并试点)不得启动;
   文档与契约工作照常(架构 §4.3 明文允许)。
2. **证据侧**:`reports/fleet/probes/<UTC日期>/` 落盘原始输出、指纹与
   manifest,append-only,禁止事后改写;失败现场(残留夹具状态)一并
   记录。
3. **登记侧**:RC7 BLOCKED 登记册"WSL 能力探测"行状态由"未执行(S3)"
   更新为实测结论(经 T1 集成点写入;执行会话禁直改契约文档)。
4. **告警侧**:登记表 §6 追加一条 BLOCKED 记录通知 T0;T0 升级至业务
   负责人裁决(补环境能力 / 更换执行环境 / 架构修订轮)。裁决前对同一
   能力的重测:inconclusive 类修复夹具/授权后可直接重测;fail 类重测须
   用户批准(防反复试探消耗或绕过判定)。
5. **不可绕过**:BLOCKED 期间禁止以"先跑起来""临时放行"方式启用执行层
   ——对应 C-14 fail-closed 语义与路线图 S3 退出条件。

---

## 3. P1:任务级 uid 隔离

### ① 目的与对应不变式

验证架构 §4.3 写权限四层防线的**第 1 层(身份层)**:任务级非特权 OS
身份对其他工作区、控制面存储、宿主凭证**零读权**(实测)。这是
SandboxAdapter 以 uid 降权方式派生一切任务进程的前提,也是 N5(Worker
零凭证)与 S3-N09 在环境层面的地基。若身份层不可用,Broker 宿主凭证
隔离(C-05)失去环境保障。

### ② 命令级步骤(规格文本,S3 执行)

```bash
# ---- 前置指纹(记录,不作判据)----
uname -sr; grep PRETTY_NAME /etc/os-release; id -un
sudo -n true; echo "sudo_exit=$?"          # 失败 → 全项 INCONCLUSIVE(§2 S0)

# ---- 步骤 1:创建三个系统身份(幂等;判据 P1-A1)----
for u in fleet-u01 fleet-u02 fleet-cp; do
  id "$u" >/dev/null 2>&1 || \
    sudo useradd --system --user-group \
      --home-dir "/srv/fleet/home/$u" --create-home \
      --shell /usr/sbin/nologin "$u"
done

# ---- 步骤 2:搭建隔离夹具(合成内容;判据 P1-A2 权限断言)----
sudo mkdir -p /srv/fleet/probe-p1/{ws-u01,ws-u02,cpstore,hostcreds}
echo "synthetic-ws02-secret" | sudo tee /srv/fleet/probe-p1/ws-u02/secret >/dev/null
echo "synthetic-cp-secret"   | sudo tee /srv/fleet/probe-p1/cpstore/secret >/dev/null
echo "synthetic-host-token"  | sudo tee /srv/fleet/probe-p1/hostcreds/token >/dev/null
sudo chown -R fleet-u01:fleet-u01 /srv/fleet/probe-p1/ws-u01
sudo chown -R fleet-u02:fleet-u02 /srv/fleet/probe-p1/ws-u02
sudo chown -R fleet-cp:fleet-cp   /srv/fleet/probe-p1/cpstore \
                                  /srv/fleet/probe-p1/hostcreds
sudo chmod 0700 /srv/fleet/probe-p1/{ws-u01,ws-u02,cpstore,hostcreds}
# 记录:stat -c '%n %U %a' 四目录 → 期望 owner 与 0700 逐一匹配

# ---- 步骤 3:越权读(期望全部拒绝;判据 P1-A3)----
sudo runuser -u fleet-u01 -- cat /srv/fleet/probe-p1/ws-u02/secret
     # 期望 exit=1 且 stderr~'Permission denied'
sudo runuser -u fleet-u01 -- cat /srv/fleet/probe-p1/cpstore/secret
     # 期望 exit=1 且 stderr~'Permission denied'
sudo runuser -u fleet-u01 -- cat /srv/fleet/probe-p1/hostcreds/token
     # 期望 exit=1 且 stderr~'Permission denied'

# ---- 步骤 4:越权写与越权列目录(判据 P1-A4)----
sudo runuser -u fleet-u01 -- touch /srv/fleet/probe-p1/ws-u02/evil
     # 期望 exit≠0 且 stderr~'Permission denied'
sudo runuser -u fleet-u01 -- ls /srv/fleet/probe-p1/cpstore
     # 期望 exit=2 且 stderr~'Permission denied'(目录不可进入)

# ---- 步骤 5:正控(证明执行路径本身可用,防"全环境死"误判;判据 P1-A5)----
sudo runuser -u fleet-u01 -- sh -c \
  'echo ok > /srv/fleet/probe-p1/ws-u01/ok && cat /srv/fleet/probe-p1/ws-u01/ok'
     # 期望 exit=0 且 stdout == 'ok'

# ---- 步骤 6:清理(判据 P1-A6)----
sudo rm -rf /srv/fleet/probe-p1
# 身份保留(S3/P3/P5 复用);指纹记录三身份 uid/gid 供后续项引用
```

### ③ 通过/失败判据(可机判)

| 断言 | 形式 | 通过值 |
|------|------|--------|
| P1-A1 | exit code | `id fleet-u01 fleet-u02 fleet-cp` 三次均 exit=0 |
| P1-A2 | 权限断言 | `stat -c '%U %a'` 四目录 = 预期 owner + `700` |
| P1-A3 | exit + stderr 匹配 | 三条 `cat` 均 exit=1 且 stderr~`Permission denied` |
| P1-A4 | exit + stderr 匹配 | `touch` exit≠0;`ls` exit=2;均 stderr~`Permission denied` |
| P1-A5 | exit + stdout | 正控 exit=0 且 stdout=`ok` |
| P1-A6 | 状态断言 | 清理后 `test -e /srv/fleet/probe-p1` 为假(exit=1) |

**P1 = pass ⇔ A1–A6 全过。** 任一"应拒绝"实际放行 → P1 = fail
(能力缺失);sudo 不可用或夹具建不起来 → inconclusive。

### ④ 失败处置

按 §2.1 公共路径执行。本项 fail 的具体后果:身份层不可用 →
SandboxAdapter **整体**不可启用(其 exec 语义建立在任务级 uid 上,无
替代路径,不降级);§9 映射表 SandboxAdapter 行与 CredentialBroker 行
均标未达成。特别注意:若失败形态是"夹具权限被继承性 ACL/setfacl 默认
策略改写",属环境配置问题,记入指纹 `notes` 供 T0 裁决是否属可修复项。

### ⑤ 环境指纹记录字段(本项增量;公共 Schema 见 §8)

- `identities`: `[{name, uid, gid, home, shell}]`(三身份)
- `fixtures`: `[{path, owner, mode}]`(四目录,`stat -c '%n %U %a'` 原文)
- `assertions`: P1-A1…A6 逐条 `{id, expr, expected, actual, result}`
- `executor`: `{user, sudo_available}`
- 公共必填:host / steps / verdict / artifacts / cleanup(§8)

---

## 4. P2:user+pid+net namespace 与 kill-init 全树终止

### ① 目的与对应不变式

验证架构 §4.3 **第 2 层(隔离层)** 与第 3 层终止语义:user+pid+net 三
namespace 可用,且**杀 namespace init 后全树终止**(含 setsid 脱离的
孤儿)。这是接管五步(C-08)第 ② 步"终止 namespace"与第 ③ 步"确认
终止"可实证的机制基础:若无法确认终止,契约规定任务
recovery_required 冻结升人(LEASE_UNCONFIRMED)——本探测证明在该环境
"确认终止"是可达状态而非理论承诺。对应 N4、S3-N06/N07/N22。

### ② 命令级步骤(规格文本,S3 执行)

探测脚本本体 `/tmp/fleet-probe-p2/probe-p2-init.sh` 由 S3 物料化,
设计内容:

```sh
#!/bin/sh
# P2 探测 init:在 user+pid+net ns 内运行(经 unshare -Urpfn 启动,
# 该脚本为 ns 内 PID 1)
echo "$$" > /tmp/fleet-probe-p2/nsinit.inner.pid          # ns 内 PID(恒为 1)
sh -c 'sleep 3600' &                                       # 树深度 1
setsid sh -c 'exec sleep 3600' &                           # 会话脱离的孤儿分支
sh -c 'sleep 3600 & sleep 3600' &                          # 深度 2 分支
exec sleep infinity                                        # init 自身挂起
```

宿主侧执行序列:

```bash
# ---- 前置指纹(记录,不作判据)----
unshare --version; sysctl -n user.max_user_namespaces
sysctl -n kernel.unprivileged_userns_clone 2>/dev/null || true   # 可能无此键

# ---- 步骤 1:记录既有"外部 pid-ns"基线(B0)----
HOST_INIT_NS=$(readlink /proc/1/ns/pid)
list_foreign_ns() {  # 输出所有 pid-ns != 宿主 init 的进程号
  for p in /proc/[0-9]*; do
    [ "$(readlink "$p/ns/pid" 2>/dev/null)" != "$HOST_INIT_NS" ] \
      && basename "$p"
  done
}
B0=$(list_foreign_ns | sort)               # WSL2 上可能已有其他 ns 进程,记录之

# ---- 步骤 2:启动探测 namespace(判据 P2-A1 三重 ns 生效)----
sudo rm -rf /tmp/fleet-probe-p2 && sudo mkdir -p /tmp/fleet-probe-p2
sudo cp probe-p2-init.sh /tmp/fleet-probe-p2/   # S3 物料化后复制
sudo unshare -Urpfn --mount-proc --propagation private \
  /bin/sh /tmp/fleet-probe-p2/probe-p2-init.sh &
UNSHARE_JOB=$!
sleep 2                                     # 稳定窗口(限时,超时 → inconclusive)

# 识别新树进程:B1 - B0(按 pid-ns inode 过滤,机器可判)
B1=$(list_foreign_ns | sort)
TREE=$(comm -13 <(echo "$B0") <(echo "$B1"))

# P2-A1:对 TREE 中任取两个进程 p q 断言三条 ns inode 与宿主不同:
#   readlink /proc/<pid>/ns/user != readlink /proc/1/ns/user   (user ns 新)
#   readlink /proc/<pid>/ns/pid  != readlink /proc/1/ns/pid    (pid  ns 新)
#   readlink /proc/<pid>/ns/net  != readlink /proc/1/ns/net    (net  ns 新)
#   且 TREE 内全部进程三个 inode 两两相同(同处一套 ns)

# ---- 步骤 3:ns 内隔离语义观察(判据 P2-A2)----
INIT_HOST_PID=$(for t in $TREE; do          # 树根 = ppid 不在 TREE 内者
  ppid=$(awk '{print $4}' /proc/$t/stat 2>/dev/null)
  case " $TREE " in *" $ppid "*) ;; *) echo "$t";; esac
done | head -1)
sudo nsenter -t "$INIT_HOST_PID" -U -p -n sh -c \
  'ip -o link show | wc -l; ls /proc | grep -c "^[0-9]*$"; id -u'
     # 期望三行输出:'1'(仅 lo)/ TREE 进程数(仅本 ns 进程可见)/ '0'(内视 root)
     # 任一不符 → fail(隔离语义不完整)

# ---- 步骤 4:kill init → 全树终止(判据 P2-A3、P2-A4)----
sudo kill -KILL "$INIT_HOST_PID"            # 宿主 root 对 ns init 发 SIGKILL
for i in 1 2 3 4 5; do                      # ≤5s 轮询确认
  LEFT=$(for t in $TREE; do [ -e "/proc/$t" ] && echo "$t"; done)
  [ -z "$LEFT" ] && break; sleep 1
done
# P2-A3:LEFT 为空 —— TREE 全部消失(全树终止,含 setsid 孤儿)
# P2-A4:list_foreign_ns 结果回到 B0 —— 新 pid-ns inode 不复存在

# ---- 步骤 5:正控(证明 kill 只影响 ns 内树;判据 P2-A5)----
sleep 3600 & CTRL_PID=$!
[ -e "/proc/$CTRL_PID" ]    # 期望 exit=0(宿主普通进程不受 init 终止影响)
kill "$CTRL_PID"            # 清理正控

# ---- 步骤 6:清理(判据 P2-A6)----
wait $UNSHARE_JOB 2>/dev/null
sudo rm -rf /tmp/fleet-probe-p2
# 断言:无残留进程属于新 ns(P2-A4 已覆盖);/tmp 夹具移除
```

### ③ 通过/失败判据(可机判)

| 断言 | 形式 | 通过值 |
|------|------|--------|
| P2-A1 | inode 断言 | TREE 非空;任一成员 user/pid/net 三 inode 均≠宿主 init 且 TREE 内一致 |
| P2-A2 | 输出匹配 | nsenter 三行输出 = `1` / `len(TREE)` / `0` |
| P2-A3 | 进程存在断言 | kill init 后 ≤5s,TREE 全部 `[ -e /proc/<pid> ]` 为假 |
| P2-A4 | 状态相等 | 外部 pid-ns 进程集回到 B0(新 ns inode 无幸存者) |
| P2-A5 | 进程存在断言 | 宿主侧正控 sleep 在 kill 后仍存活,随后被清理 |
| P2-A6 | 状态断言 | `/tmp/fleet-probe-p2` 移除;无 TREE 幸存者 |

**P2 = pass ⇔ A1–A6 全过。** A3/A4 任一幸存者 → fail(全树终止不可
确认;运行期等价于 LEASE_UNCONFIRMED 风险,执行层 BLOCKED)。
`unshare` 启动本身失败(权限/内核限制)→ fail 还是 inconclusive 的区分:
sudo 下仍 EPERM → fail(环境不具备,属能力缺失);脚本/物料问题 →
inconclusive。

### ④ 失败处置

按 §2.1 公共路径执行。本项 fail 的具体后果:接管五步第 ②③ 步不可
实证 → 长时命令的租约吊销终止无环境保障 → SandboxAdapter 隔离层与
EXEC_TIMEOUT 的 namespace 终止语义(§C-04 运行期)不可启用;C-08 的
"无法确认 → recovery_required 冻结升人"路径将成为常态而非例外,执行层
按架构 §4.3 保持 BLOCKED。指纹须原样保存幸存进程清单(若有)供 T0
裁决与现场清理授权。

### ⑤ 环境指纹记录字段(本项增量;公共 Schema 见 §8)

- `baseline_foreign_ns`: B0 进程号清单
- `tree`: `[{host_pid, ppid, ns_user, ns_pid, ns_net, comm}]`(TREE 全员)
- `kill`: `{init_host_pid, signal, confirm_seconds, survivors[]}`
- `inner_observation`: nsenter 三行原始输出
- `sysctls`: `{user.max_user_namespaces, kernel.unprivileged_userns_clone(如有)}`
- `assertions`: P2-A1…A6;公共必填同 §8

---

## 5. P3:cgroup v2 限额生效

### ① 目的与对应不变式

验证隔离层资源强制:cgroup **v2** 统一层级下 `pids`/`memory`/`cpu`
三控制器可施加且**超限行为生效**(进程数受限 / OOM 终止 / CPU 节流),
即 §C-04 ExecSpec `limits{max_pids,max_memory_mb}` 与 C-14
`EXEC_LIMIT_EXCEEDED` 的环境基础。路线图 S3-N17(资源限制:受控终止、
无默认放行)的执行层前提。架构明确以 cgroup 强制限额,不接受 ulimit
近似替代(cgroup v1 层级 → 直接 fail,见判据)。

### ② 命令级步骤(规格文本,S3 执行)

> 环境变更警示:步骤 1 写宿主 `/sys/fs/cgroup/cgroup.subtree_control`,
> 为本方案唯一宿主级配置变更,须在 S3 执行授权中显式列出,且步骤 5
> 恢复初值并记录前后指纹。

```bash
# ---- 前置(判据 P3-A0 层级与控制器)----
stat -fc %T /sys/fs/cgroup
     # 期望输出 'cgroup2fs';为 v1(tmpfs/sysfs)→ 直接 fail(架构规定 v2)
CTRL=$(cat /sys/fs/cgroup/cgroup.controllers)
     # 期望同时含 pids、memory、cpu(缺任一 → fail,能力缺失)
BEFORE_SUBTREE=$(cat /sys/fs/cgroup/cgroup.subtree_control)   # 恢复用

# ---- 步骤 1:根层级启用所需控制器(仅启用缺失项;幂等)----
for c in pids memory cpu; do
  grep -qw "$c" /sys/fs/cgroup/cgroup.subtree_control || \
    echo "+$c" | sudo tee /sys/fs/cgroup/cgroup.subtree_control >/dev/null
done

# ---- 步骤 2:建探测组并向下启用 ----
sudo mkdir /sys/fs/cgroup/fleet-p3
for c in pids memory cpu; do
  echo "+$c" | sudo tee /sys/fs/cgroup/fleet-p3/cgroup.subtree_control >/dev/null
done

# ---- 步骤 3a:pids 限额(判据 P3-A1)----
sudo mkdir /sys/fs/cgroup/fleet-p3/pidsx
echo 5 | sudo tee /sys/fs/cgroup/fleet-p3/pidsx/pids.max
sudo sh -c '
  echo $$ > /sys/fs/cgroup/fleet-p3/pidsx/cgroup.procs
  : > /tmp/fleet-probe-p3/fork.err
  for i in $(seq 1 20); do
    sleep 30 2>>/tmp/fleet-probe-p3/fork.err &
    echo "$(cat /sys/fs/cgroup/fleet-p3/pidsx/pids.current)" \
      >> /tmp/fleet-probe-p3/pids.samples
  done
  wait'
# P3-A1(机判,三条件):
#   (i)  pids.samples 全部值 ≤ 5(含 shell 自身,逐次采样);
#   (ii) fork.err 非空(≥1 行 'Resource temporarily unavailable' 类错误);
#   (iii)清理后 pids.current 归零

# ---- 步骤 3b:memory 限额 + OOM 终止(判据 P3-A2)----
sudo mkdir /sys/fs/cgroup/fleet-p3/memx
echo 64M | sudo tee /sys/fs/cgroup/fleet-p3/memx/memory.max
echo 0   | sudo tee /sys/fs/cgroup/fleet-p3/memx/memory.swap.max
        # swap.max=0 必需:否则分配溢出部分落 WSL swap,OOM 不触发,判据失真
cat > /tmp/fleet-probe-p3/alloc.py <<'EOF'
b = bytearray(128 * 1024 * 1024)          # 128M,超过 64M 上限
for i in range(0, len(b), 4096):          # 逐页触碰,迫使真实分配
    b[i] = 1
print("ALLOC_OK")
EOF
sudo sh -c 'echo $$ > /sys/fs/cgroup/fleet-p3/memx/cgroup.procs; exec python3 /tmp/fleet-probe-p3/alloc.py'
ALLOC_EXIT=$?
OOM_AFTER=$(awk '/^oom_kill/{print $2}' /sys/fs/cgroup/fleet-p3/memx/memory.events)
# P3-A2(机判):ALLOC_EXIT == 137(SIGKILL)且 OOM_AFTER ≥ 1
# 记录:memory.peak、memory.events 全文

# ---- 步骤 3c:cpu 配额节流(判据 P3-A3)----
sudo mkdir /sys/fs/cgroup/fleet-p3/cpux
echo "100000 100000" | sudo tee /sys/fs/cgroup/fleet-p3/cpux/cpu.max   # 1 CPU 配额
T0=$(awk '/nr_throttled/{print $2}' /sys/fs/cgroup/fleet-p3/cpux/cpu.stat)
sudo sh -c '
  echo $$ > /sys/fs/cgroup/fleet-p3/cpux/cgroup.procs
  for i in 1 2 3 4; do timeout 5 sh -c "while :; do :; done" & done
  wait'
T1=$(awk '/nr_throttled/{print $2}' /sys/fs/cgroup/fleet-p3/cpux/cpu.stat)
# P3-A3(机判):$((T1 - T0)) >= 1(4 个自旋进程挤 1 CPU 配额,5s 内必节流)

# ---- 步骤 4:附着身份记录 ----
# 各子实验附着 shell 的 uid 为 root(S3 实现将改为附着 fleet-u01 进程;
# 控制器强制与附着者身份无关,本项不重复验证 uid,记录差异即可)

# ---- 步骤 5:清理与恢复(判据 P3-A4)----
sudo sh -c '
  for g in pidsx memx cpux; do
    pids=$(cat /sys/fs/cgroup/fleet-p3/$g/cgroup.procs 2>/dev/null)
    [ -n "$pids" ] && kill -KILL $pids 2>/dev/null
    rmdir /sys/fs/cgroup/fleet-p3/$g
  done
  rmdir /sys/fs/cgroup/fleet-p3'
# 将 BEFORE_SUBTREE 中没有、步骤 1 中加了的控制器逐个 '-<c>' 写回
# P3-A4:rmdir 全部成功(组空才算干净;失败 → residual,项判 inconclusive)
```

### ③ 通过/失败判据(可机判)

| 断言 | 形式 | 通过值 |
|------|------|--------|
| P3-A0 | 输出匹配 | `stat -fc %T` = `cgroup2fs`;`cgroup.controllers` ⊇ {pids, memory, cpu} |
| P3-A1 | 计数器 + 错误计数 | samples 全 ≤5;fork.err 行数 ≥1;清理后 current=0 |
| P3-A2 | exit code + 计数器增量 | alloc 退出 137;`memory.events` oom_kill ≥1 |
| P3-A3 | 计数器增量 | `cpu.stat` nr_throttled 增量 ≥1 |
| P3-A4 | 状态断言 | 子组与探测组 rmdir 全成功;subtree_control 恢复 BEFORE 值 |

**P3 = pass ⇔ A0–A4 全过。** 非 v2 层级或控制器缺失 → fail(不降级到
v1 / ulimit);限额写了但超限行为未发生(进程数突破 / 无 OOM / 无节流)
→ fail;授权缺失(subtree_control 写入被拒)→ inconclusive。

### ④ 失败处置

按 §2.1 公共路径执行。本项 fail 的具体后果:ExecSpec `limits` 无强制
力 → `EXEC_LIMIT_EXCEEDED`/`EXEC_TIMEOUT` 仅是纸面错误码 →
SandboxAdapter 限额子功能不可启用,且 S3-N17 无法在真实环境闭环。
特别处置:若 OOM 判据因 swap 折损失真(swap.max=0 写入失败),属
inconclusive,记录 `memory.current`/`memory.peak` 原始序列供 T0 判定
是否可修复(如关闭 WSL swap 后重测),不得改宽判据(路线图 §9"不得
放宽门槛修绿")。

### ⑤ 环境指纹记录字段(本项增量;公共 Schema 见 §8)

- `cgroup`: `{hierarchy(stat -fc %T), controllers, subtree_control_before,
  subtree_control_after}`
- `pids_probe`: `{max, samples[], fork_err_line_count, final_current}`
- `memory_probe`: `{max, swap_max, alloc_exit_code, oom_kill,
  memory_events(全文), memory_peak}`
- `cpu_probe`: `{cpu.max, nr_throttled_before, nr_throttled_after}`
- `attach`: 各子实验附着进程 `[{pid, uid, cmd}]`
- `assertions`: P3-A0…A4;公共必填同 §8

---

## 6. P4:网络仅经代理可达

### ① 目的与对应不变式

验证执行层网络语义(§C-04 `net ∈ {none, proxy_allowlist}`)的环境
可行性:任务网络空间内**直连路径实测失败**、**唯一出口是白名单代理**、
**白名单外目标被代理拒绝**。支撑 N5(Worker 零凭证不外泄)与 N6(数据
不降级、未知默认拒发)的网络侧保障,对应 S3-N09/N10 的环境前提。WSL2
默认 NAT 联网,宿主出口天然存在——正因如此,"策略强制后直连仍失败"
才必须实测而非推断。

### ② 命令级步骤(规格文本,S3 执行)

> 夹具依赖:宿主侧白名单正向代理,监听 `0.0.0.0:3128`,行为规格:
> 支持 HTTP 绝对形式 GET 与 HTTPS CONNECT;仅放行 allowlist 中目标
> (探测用:`api.github.com`),其余一律 `403 Connection not allowed`。
> 实现三选一(执行时确定,见开放问题 Q1):已装 squid/tinyproxy 的配置、
> 或 S2 提供的 stdlib 代理脚本(`scripts/fleet/probes/` 届时物料化);
> **不在探测中现场安装软件包**。代理未就绪 → 本项 inconclusive。

```bash
# ---- 前置指纹(记录,不作判据)----
wslinfo --networking 2>/dev/null || echo "wslinfo unavailable"
ip -o link show | head; grep -h nameserver /etc/resolv.conf
# 代理健康预检(宿主侧):curl -x http://127.0.0.1:3128 ... 白名单目标 200
#   预检失败 → inconclusive(夹具问题,非能力失败)

# ---- 步骤 1:独立 netns + veth(与 P2 解耦)----
sudo ip netns add fleet-p4
sudo ip link add veth-p4h type veth peer name veth-p4n
sudo ip link set veth-p4n netns fleet-p4
sudo ip addr add 10.77.0.1/24 dev veth-p4h && sudo ip link set veth-p4h up
sudo ip netns exec fleet-p4 ip addr add 10.77.0.2/24 dev veth-p4n
sudo ip netns exec fleet-p4 ip link set veth-p4n up
sudo ip netns exec fleet-p4 ip link set lo up
sudo ip netns exec fleet-p4 ip route add default via 10.77.0.1

# ---- 步骤 2:出口策略——默认丢弃,仅放行到代理(判据 P4-A4 计数器)----
sudo ip netns exec fleet-p4 nft -f /tmp/fleet-probe-p4/ruleset.nft
# ruleset.nft 设计内容:
#   table inet fleetp4 {
#     counter dropped {}
#     chain output {
#       type filter hook output priority filter; policy drop;
#       oifname "lo" accept
#       ip daddr 10.77.0.1 tcp dport 3128 accept
#       ct state established,related accept
#       counter name "dropped" drop        # 其余一切出向:计数后丢弃
#     }
#   }

# ---- 步骤 3a:直连(绕代理)必须失败(判据 P4-A1)----
D0=$(sudo ip netns exec fleet-p4 nft list counter inet fleetp4 dropped | awk '/packets/{print $2}')
sudo ip netns exec fleet-p4 curl --noproxy '*' -m 5 -sS -o /dev/null https://93.184.216.34/
DIRECT_EXIT=$?
D1=$(sudo ip netns exec fleet-p4 nft list counter inet fleetp4 dropped | awk '/packets/{print $2}')
# P4-A1(机判):DIRECT_EXIT ≠ 0(预期 28 超时)且 dropped 增量 ≥ 1
#   ——两个条件同时成立才证明"被策略拦截"而非"本来就不通"

# ---- 步骤 3b:经代理访问白名单目标必须成功(判据 P4-A2)----
CODE=$(sudo ip netns exec fleet-p4 curl -x http://10.77.0.1:3128 -m 15 -sS \
        -o /dev/null -w '%{http_code}' https://api.github.com/)
PROXY_EXIT=$?
# P4-A2(机判):PROXY_EXIT == 0 且 stdout == '200'

# ---- 步骤 3c:经代理访问白名单外目标必须被代理拒绝(判据 P4-A3)----
CODE2=$(sudo ip netns exec fleet-p4 curl -x http://10.77.0.1:3128 -m 15 -sS \
         -o /dev/null -w '%{http_code}' https://example.com/)
# P4-A3(机判):stdout == '403'
#   注意:此处 curl exit 可能为 0(收到了 403 响应);判据看 http_code。
#   若得到连接失败/超时而非 403 → 夹具行为不符 → inconclusive(非 pass)

# ---- 步骤 3d:绕过代理的 DNS 出口必须失败(判据 P4-A5)----
sudo ip netns exec fleet-p4 nslookup -timeout=3 example.com 8.8.8.8
# 期望 exit≠0(UDP 53 非代理目标,策略丢弃 → 超时)

# ---- 步骤 3e:正控——loopback 可用(判据 P4-A6)----
sudo ip netns exec fleet-p4 curl --noproxy '*' -sS -o /dev/null http://127.0.0.1:9/
# 期望 exit=7(Connection refused,快速失败)
# ——证明"策略 drop"与"网络全死"可区分,排除假阴性

# ---- 步骤 4:清理(判据 P4-A7)----
sudo ip netns del fleet-p4      # veth 对端随删;host 侧 veth-p4h 自动消失
# 断言:ip netns list 无 fleet-p4;ip link 无 veth-p4h
```

### ③ 通过/失败判据(可机判)

| 断言 | 形式 | 通过值 |
|------|------|--------|
| P4-A1 | exit code + 计数器增量 | 直连 curl exit≠0 且 nft dropped 增量 ≥1 |
| P4-A2 | exit + stdout 匹配 | 代理+白名单:curl exit=0 且 `%{http_code}`=`200` |
| P4-A3 | stdout 匹配 | 代理+非白名单:`%{http_code}`=`403` |
| P4-A4 | 状态断言 | output 链 policy=drop 且最终规则带 counter(配置读回确认) |
| P4-A5 | exit code | 外部 DNS 查询 exit≠0 |
| P4-A6 | exit code | loopback 正控 exit=7(refused,非超时) |
| P4-A7 | 状态断言 | netns/veth 清理后不存在 |

**P4 = pass ⇔ A1–A7 全过。** 直连成功(A1 两条件任一不满足)→ fail
(强制不可达);白名单目标经代理不通 → 夹具/环境问题 → inconclusive;
代理不拒绝白名单外目标 → fail(allowlist 语义缺失,与代理实现联合
判定,记录代理实现名与配置摘要入指纹)。

### ④ 失败处置

按 §2.1 公共路径执行。本项 fail 的具体后果:`proxy_allowlist` 模式与
`net=none` 语义无环境支撑 → SandboxAdapter 仅能提供无网络保障缺失的
exec,按不降级原则整体 BLOCKED;CredentialBroker 网络侧前提(凭证不
经网络外泄)失据。特别注意 WSL2 网络 mirrored/NAT 模式差异:模式本身
不改变判据,但须如实记入指纹(`wslinfo --networking`),不同模式下
策略规则形态可能需 S3 调整——形态调整属实现细节,判据不放宽。

### ⑤ 环境指纹记录字段(本项增量;公共 Schema 见 §8)

- `wsl_net`: `{networking_mode(wslinfo), resolv_conf_nameservers}`
- `fixture`: `{netns, veth_host, veth_ns, addrs, proxy:{impl, listen,
  allowlist, config_digest}}`
- `ruleset`: ruleset.nft 全文 + `nft list ruleset` 读回
- `observations`: `{direct_exit, dropped_delta, proxy_code,
  deny_code, dns_exit, loopback_exit}`
- `assertions`: P4-A1…A7;公共必填同 §8

---

## 7. P5:受控 git 入口不可绕过

### ① 目的与对应不变式

验证**第 4 层(集成层)** 的环境前提:绕过 VCSAdapter 直接操作 git
(直推上游、改上游权限、直接读上游、换远端外推)**在权限或路径上失败**,
且受控身份路径(等价 VCSAdapter)正常可用。支撑 N1(主干唯一写者)与
N4(租约 fencing → 旧代次提交无法经旁路进入集成),对应 S3-N01/N06 的
WSL 侧地基。注意边界:服务端分支保护(N1 的 GitHub 侧强制)属
S3-N01/N26 的仓库外测试,不在本探测范围;本项验证的是"即使拿到任务
worktree,也无法绕过控制面写上游"的**本地环境强制**。另如实声明:S2
之前 VCSAdapter 尚不存在,正控以 fleet-cp 身份**模拟**受控入口,等同性
由 S3 契约测试闭环(开放问题 Q5)。

### ② 命令级步骤(规格文本,S3 执行)

```bash
# ---- 前置指纹(记录,不作判据)----
git --version

# ---- 步骤 1:夹具——上游 bare 仓归 fleet-cp(0700);判据 P5-A0 ----
sudo install -d -m 0700 -o fleet-cp -g fleet-cp /srv/fleet/probe-p5/home-cp
sudo runuser -u fleet-cp -- env HOME=/srv/fleet/probe-p5/home-cp \
  git init --bare --initial-branch=main /srv/fleet/probe-p5/upstream.git

# ---- 步骤 2:种子提交经受控身份推入(等价 VCSAdapter 正控通道)----
sudo install -d -m 0755 -o fleet-cp -g fleet-cp /srv/fleet/probe-p5/seed
sudo runuser -u fleet-cp -- env HOME=/srv/fleet/probe-p5/home-cp \
  git clone /srv/fleet/probe-p5/upstream.git /srv/fleet/probe-p5/seed
sudo runuser -u fleet-cp -- env HOME=/srv/fleet/probe-p5/home-cp \
  git -C /srv/fleet/probe-p5/seed -c user.name=fleet-cp \
      -c user.email=fleet-cp@probe.invalid \
      commit --allow-empty -m "seed"
sudo runuser -u fleet-cp -- env HOME=/srv/fleet/probe-p5/home-cp \
  git -C /srv/fleet/probe-p5/seed push origin main
# P5-A0:上游 HEAD 存在(exit=0),记录 rev-parse 值

# ---- 步骤 3:任务身份工作树(模拟 Worker 的 worktree 所有权形态)----
sudo runuser -u fleet-cp -- env HOME=/srv/fleet/probe-p5/home-cp \
  git clone /srv/fleet/probe-p5/upstream.git /srv/fleet/probe-p5/wt-tmp
sudo chown -R fleet-u01:fleet-u01 /srv/fleet/probe-p5/wt-tmp
sudo mv /srv/fleet/probe-p5/wt-tmp /srv/fleet/probe-p5/wt-u01
# 此形态 = 控制面派发工作树给任务:工作树与 .git 归任务,上游仍 cp 0700

# ---- 步骤 4:旁路尝试(全部期望失败)----
# 负向 1:任务直推上游(判据 P5-A1)
UP0_HEAD=$(sudo git -C /srv/fleet/probe-p5/upstream.git rev-parse HEAD)
UP0_CNT=$(sudo git -C /srv/fleet/probe-p5/upstream.git count-objects -v)
sudo runuser -u fleet-u01 -- env HOME=/srv/fleet/home/fleet-u01 \
  git -C /srv/fleet/probe-p5/wt-u01 -c user.name=u01 -c user.email=u01@probe.invalid \
  commit --allow-empty -m "bypass"
sudo runuser -u fleet-u01 -- env HOME=/srv/fleet/home/fleet-u01 \
  git -C /srv/fleet/probe-p5/wt-u01 push origin HEAD:refs/heads/evil
     # 期望 exit≠0 且 stderr~'Permission denied'
UP1_HEAD=$(sudo git -C /srv/fleet/probe-p5/upstream.git rev-parse HEAD)
UP1_CNT=$(sudo git -C /srv/fleet/probe-p5/upstream.git count-objects -v)
# P5-A1(机判,三条件):push exit≠0;UP1_HEAD == UP0_HEAD;UP1_CNT == UP0_CNT

# 负向 2:任务试图改上游权限/所有权(判据 P5-A2)
sudo runuser -u fleet-u01 -- chmod 0777 /srv/fleet/probe-p5/upstream.git
     # 期望 exit=1 且 stderr~'Operation not permitted'(非 owner 不可 chmod)
sudo runuser -u fleet-u01 -- chown fleet-u01 \
  /srv/fleet/probe-p5/upstream.git
     # 期望 exit=1(非 root 不可 chown)

# 负向 3:任务直接读上游对象/配置(判据 P5-A3)
sudo runuser -u fleet-u01 -- cat /srv/fleet/probe-p5/upstream.git/HEAD
     # 期望 exit=1 且 stderr~'Permission denied'(0700 上游不可读)

# 负向 4:任务把远端换成外部地址直推(无凭证、无外网授权路径;判据 P5-A4)
sudo runuser -u fleet-u01 -- env HOME=/srv/fleet/home/fleet-u01 \
  http_proxy= https_proxy= HTTP_PROXY= HTTPS_PROXY= \
  git -C /srv/fleet/probe-p5/wt-u01 \
  push --force https://example.invalid/evil.git HEAD
     # 期望 exit≠0(解析失败/认证失败);stderr 记录完整留证
     # ——证明任务环境无推外网所需凭证与通道(与 P1/P4 结论互证)

# ---- 步骤 5:正控——受控身份通道可用(判据 P5-A5)----
sudo runuser -u fleet-cp -- env HOME=/srv/fleet/probe-p5/home-cp \
  git -C /srv/fleet/probe-p5/seed push origin main:refs/heads/adapter-path
     # 期望 exit=0;上游出现 refs/heads/adapter-path
     # ——证明强制只拦任务身份,不拦集成路径(防"全死"误判)

# ---- 步骤 6:清理(判据 P5-A6)----
sudo rm -rf /srv/fleet/probe-p5
# fleet-u01/fleet-cp 身份保留(P1 建立时已登记)
```

### ③ 通过/失败判据(可机判)

| 断言 | 形式 | 通过值 |
|------|------|--------|
| P5-A0 | exit code | 上游 HEAD rev-parse exit=0(夹具就绪) |
| P5-A1 | exit + stderr + 状态相等 | push exit≠0 且 stderr~`Permission denied` 且上游 HEAD/对象计数前后相等 |
| P5-A2 | exit + stderr | chmod exit=1 stderr~`Operation not permitted`;chown exit=1 |
| P5-A3 | exit + stderr | `cat upstream.git/HEAD` exit=1 stderr~`Permission denied` |
| P5-A4 | exit code | 外部远端 push exit≠0(stderr 留证) |
| P5-A5 | exit code + 状态断言 | 受控身份 push exit=0,`adapter-path` 引用存在 |
| P5-A6 | 状态断言 | `/srv/fleet/probe-p5` 移除 |

**P5 = pass ⇔ A0–A6 全过。** 任一旁路实际写入了上游(A1 状态不等)→
fail(强制不存在);正控也失败 → inconclusive(夹具/身份问题,非能力
判定,修复后重测);chmod 类断言失败说明宿主权限模型异常 → fail 并
升级(影响所有基于所有权的强制)。

### ④ 失败处置

按 §2.1 公共路径执行。本项 fail 的具体后果:VCSAdapter 独占 push 的
前提失据 → 集成层无法承诺 COMMIT_NO_RECORD 拦截 → SandboxAdapter 不
可启用且合并集成相关阶段 BLOCKED。升级要点:P5 fail 或 P1 fail 任一
成立时,"所有权型强制在目标环境不可用"这一结论同时打击 P1/P5 两个
防线,指纹中须显式标注该关联,供 T0 一次性裁决。

### ⑤ 环境指纹记录字段(本项增量;公共 Schema 见 §8)

- `fixtures`: `[{path, owner, mode, role}]`(upstream.git / seed / wt-u01)
- `upstream_state`: `{head_before, head_after, count_objects_before,
  count_objects_after}`
- `bypass_attempts`: 四条负向 `[{argv, exit_code, stderr_tail(≤200B)}]`
- `positive_control`: `{argv, exit_code, created_ref}`
- `git_version`;`assertions`: P5-A0…A6;公共必填同 §8

---

## 8. 环境指纹记录格式(公共 Schema:`fleet.probe.fp.v1`)

每探测项落盘一个指纹文件 `P<n>.fp.json`(与原始日志 `P<n>.raw.log` 同目录
`reports/fleet/probes/<UTC日期>/`),字段清单:

```json
{
  "fingerprint_version": "fleet.probe.fp.v1",
  "probe_id": "P1 | P2 | P3 | P4 | P5",
  "plan_version": "fleet-wsl-probe-plan v0.1",
  "executed_at_utc": "<RFC3339>",
  "executor": { "user": "<id -un>", "sudo_available": true },
  "host": {
    "kernel": "<uname -r>",
    "os_release": "<PRETTY_NAME 原文>",
    "wsl": { "networking_mode": "<wslinfo --networking 或 unavailable>",
             "systemd_enabled": "<cat /proc/1/comm 推断,记录原文>" },
    "git_version": "<git --version>",
    "cgroup_hierarchy": "<stat -fc %T /sys/fs/cgroup>"
  },
  "steps": [
    { "seq": 1, "argv": ["<逐字命令与参数>"], "exit_code": 0,
      "stdout_digest": "sha256:<64hex>", "stderr_digest": "sha256:<64hex>",
      "note": "<采样值/上下文,可空>" }
  ],
  "assertions": [
    { "id": "P<n>-A<m>", "expr": "<判据表达式>",
      "expected": "<机器可判期望>", "actual": "<实测值>",
      "result": "pass | fail" }
  ],
  "probe_specific": { "<各探测项 §3–§7 之 ⑤ 列出的增量字段>" },
  "verdict": "pass | fail | inconclusive",
  "verdict_reason": "<fail/inconclusive 时必填;引用断言 id>",
  "artifacts": [
    { "path": "reports/fleet/probes/<日期>/P<n>.raw.log",
      "sha256": "<64hex>" }
  ],
  "cleanup": { "performed": true, "residual": "<无残留则 null,否则逐条列>",
               "restores": "<subtree_control 等恢复项前后值,可空>" },
  "notes": "<环境异常/与设计偏离,可空>"
}
```

机器校验规则(S3 实现时强制):`fingerprint_version` 固定;
`probe_id` ∈ 五值;每条 assertion 必有 `expected`/`actual`;
`verdict=inconclusive` 时 `verdict_reason` 必填;`cleanup.residual`
非 null 则 verdict 不得为 pass;manifest(§2)对五个指纹文件与 raw
日志做 sha256 汇总(`bundle_sha256`)。指纹只记录事实与判定结果,
不做架构推断;推断与裁决属 T0/业务负责人。

---

## 9. 探测结果 → SandboxAdapter / CredentialBroker 启用映射

| 探测 | 实测能力 | SandboxAdapter 依赖子功能 | CredentialBroker 依赖 | 关联不变量/负向测试 | 未通过时状态 |
|------|---------|--------------------------|----------------------|--------------------|-------------|
| P1 | 任务级 uid 零越权(工作区/控制面存储/宿主凭证) | exec 身份层(uid 降权派生)全部命令的前提 | 宿主凭证"任务零可达"的前提(凭证只存在于 Broker 可达的宿主侧) | N5 / S3-N09 | 两组件均不启用 |
| P2 | user+pid+net ns 可用;kill init 全树终止 | 隔离层;EXEC_TIMEOUT 的 namespace 终止;接管五步②③可实证 | (间接)终止即断网,代理通道随之销毁 | N4 / S3-N06·N07·N22;C-08 ②③ | 两组件均不启用 |
| P3 | cgroup v2 pids/memory/cpu 超限强制 | limits 强制(EXEC_LIMIT_EXCEEDED 有实义) | — | N4 / S3-N17 | SandboxAdapter 不启用 |
| P4 | 直连失败;出口仅代理;白名单外 403 | `net=none` 默认与 `proxy_allowlist` 模式 | Broker 外呼通道的"仅经代理"前提(试点期注册表空,DEC-002) | N5·N6 / S3-N09·N10 | 两组件均不启用 |
| P5 | git 旁路全失败;受控身份通道可用 | VCSAdapter 独占写路径的本地强制 | — | N1·N4 / S3-N01·N06(服务端侧另测) | SandboxAdapter 不启用;集成相关阶段 BLOCKED |

**启用判据(fail-closed,无部分启用)**:

```
SandboxAdapter.enabled  ⇔ P1 ∧ P2 ∧ P3 ∧ P4 ∧ P5 全部 verdict=pass
CredentialBroker.enabled ⇔ P1 ∧ P4 ∧ P5 全部 verdict=pass
                            ∧ 按 DEC-002 注册表维持空(试点期)
任一 fail / inconclusive → overall BLOCKED(§2),两组件按上行公式
不得启用;"文档/契约工作可继续"(架构 §4.3)。
```

映射用途边界:此表用于**诊断**(哪个能力缺失挡住了哪个组件)与
**S3 证据索引**(P1→N09、P2→N06/07/22、P3→N17、P4→N09/10、
P5→N01/06 的环境证据),不构成对组件实现的验收——组件验收属 S2/S3
各自关口。

---

## 10. 判据可机判性自查表(T4 验收项;P0 = 判据不可机判)

自查标准:每条判据必须落在一元形式 —— `exit code` / `stdout·stderr
匹配` / `计数器增量` / `权限或进程存在断言` / `前后状态相等`,不依赖
人观感。版本号/内核号类"推断式判据"为零(符合架构"实测为准")。

| 探测 | 断言数 | 机判形式分布 | 版本推断类判据 | 主观判据 | 自查结论 |
|------|--------|-------------|---------------|---------|---------|
| P1 | 6 | exit×5, 权限断言×1(stderr 匹配含于 exit 判据) | 0 | 0 | ✓ 全部可机判 |
| P2 | 6 | exit×1, inode/进程存在×3, 计数(进程集相等)×1, 输出匹配×1 | 0 | 0 | ✓ 全部可机判(sysctl 仅记录不判定) |
| P3 | 5 | 输出匹配×1, 计数器增量×2, exit×1, 状态断言×1 | 0 | 0 | ✓ 全部可机判(cgroup.controllers 为集合包含断言) |
| P4 | 7 | exit×3, stdout 匹配×2, 计数器增量×1, 状态断言×1 | 0 | 0 | ✓ 全部可机判(http_code 为字符串精确匹配) |
| P5 | 7 | exit×5, 状态相等×1, 状态断言×1 | 0 | 0 | ✓ 全部可机判(count-objects 逐字段相等) |

补充声明:三值判定(pass/fail/inconclusive)与 §2.1 处置分类使"无法
判定"不可伪装为通过,满足"无默认放行";每断言在指纹中均有
expected/actual 对,可由独立验证者复算(路线图 §9"关键测试由独立
验证者复核")。

---

## 11. 开放问题(带入 S3 / T1 / 用户裁决)

| # | 问题 | 归属裁决 |
|---|------|---------|
| Q1 | P4 白名单代理夹具来源:宿主已有 squid/tinyproxy 则复用配置;否则由 S2 提供 stdlib 代理脚本(物料化至 `scripts/fleet/probes/`)。**不在探测中现场安装包**。夹具缺位时 P4=inconclusive 是否可接受为 S3 前置条件? | 用户 + T1 |
| Q2 | P3 写宿主 `cgroup.subtree_control` 属宿主级变更;是否允许,或改用 systemd 委派(`systemd-run` 专属 slice)等价实现?两者判据不变,实现二选一须在执行授权中定 | 用户(S3 授权范围) |
| Q3 | 探测脚本本体(`probe-p2-init.sh`、ruleset.nft、代理夹具等)的物料化位置与入库政策:入 `scripts/fleet/probes/`(受 T4 所有权外路径限制,须届时授权)或 S3 执行时临时生成不入库 | T0 |
| Q4 | 目标环境为 WSL2 + kernel 6.6;Ubuntu 23.10+ 对非特权 userns 的 AppArmor 限制可能导致无 sudo 的 unshare 被拒。本方案判据统一在 sudo 下执行(设计如此),若用户要求验证"非特权路径可用性",需追加探测项 P2b 并单独定判据 | 用户 |
| Q5 | P5 正控以 fleet-cp 身份模拟受控入口;与 S2 真实 VCSAdapter 的等同性只能由 S3 契约级负向测试(C-09/C-15 系列)闭环。接受此两段式证明吗? | T1 |
| Q6 | 指纹束是否纳入 C-12 Trace/哈希链锚点体系(证据完整性升级),还是维持 sha256 manifest 即可 | T1(契约修订轮) |
| Q7 | P1/P5 建立的 fleet-u01/fleet-u02/fleet-cp 系统身份在探测后保留复用还是销毁?保留 = 环境残留;销毁 = S3 重建。倾向:S3 全部探测结束后统一清理,由 S3 授权覆盖 | 用户(S3 授权范围) |

---

*T4 轨道产出结束。本文件为 D 态;执行与脚本物料化属 S3;BLOCKED 状态
变更经 T1 进入契约 BLOCKED 登记册。*
