# PT-16 静态密钥扫描门 — 实施计划（规划阶段产物）

规划日期：2026-10-27。本文件为只读勘察后的实施计划，交由实施阶段执行。
规格冻结来源：任务提示 + `docs/design/fleet-pilot-tasklist-draft-v0.1.md` PT-16 段（只读核对，二者一致）。

## 1. 任务理解

新建一个纯本地、纯检测的静态密钥扫描 CLI：

- 入口 `scripts/check_secrets_static.py`，参数 `--paths`（一个或多个文件/目录）。
- 检测常见密钥/凭证模式：AK/SK 形态（阿里云 LTAI…、AWS AKIA/ASIA…、服务前缀 token）、
  token/secret 赋值语句、PEM 私钥块。
- 只读扫描：不删除、不修改、不联网（仅 stdlib：argparse/pathlib/re/sys）。
- 退出码语义：`0` 干净 / `1` 命中 / `2` 用法错误（缺 `--paths`、路径不存在等）。
- 测试与夹具全部自造假值，绝不复制真实凭证；假密钥必须全部命中，干净树零误报。
- 验收命令：`.venv/bin/python -m unittest scripts/tests/test_check_secrets_static.py` 全绿。

已核实的仓库事实（约束计划）：

- Python：`.venv/bin/python` = 3.14.4；测试从仓库根运行。
- `scripts/`、`scripts/tests/` 无 `__init__.py`（命名空间包），现有测试以
  `from scripts.check_xxx import ...` 导入（参照 `scripts/tests/test_check_wechat_public_entry.py`）。
- `scripts/tests/fixtures/` 目前不存在，需新建。
- 脚本风格参照 `scripts/check_wechat_public_entry.py`：`from __future__ import annotations`、
  现代类型注解、`main()` 收尾 `raise SystemExit(code)`。
- `.s4/` 已存在（`materialized.json`），只新增 plan.md/final.md，不动其余内容。

## 2. 新建/修改文件（逐个）

只允许以下路径，全部为新增，无对既有文件的修改：

### 2.1 `scripts/check_secrets_static.py`（新，核心脚本）

结构：

- 模块级 `Rule`（id、描述、编译后的正则）与 `RULES` 元组；`Finding`（rule_id、path、line_no、
  匹配行摘要）。
- `iter_files(roots)`:遍历每个 `--paths` 条目；目录递归（`Path.rglob`），按名跳过
  `.git`、`.venv`、`__pycache__`、`node_modules` 四类目录（在 `--help` 注明）；文件条目直接纳入。
- `scan_text(path, text) -> list[Finding]`:逐行匹配全部规则；PEM 块规则按行命中即可
  （BEGIN 行即视为命中，报告行号）。
- `run(paths) -> int`:汇总扫描，stdout 打印 `HIT <rule_id> <file>:<line>: <行内容截断>`、
  末尾 `TOTAL <n> finding(s) in <m> file(s)`；干净时打印 `CLEAN ...`；返回 0/1。
- `main(argv=None) -> int`:argparse `--paths`（nargs="+", required）。
  路径不存在/不是文件也非目录 → stderr 提示 + 返回 2。argparse 自身对缺参/坏参退出码即 2，
  与规格一致。
- `if __name__ == "__main__": raise SystemExit(main())`。

检测规则（初版，实施时可用测试钉死）：

1. `private-key-block`: `-----BEGIN [A-Z0-9 ]*PRIVATE KEY( BLOCK)?-----`
   （覆盖 RSA/EC/DSA/OPENSSH/PGP/ENCRYPTED）。
2. `aliyun-access-key-id`: `\bLTAI[0-9A-Za-z]{12,24}\b`。
3. `aws-access-key-id`: `\b(?:AKIA|ASIA)[0-9A-Z]{16}\b`。
4. `service-token-prefix`: `\bgh[pousr]_[0-9A-Za-z]{36,255}\b`（GitHub token 族），
   以及 `\bsk-[0-9A-Za-z]{32,}\b`（sk- 前缀服务 key）。
5. `generic-secret-assignment`: 键名
   `(?:api[_-]?key|access[_-]?key(?:[_-]?(?:id|secret))?|secret[_-]?(?:access)?[_-]?key|password|passwd|pwd|token|auth[_-]?token|access[_-]?token|client[_-]?secret)`
   + `\s*[:=]\s*` + 引号或裸值，值 ≥16 个 `[0-9A-Za-z_\-./+=]` 字符；
   占位符白名单排除：`${...}`、`<...>`、`os.environ`/`getenv` 引用、`None`、空串，
   以及值内含（忽略大小写）`example|sample|placeholder|changeme|replace|your|xxxxx|dummy`
   的字符串。白名单在单测中逐条钉死，防回归。

