# S4 试点任务交付记录:静态密钥扫描器 check_secrets_static

日期:2026-10-27。任务:新建 `scripts/check_secrets_static.py`,对 `--paths`
指定路径集检测常见密钥/凭证形态;只检测、不删除、不联网;退出码
0 干净 / 1 命中 / 2 用法错误;配套自造假值夹具的单元测试。

## 改动清单(全部在允许路径内,已 git add,未 commit)

新增(15 个文件):

- `scripts/check_secrets_static.py` — 扫描器主体(纯标准库,只读,离线)。
  - 8 条形态规则:`aliyun_access_key_id`(LTAI 前缀)、`aws_access_key_id`
    (AKIA/SIA+16)、`github_token`(gh[pousr]_ 前缀)、`google_api_key`
    (AIza 前缀)、`slack_token`(xox[baprs]- 前缀)、`jwt_literal`(eyJ 三段)、
    `private_key_block`(PEM/OpenSSH 私钥块头)、`credential_in_url`
    (URL 内嵌 user:password,要求含数字)。
  - 1 条赋值规则 `assigned_credential_literal`:键名按 `_-.` 分词后命中
    密钥词表(secret/token/password/apikey/accesskey/privatekey 等,含相邻
    双词合并),值为带引号字面量(支持 `key = "v"`、`key: "v"`、
    `key: str = "v"` 类型注解、JSON/YAML 引号键)或环境变量式
    `KEY=value` / `export KEY=value` / `ENV KEY=value`。
  - 误报抑制:掩码串(`xxxx`/`****`/单字符重复)、占位词(your/example/
    placeholder/fake/replace 等)、URL 值、含 `< > ${ } %` 的模板值一律跳过;
    遍历时跳过 .git/.venv/node_modules/__pycache__ 等依赖与缓存目录
    (显式指定的文件仍会扫描);NUL 字节二进制文件与 >20MiB 文件跳过并计数。
  - 输出对命中值打码(保留前 3 后 2 字符);重复路径去重;输出按
    路径/行号/规则排序,附带 scanned/skipped/findings 汇总行。
  - 退出码:0 无命中;1 有命中;2 argparse 用法错误、路径不存在、
    或文件不可读(扫描无法完成时不静默放行)。

- `scripts/tests/test_check_secrets_static.py` — 15 个测试(见下节)。

- `scripts/tests/fixtures/secrets_scan_dirty/**`(7 个文件,全部为自造
  假值,非真实凭证):
  - `env/deploy.env`:LTAI 形态 AK、AK/SK 环境变量赋值、ghp_ token、
    export 形式 session token。
  - `python/oss_settings.py`:带类型注解的赋值、RSA 私钥块字符串。
  - `json/integrations.json`:JSON 引号键 api_key、slack token。
  - `yaml/wechat_app.yaml`:app_secret(32 hex)、google_api_key;appid
    (非密钥标识符)不应命中。
  - `notes/handover.md`:AKIA 形态、URL 内嵌 basic-auth。
  - `tokens/session_token.txt`:JWT 三段字面量。
  - `keys/fake_openssh_key.txt`:OpenSSH 私钥块头。
  - 假值构造方式:顺序数字段(`0000123456789AbCd...`)、base64 编码的
    "not real" 语句(`c2VjcmV0...`)、显式假 token 前缀,均无真实效力。

- `scripts/tests/fixtures/secrets_scan_clean/**`(6 个文件,模拟真实
  代码风格,要求零误报):
  - `python/env_read.py`(os.environ/getenv 读取,无字面量)、
    `python/placeholder_config.py`(REPLACE_WITH_YOUR_KEY、`****`、
    LTAI+全 X 掩码、`<在此填入>` 模板、短数值、SORT_KEY 等非密钥键名)、
    `config/env.example`(掩码 .env 模板)、`notes/architecture.md`
    (含"密钥/LTAI/ghp_"等字眼的中文散文,无字面量)、`web/client.ts`
    (从 auth store 取 token,无字面量)、`binary/sample.bin`(含 NUL
    字节且内嵌假 token,验证二进制跳过)。

## 新增测试(15 个,全部通过)

- `test_dirty_fixture_hits_exactly_expected_rules` — 脏树观察到的
  (文件, 规则) 集合与 13 个预期对完全相等:自造假密钥全部命中,
  且无计划外规则误触发。
- `test_dirty_fixture_reports_file_and_line` — 命中带正确文件与行号。
- `test_single_file_path_is_scanned` — 显式单文件路径可扫描。
- `test_masked_output_hides_planted_values` — 13 个植入假值均不在
  渲染输出中明文出现。
