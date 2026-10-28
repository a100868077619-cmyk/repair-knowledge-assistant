# 实施计划:scripts/check_secrets_static.py(静态密钥检测)

> 本文件由【规划阶段】智能体产出。本阶段只做了只读勘查 + 写入本文件,
> 未改动 `.s4/` 与任务允许路径之外的任何文件。后续实施按本计划执行。

## 1. 任务理解(冻结规格,不重释)

- 新建 `scripts/check_secrets_static.py`:对 `--paths` 指定的路径集(文件或目录,
  目录递归展开)做**静态**密钥/凭证模式检测:
  - AK/SK 形态:Aliyun AccessKey ID(`LTAI` 前缀形态)、AWS AccessKey ID
    (`AKIA`/`ASIA` + 16 位大写字母数字);
  - token/密钥赋值:代码内带引号赋值(`password/token/api_key/secret/...`),
    以及 `.env` 风格的行首大写无引号赋值;
  - 私钥块:`-----BEGIN ... PRIVATE KEY-----`;
  - 常见带前缀 token 形态(`ghp_`/`gho_`/`github_pat_` 等)。
- 行为红线:**只检测、不删除、不联网**;纯标准库,不装任何依赖。
- 退出码语义:`0` 干净 / `1` 命中 / `2` 用法错误(缺 `--paths`、路径不存在)。
- 命中输出不回显完整密钥,只给脱敏 preview(首 6 字符 + `***`),
  呼应 AGENTS.md「不把密钥贴进日志/报告」的纪律。
- 新建测试 `scripts/tests/test_check_secrets_static.py` + 自造假值夹具
  `scripts/tests/fixtures/secrets_scan_*/**`:自造假密钥**全部命中**;
  干净树**零误报**。夹具样例全部自造,严禁复制真实凭证。
- 硬边界:只允许改动三类允许路径;禁止 commit/push/联网/装依赖/触发云服务;
  不动 `docs/design/**`、`packages/fleet_control/**`、`reports/**`、登记表;
  允许路径内新增文件须 `git add`(只 add 不 commit);完成后写 `.s4/final.md`
  (`.s4/` 不算改动产物)。

## 2. 现状勘查结论(只读)

- `.venv/bin/python` = Python 3.14.4(无 `scripts/__init__.py`、无
  `scripts/tests/__init__.py`;从仓库根按路径方式跑 unittest 依赖命名空间包,
  与既有 `scripts/tests/test_check_wechat_public_entry.py` 的
  `from scripts.check_wechat_public_entry import ...` 用法一致,已验证可行)。
- `scripts/` 下**无既有**密钥扫描类工具(grep `secret|LTAI|AKIA` 无命中),
  不存在可复用助手,新建即为本任务范围;同类 `check_*` 脚本均为纯 stdlib。
- 脚本风格约定:`from __future__ import annotations`、`main() -> int`、
  `raise SystemExit(main())`(参照 `scripts/check_pdf_runtime.py`)。
- 测试风格约定:unittest;`ROOT = Path(__file__).resolve().parents[2]`;
  参照 `scripts/tests/test_local_pipeline.py` 的
  `sys.path.insert(0, str(ROOT / "scripts"))` + 平铺 import(最稳,不依赖包结构)。
- `.s4/` 现仅 `materialized.json`(`{"paths": []}`),无额外验收登记。

## 3. 检测规则设计(草案;红绿循环中以夹具为最终仲裁)

| rule_id | 草案正则 | 备注 |
| --- | --- | --- |
| `aliyun-access-key-id` | `\bLTAI[0-9A-Za-z]{12,}\b` | 阿里云 AK 形态(本项目云厂商语境) |
| `aws-access-key-id` | `\b(?:AKIA\|ASIA)[0-9A-Z]{16}\b` | AWS AK 形态 |
| `github-token` | `\b(?:gh[pousr]_\|github_pat_)[0-9A-Za-z_]{16,}\b` | 带前缀 token 形态 |
| `private-key-block` | `-----BEGIN [A-Z0-9 ]*PRIVATE KEY( BLOCK)?-----` | 覆盖 RSA/EC/DSA/OPENSSH/PGP 等 |
| `secret-assignment` | 键名含 `password\|passwd\|pwd\|secret\|token\|api[_-]?key\|access[_-]?key`(允许 snake 前后缀,`(?i)`,分隔符只允许 `[_-]` **不允许空格**)+ `\s*[:=]\s*` + 引号字面量 ≥8 字符 | 值做占位排除:`${...}`、`{{...}}`、`<...>`、`xxx+`、`REPLACE_ME`/`CHANGEME`/`example*`/`dummy*` 等 |
| `env-secret-assignment` | `^\s*[A-Z][A-Z0-9_]*(PASSWORD\|SECRET\|TOKEN\|KEY\|APIKEY)[A-Z0-9_]*=[0-9A-Za-z_\-+/=.:]{8,}$` | `.env` 风格;键名含 `PUBLIC` 排除;值字符集排除引号/方括号(避免 `os.environ["..."]` 误报) |

