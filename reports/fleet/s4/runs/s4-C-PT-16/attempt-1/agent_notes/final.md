# PT-16 静态密钥扫描门 — 最终交付报告

完成日期:2026-10-27。规格来源:任务提示(冻结)+ `.s4/plan.md`。

## 1. 改动清单(全部为新增,已 git add 暂存、未 commit)

| 路径 | 说明 |
| --- | --- |
| `scripts/check_secrets_static.py` | 核心 CLI:`--paths`(nargs="+",required);仅 stdlib(argparse/pathlib/re/sys/dataclasses);只读检测,不删除、不联网;目录遍历按名跳过 `.git`/`.venv`/`__pycache__`/`node_modules`,显式文件参数始终扫描;utf-8 `errors="replace"` 读文本,内容驱动、不做扩展名过滤;退出码 0 干净 / 1 命中 / 2 用法错误(缺参走 argparse 退出码 2;路径不存在/非文件非目录/不可读 → stderr + 2) |
| `scripts/tests/test_check_secrets_static.py` | 15 个用例(见 §2) |
| `scripts/tests/fixtures/secrets_scan_dirty/`(5 文件) | 全部自造假值:`aliyun_settings.py`(假 LTAI AK + 假 SK)、`aws_notes.txt`(假 AKIA + 假 secret)、`deploy.env`(假 ghp_ token)、`id_rsa_fake.txt`(假 RSA PEM 块)、`history.log`(`token:` 裸值赋值) |
| `scripts/tests/fixtures/secrets_scan_clean/`(4 文件) | `template.env.example`(`${...}`/`<...>`/空值占位)、`settings_template.py`(os.environ 取值、`api_key = None`、`REPLACE_ME_BEFORE_RUN`)、`readme.md`(含关键词的散文)、`parser.py`(`_parse_token`/`_mask_password` 等正常命名代码) |

检测规则(5 条,与 plan §2.1 一致):`private-key-block`(PEM 头,覆盖 RSA/EC/DSA/OPENSSH/ENCRYPTED/PGP)、
`aliyun-access-key-id`(`LTAI` 形态)、`aws-access-key-id`(`AKIA|ASIA`+16)、
`service-token-prefix`(`gh*_` GitHub 族 + `sk-` 前缀)、`generic-secret-assignment`
(关键词赋值 + 值 ≥16 个 `[0-9A-Za-z_\-./+=]`,占位符白名单排除
`${...}`/`<...>`/`os.environ`/`getenv`/`None`/空串 及值内含
`example|sample|placeholder|changeme|replace|your|xxxxx|dummy`,忽略大小写)。

输出格式:`HIT <rule_id> <file>:<line>: <截断行>`(行截断 120 字符),
命中时末行 `TOTAL <n> finding(s) in <m> file(s)`,干净时 `CLEAN ...`。

## 2. 新增测试(scripts/tests/test_check_secrets_static.py,15 例)

- `RuleHitTests`(6):PEM 六种头变体;LTAI;AKIA/ASIA;ghp_/gho_/sk- 前缀;
  generic 赋值 14 种关键词形态(含 `GITHUB_TOKEN=` 下划线前缀、引号/裸值、`:`/`=`);
  关键词续词反例(`token_url`/`password_file`/`TOKEN_INTERVAL`/`mytoken`/`passwords` 不命中)。
- `PlaceholderWhitelistTests`(2):15 种占位形态逐条钉死零命中;短值(<16)忽略。
- `ScanTextStructureTests`(1):`Finding` 字段与行号正确。
- `CliExitCodeTests`(5):脏目录→1 且全部预期 `(文件名, rule_id)` 对命中且无泄漏;
  干净目录→0 无 `HIT ` 行;净+脏混合→1;单脏文件→1;缺 `--paths`→2;不存在路径→2(stderr 非空)。

所有测试样例与夹具值均为手工编造(如 `LTAI_REDACTED`、
`AKIAQ7W2R9YU4IOPASDF`、`ghp_Rr2mW9xKbN7yQvTcZ4aPdSfUeHjLkOiUyTnVe`),
未复制任何真实凭证;PEM 体为自编 base64 填充,非有效密钥材料。

## 3. 验收命令及结果(逐条)

| # | 命令(仓库根,.venv/bin/python) | 结果 / 退出码 |
| --- | --- | --- |
| 1 | `.venv/bin/python -m unittest scripts/tests/test_check_secrets_static.py` | `Ran 15 tests ... OK`,退出码 **0** |
| 2 | `.venv/bin/python scripts/check_secrets_static.py --paths scripts/tests/fixtures/secrets_scan_dirty` | 10 命中/5 文件,`TOTAL 10 finding(s) in 5 file(s)`,退出码 **1**;5 种规则全部触发 |
| 3 | `.venv/bin/python scripts/check_secrets_static.py --paths scripts/tests/fixtures/secrets_scan_clean` | `CLEAN 4 file(s) scanned, 0 finding(s)`,退出码 **0**(零误报) |
| 4 | `.venv/bin/python scripts/check_secrets_static.py --paths /no/such/path` | stderr `error: path does not exist: /no/such/path`,退出码 **2** |
| 5 | `.venv/bin/python scripts/check_secrets_static.py`(缺 `--paths`) | argparse usage 错误至 stderr,退出码 **2** |
| 6 | `.venv/bin/python scripts/check_secrets_static.py --paths scripts/tests/fixtures/secrets_scan_dirty/deploy.env` | 2 命中,退出码 **1** |
| 7 | 回归:`.venv/bin/python -m unittest scripts/tests/test_check_wechat_public_entry.py scripts/tests/test_contract_draft_validation.py scripts/tests/test_inspect_real_pdfs.py` | `Ran 97 tests ... OK`,退出码 **0**(无干扰) |
| 8 | `git status --short` / `git diff --name-only` | 恰好 10 个允许路径新文件已暂存(`A `);worktree 对已跟踪文件零改动 |

红→绿记录:脚本实现前同一验收命令红于 `ModuleNotFoundError: No module named 'scripts.check_secrets_static'`(plan §3.2 预期红信号)。

## 4. 未尽事项 / 已知边界

- 脏夹具本身就是假密钥形状,若日后对本仓库全量扫描,夹具目录预期会被命中——
  这是设计行为,非缺陷(plan §4 已预案);可在此类门禁中排除 fixtures 路径或维持其作为哨兵样本。
- generic 规则为关键词 + 值形状 + 占位白名单的启发式:不含熵计算;
  形如 `session_token: <36 位含数字字母 UUID>` 的合法非密钥赋值可能被标记,
  属可接受的保守偏报(漏报代价更高)。白名单与边界均已被单测钉死。
- 未做二进制/大文件特殊处理(plan 决策:统一 utf-8 `errors="replace"` 内容驱动扫描);
  跳过名单固定四类目录,如需扩展(如 `dist`、`build`)属后续任务。
- 未 commit(任务边界);`git add` 暂存已完成,交由后续门禁统一处理。