### 2.2 `scripts/tests/fixtures/secrets_scan_dirty/**`（新，脏夹具，全部自造假值）

- `aliyun_settings.py`:假 `LTAI` AK 赋值 + 假 SK `access_key_secret = "f4k3…"`
  （值用随机感字符，避开白名单词）。
- `aws_notes.txt`:假 `AKIA` + 16 位 [0-9A-Z]，以及 secret 赋值。
- `deploy.env`:`GITHUB_TOKEN=ghp_` + 36 位假字母数字。
- `id_rsa_fake.txt`:完整假 PEM 块（BEGIN RSA PRIVATE KEY + 自编 base64 体 + END）。
- `history.log`:`token: <32+ 位假值>` 形态（裸值赋值路径）。

每个假值均为手工编造、形状合规；文件内可加注释 `# fake value for scanner test`。

### 2.3 `scripts/tests/fixtures/secrets_scan_clean/**`（新，干净夹具，必须零命中）

- `template.env.example`:`KEY=${ENV_NAME}`、`SECRET=<fill-from-vault>`、空值。
- `settings_template.py`:`os.environ[...]` 取值、`api_key = None`、
  `secret_key = "REPLACE_ME_BEFORE_RUN"`（白名单词 replace）。
- `readme.md`:含 "access key/token/secret" 字样的普通散文（无赋值值）。
- `parser.py`:含 `def _parse_token(...)` 等关键词命名正常代码，无凭证值。

### 2.4 `scripts/tests/test_check_secrets_static.py`（新，测试）

unittest，两层：

- 单元层（import `scripts.check_secrets_static`）：对每条规则用内联假串验证命中；
  对白名单占位符逐个验证不命中；`scan_text` 返回结构正确。
- CLI 层（`subprocess.run([sys.executable, 脚本, ...])`，验证退出码语义）：
  脏目录 → 1 且 stdout 含全部预期 `(文件名, rule_id)` 对；干净目录 → 0 且无 `HIT ` 行；
  脏+净混合 → 1；单文件入参 → 1；不存在的路径 → 2 且 stderr 非空；缺 `--paths` → 2。

## 3. 测试设计（先红后绿）

红点（实施顺序上先写测试再写脚本）：

1. 先建 2.2/2.3 夹具与 2.4 测试文件。
2. 运行 `.venv/bin/python -m unittest scripts/tests/test_check_secrets_static.py`
   → 必红：单元层 `ImportError: scripts.check_secrets_static`（主红信号；
   注意 subprocess 层此时也可能因脚本不存在返回 2，不可作为红信号，红信号以 ImportError 为准）。
3. 再实现 2.1 脚本 → 复跑同命令 → 全绿。
4. 退出码矩阵手动验收（结果记入 final.md）：
   - 脏目录 → exit 1；干净目录 → exit 0；
   - `--paths /nonexistent/...` → exit 2；无 `--paths` → exit 2。

## 4. 风险与顺序

风险：

- **规则宽严失衡**（主要风险）：generic-assignment 过宽 → 对仓库散文/模板误报；
  过窄 → 漏 planted 假值。缓解：严格值形状 + 明确白名单；白名单与命中均由单测钉死；
  夹具双向覆盖。
- **巧合退出码**：脚本缺失时 python 解释器也返回 2，与用法错误同码——红阶段以
  ImportError 为准，不误读。
- **脏夹具未来被仓库级扫描命中**：预期行为（夹具内就是假密钥形状），非缺陷，
  在 final.md 说明。
- **二进制/大文件**：以 utf-8 `errors="replace"` 读文本，按名跳过重目录；
  不做扩展名过滤（内容驱动）。
- **越界与纪律**：只动三个允许路径；新文件 `git add`（只暂存不 commit）；
  不碰 docs/design/**、packages/fleet_control/**、reports/**、登记表；不联网、不装依赖。

实施顺序：

1. 建夹具（脏 → 净）。
2. 写测试文件。
3. 跑红（确认 ImportError）。
4. 写 `scripts/check_secrets_static.py`。
5. 跑绿；退出码矩阵手动验收并记录退出码。
6. `git add` 三个允许路径下的新文件。
7. 写 `.s4/final.md`（改动清单、测试、验收命令与退出码、未尽事项）。