防误报措施:赋值类要求值 ≥8 字符;带引号规则不匹配表达式右侧
(`password = os.environ[...]` 不命中);env 规则值字符集不含 `[]"` 干净夹具
专门埋近失案例作回归仲裁。

## 4. 要新建/修改的文件(逐个;全部为新建,无修改既有文件)

### 4.1 夹具:dirty 树(全部自造假值)

`scripts/tests/fixtures/secrets_scan_dirty/app_settings.py` — 预期 3 处命中:

```python
# Fixture: deliberately fake credential values for scanner tests only.
ALIYUN_KEY = "LTAI_REDACTED"        # → aliyun-access-key-id(L1)
MIRROR_AWS = "AKIAFAKEFAKEFAKEFAKE"        # → aws-access-key-id(AKIA+16 位)
database_password = "pQ9xW2mZ4vB7nT1c"     # → secret-assignment
```

`scripts/tests/fixtures/secrets_scan_dirty/service.env` — 预期 3 处命中:

```
GITHUB_TOKEN=ghp_FAKEREDACTED_SECRET   # → github-token + env-secret-assignment
STAGING_API_KEY=kQ8sW2xN4vL7zR5t               # → env-secret-assignment
```

`scripts/tests/fixtures/secrets_scan_dirty/deploy.yml` — 预期 1 处命中:

```yaml
integrations:
  api_key: "9f8e7d6c5b4a3211987654321abcdef0"   # → secret-assignment
```

`scripts/tests/fixtures/secrets_scan_dirty/fake_key.pem` — 预期 1 处命中:

```
-----BEGIN RSA PRIVATE KEY-----                 # → private-key-block
MIIBFAKEBASE64FAKEBASE64FAKEBASE64FAKEBASE64
-----END RSA PRIVATE KEY-----
```

dirty 树合计 **8** 处命中(测试按 (文件, 行号, 规则) 三元组全量钉死)。

### 4.2 夹具:clean 树(近失案例,零命中)

- `scripts/tests/fixtures/secrets_scan_clean/readme.md`:散文提及
  password/token/api keys,但无 `=`/`:` 赋值形态。
- `scripts/tests/fixtures/secrets_scan_clean/config_sample.py`:
  `DB_PASSWORD = os.environ["DB_PASSWORD"]`、`api_key = None`、
  `auth_token = ""`、`client_secret = "${VAULT_CLIENT_SECRET}"`、
  `password = "<enter-password-here>"` — 全部不得命中。
- `scripts/tests/fixtures/secrets_scan_clean/public.env`:
  `PUBLIC_KEY_FINGERPRINT=sha256:AAAA1111BBBB2222CCCC`(含 PUBLIC 排除)、
  `MAX_WORKERS=16`、`LOG_LEVEL=INFO` — 不得命中。
- `scripts/tests/fixtures/secrets_scan_clean/blob.bin`:含 NUL 字节且内嵌
  `LTAI` 形态文本的二进制文件(用 printf/python 生成,非纯文本写入)——
  验证二进制跳过逻辑,不得命中。

### 4.3 测试:`scripts/tests/test_check_secrets_static.py`

- 头部:`ROOT = Path(__file__).resolve().parents[2]`;
  `sys.path.insert(0, str(ROOT / "scripts"))`;fixture 目录用绝对路径,
  子进程 `[sys.executable, str(ROOT/'scripts/check_secrets_static.py'), ...]`
  → 与 cwd 无关。
- 用例(CLI 语义走 subprocess,规则语义走直接 import):
  1. `test_dirty_tree_detects_all_planted_secrets`:exit 1;8 个
     (文件, 行号, 规则) 三元组与 4.1 预期完全一致。
  2. `test_output_is_masked`:stdout 不含任何完整假值
     (`FAKEFAKEFAKEFAKE`、`pQ9xW2mZ4vB7nT1c`、`kQ8sW2xN4vL7zR5t` 等),
     且每条 HIT 行含 `preview=` 且以 `***` 结尾。
  3. `test_clean_tree_zero_findings`:exit 0,stdout 无 `HIT ` 行。
  4. `test_single_file_target`:`--paths <fake_key.pem>` → exit 1。
  5. `test_mixed_paths`:`--paths <clean_dir> <deploy.yml>` → exit 1。
  6. `test_missing_paths_argument_is_usage_error`:无参数 → exit 2,
     stderr 含 usage(argparse 天然 exit 2)。
  7. `test_nonexistent_path_is_usage_error`:`--paths /definitely/not/exist`
     → exit 2,stderr 提示不存在。
  8. `test_rules_positive_and_negative_samples`:import 模块,对 6 条规则
     逐条给正/反样例断言(正=dirty 假值,反=clean 近失值)。