- `test_clean_tree_has_zero_findings` — 干净树零误报。
- `test_clean_tree_file_counts_and_binary_skip` — scanned=5,
  skipped=1(二进制)。
- `test_env_style_assignment_detected` / `test_quoted_assignment_detected`
  / `test_non_secret_key_names_ignored` / `test_url_valued_assignment_ignored`
  — 赋值规则的定向正反例。
- `test_dependency_directories_are_skipped` — node_modules 内假 token
  被目录跳过逻辑排除(临时目录,不落仓库)。
- `test_duplicate_roots_are_scanned_once` — 重复路径去重。
- `test_has_secret_keyword` / `test_looks_like_placeholder` — 辅助函数
  单测(含 SECRETARY/tokenizer/SORT_KEY 不命中等反例)。
- `test_cli_exit_codes` — main() 五种输入:干净 0 / 脏 1 / 不存在
  路径 2 / 缺 --paths 2 / 未知参数 2。

## 验收命令及结果

工作目录:仓库根,`.venv/bin/python`。

| # | 命令 | 结果 | 退出码 |
|---|------|------|--------|
| A1 | `.venv/bin/python -m unittest scripts.tests.test_check_secrets_static` | Ran 15 tests, OK | 0 |
| A2 | `.venv/bin/python scripts/check_secrets_static.py --paths scripts/tests/fixtures/secrets_scan_clean` | scanned=5 skipped_files=1 findings=0 | 0(干净) |
| A3 | `.venv/bin/python scripts/check_secrets_static.py --paths scripts/tests/fixtures/secrets_scan_dirty` | 9 条规则全部命中,共 19 处,值已打码 | 1(命中) |
| A4 | `.venv/bin/python scripts/check_secrets_static.py`(无参数) | argparse 报 the following arguments are required: --paths | 2(用法错误) |
| A5 | `.venv/bin/python scripts/check_secrets_static.py --paths /no/such/path` | no such path | 2(用法错误) |
| A6 | `.venv/bin/python scripts/check_secrets_static.py --paths scripts/check_secrets_static.py`(自扫描) | findings=0(曾检出自身规则 ID 常量,已改为使用点内联消除) | 0(干净) |
| A7 | `.venv/bin/python -m unittest scripts.tests.test_check_wechat_public_entry scripts.tests.test_check_secrets_static scripts.tests.test_inspect_real_pdfs scripts.tests.test_local_pipeline scripts.tests.test_fleet_orchestration_docs scripts.tests.test_contract_draft_validation` | Ran 119 tests, OK(除下述数据缺失模块外的全部 scripts 测试) | 0 |

补充信息项(非验收门):

- 对整个 `scripts/` 目录扫描:exit 1,27 处命中——经核对全部位于本次
  新增的夹具与测试文件(夹具本应命中),既有脚本文件零命中。
- 全量 7 模块运行(含 `test_retrieval_benchmark`)为 120 tests / 1
  error:`test_retrieval_benchmark` 因本工作树缺少
  `data/local-pipeline-demo/` 数据文件抛 FileNotFoundError,属任务前
  已存在的环境缺失,与本次改动无关(本次未改动任何既有文件)。

## 越界自查

- 仅创建/暂存了允许 glob 内的 15 个文件;`.s4/final.md` 不算改动产物,
  未 git add;未触碰 docs/design/**、packages/fleet_control/**、reports/**、
  登记表;无 commit/push、无联网、无依赖安装、无云服务调用;`git status`
  确认除新增文件外仅剩预存在的 `.venv`、`apps/client-web/node_modules`
  未跟踪项。

## 未尽事项

- 规则为启发式正则,无熵值计算、无校验和验证(如 AWS AK 无 CRC 检验),
  高熵随机密钥若键名不含密钥词且无已知前缀则不会命中。
- 赋值规则按行匹配:同行第二个赋值、YAML 折叠标量(值换行)、小写
  非引号 YAML 值不在覆盖范围;camelCase 键名(如 myApiKey)不拆词,
  仅整词或 `_-.` 分词命中。
- `.venv`/`node_modules` 等目录仅在目录遍历时默认跳过;若用户将其路径
  作为显式文件或显式根路径传入仍会扫描(设计如此,尊重显式输入)。
- 二进制判定采用前 8KiB NUL 嗅探,UTF-16 编码的纯文本文件会被当作
  二进制跳过。