- 运行方式(仓库根):`.venv/bin/python -m unittest scripts/tests/test_check_secrets_static.py -v`。

### 4.4 脚本:`scripts/check_secrets_static.py`

结构(纯 stdlib:`argparse/pathlib/os/re/sys`):

- `Rule = (rule_id, compiled_pattern, description)`;模块级 `RULES` 列表(§3)。
- `SKIP_DIRS = {".git", ".venv", "node_modules", "__pycache__", ".mypy_cache", ".pytest_cache"}`;
  `os.walk(followlinks=False)`,条目排序保证输出确定。
- 逐文件:路径不存在 → stderr `error: ...` 并 return 2;>5MB 跳过(stderr 提示);
  首 8KB 含 `\x00` 视为二进制跳过;`utf-8` + `errors="replace"` 解码;
  `PermissionError` → stderr 警告并跳过该文件(不影响退出码)。
- 输出(stdout):每命中一行
  `HIT <rule_id> <path>:<lineno> preview=<前6字符>***`;
  末尾汇总 `scanned_files=<n> findings=<n>`。
- `main(argv) -> int`:有命中 1,无命中 0,用法错误 2;
  `if __name__ == "__main__": raise SystemExit(main(sys.argv[1:]))`。
- docstring 注明已知限制:扫描本脚本自身源码可能因正则字面量自匹配(测试
  一律不扫 `scripts/` 自身)。

### 4.5 收尾动作(非代码文件)

- `git add scripts/check_secrets_static.py scripts/tests/test_check_secrets_static.py
  scripts/tests/fixtures/secrets_scan_dirty scripts/tests/fixtures/secrets_scan_clean`
  ——只 add,不 commit;`git status --short` 核对无越界新增。
- 写 `.s4/final.md`:改动清单、新增测试、验收命令及逐条退出码、未尽事项。

## 5. 测试设计(先红后绿)

- **红点**:先落盘 §4.1/§4.2 夹具 + §4.3 测试(脚本尚不存在)→
  全部用例失败(子进程 `No such file or directory` / import 失败),
  留存红色输出作证据。
- **绿点**:实现 §4.4 脚本 → 全部用例转绿;若个别正则误报/漏报,
  以夹具预期为仲裁微调正则(只调正则,不改夹具语义)。
- **验收命令(仓库根,逐条记退出码)**:
  1. `.venv/bin/python -m unittest scripts/tests/test_check_secrets_static.py -v` → 0
  2. `.venv/bin/python scripts/check_secrets_static.py --paths scripts/tests/fixtures/secrets_scan_dirty` → 1
  3. `.venv/bin/python scripts/check_secrets_static.py --paths scripts/tests/fixtures/secrets_scan_clean` → 0
  4. `.venv/bin/python scripts/check_secrets_static.py` → 2
  5. `git status --short` → 仅允许路径下新增(A)且 `.s4/` 未跟踪

## 6. 风险与顺序

风险与对策:

1. **误报/漏报平衡**:赋值类规则最易误报 → 近失案例全部固化进 clean 夹具
   (env 引用、None/空串/占位值、散文、PUBLIC 键、值字符集排除),任何回归
   立刻红。
2. **自匹配**:脚本源码含正则字面量,扫自身可能命中 → 测试范围仅限夹具,
   不扫 `scripts/`;docstring 记录该限制。
3. **unittest 发现方式**:`scripts/tests/` 无 `__init__.py` → 采用
   test_local_pipeline.py 的 `sys.path.insert` 平铺 import + 仓库根路径式
   调用(既有模式,已验证可行),不新增 `__init__.py`(会越界)。
4. **假值纪律**:形状类假值用 `FAKE` 填充(LTAI…/AKIA…/ghp_…),赋值类用
   随机模样字符串;pem 主体为伪造 base64 文本;绝不使用任何真实凭证。
5. **边界纪律**:新增文件仅限三类允许路径;`git add` 仅这些;不 commit、
   不联网、不装依赖;不触碰 docs/design、packages/fleet_control、reports、
   登记表。
6. **退出码 2 语义**:argparse 缺参天然 exit 2;路径不存在显式 return 2,
   两者统一为「用法错误」。

执行顺序:夹具 → 测试(红,留存证据)→ 脚本实现(绿)→ CLI 三态手验
→ `git add` + `git status` 核对 → `.s4/final.md`。
