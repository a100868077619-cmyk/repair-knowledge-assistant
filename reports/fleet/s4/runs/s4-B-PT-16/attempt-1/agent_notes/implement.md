# 实施记录:scripts/check_secrets_static.py(静态密钥检测)

> 【实现阶段】智能体产出。按 `.s4/plan.md` 执行,未偏离冻结规格。

## 执行顺序(先红后绿)

1. 夹具:dirty 树 4 文件 + clean 树 4 文件(全部自造假值)。
2. 测试:`scripts/tests/test_check_secrets_static.py`(8 用例)。
3. 红点证据:脚本未存在时
   `ModuleNotFoundError: No module named 'check_secrets_static'`,
   `Ran 1 test ... FAILED (errors=1)`,unittest 退出码 **1**。
4. 实现 `scripts/check_secrets_static.py`(纯 stdlib:argparse/os/re/sys/pathlib)。
5. 绿点:8/8 通过。
6. CLI 三态手验 + `git add`(只 add 不 commit)+ 边界核对。

## 检测规则(6 条,与计划 §3 一致)

| rule_id | 说明 |
| --- | --- |
| `aliyun-access-key-id` | `\bLTAI[0-9A-Za-z]{12,}\b` |
| `aws-access-key-id` | `\b(?:AKIA\|ASIA)[0-9A-Z]{16}\b` |
| `github-token` | `\b(?:gh[pousr]_\|github_pat_)[0-9A-Za-z_]{16,}\b` |
| `private-key-block` | `-----BEGIN [A-Z0-9 ]*PRIVATE KEY( BLOCK)?-----` |
| `secret-assignment` | 键名含 password/passwd/pwd/secret/token/api[_-]?key/access[_-]?key + `[:=]` + 引号字面量 ≥8 字符;`${...}`/`{{...}}`/`<...>`/x{3,}/REPLACE_ME/CHANGEME/example*/dummy*/your-* 等占位值排除 |
| `env-secret-assignment` | `.env` 风格行首大写键含 PASSWORD/SECRET/TOKEN/KEY/APIKEY + `=` + 无引号值 ≥8(值字符集排除引号/方括号);键含 PUBLIC 排除 |

防误报近失案例(env 引用、None/空串/占位值、散文、PUBLIC 键、二进制跳过)
全部固化进 clean 夹具作回归仲裁。

## 验收命令及结果(仓库根;逐条退出码)

| # | 命令 | 退出码 | 结论 |
| --- | --- | --- | --- |
| 1 | `.venv/bin/python -m unittest scripts/tests/test_check_secrets_static.py -v` | **0** | 8/8 OK(CLI 7 例 + 规则正反例 1 例) |
| 2 | `.venv/bin/python scripts/check_secrets_static.py --paths scripts/tests/fixtures/secrets_scan_dirty` | **1** | 恰好 8 命中,(文件,行号,规则) 三元组与计划钉死预期完全一致;`scanned_files=4 findings=8` |
| 3 | `.venv/bin/python scripts/check_secrets_static.py --paths scripts/tests/fixtures/secrets_scan_clean` | **0** | `findings=0`(blob.bin 被二进制跳过,stderr 提示) |
| 4 | `.venv/bin/python scripts/check_secrets_static.py`(无参数) | **2** | argparse 输出 usage + `error: the following arguments are required: --paths` |
| 5 | `.venv/bin/python scripts/check_secrets_static.py --paths /definitely/not/exist` | **2** | stderr `error: path does not exist: /definitely/not/exist` |
| 6 | `git status --short` / `git diff --cached --name-only` | **0** | 暂存区恰好 10 个允许路径文件(见下),无越界改动 |

### 命令 2 原始输出(证据,preview 已脱敏)

```
HIT aliyun-access-key-id scripts/tests/fixtures/secrets_scan_dirty/app_settings.py:2 preview=LTAIFA***
HIT aws-access-key-id scripts/tests/fixtures/secrets_scan_dirty/app_settings.py:3 preview=AKIAFA***
HIT secret-assignment scripts/tests/fixtures/secrets_scan_dirty/app_settings.py:4 preview=pQ9xW2***
HIT secret-assignment scripts/tests/fixtures/secrets_scan_dirty/deploy.yml:3 preview=9f8e7d***
HIT private-key-block scripts/tests/fixtures/secrets_scan_dirty/fake_key.pem:1 preview=-----B***
HIT github-token scripts/tests/fixtures/secrets_scan_dirty/service.env:2 preview=ghp_FA***
HIT env-secret-assignment scripts/tests/fixtures/secrets_scan_dirty/service.env:2 preview=ghp_FA***
HIT env-secret-assignment scripts/tests/fixtures/secrets_scan_dirty/service.env:3 preview=kQ8sW2***
scanned_files=4 findings=8
```

## 测试用例清单(8 个)

- `test_dirty_tree_detects_all_planted_secrets`:exit 1;8 个 (文件,行号,规则) 三元组全量钉死。
- `test_output_is_masked`:stdout/stderr 均不含任何完整假值;每条 HIT 行含 `preview=` 且以 `***` 结尾。
- `test_clean_tree_zero_findings`:exit 0,无 HIT 行,`findings=0`。
- `test_single_file_target`:单文件 `--paths` → exit 1。
- `test_mixed_paths`:clean 目录 + dirty 单文件 → exit 1,命中恰为 deploy.yml 那 1 条。
- `test_missing_paths_argument_is_usage_error`:无参数 → exit 2,stderr 含 usage。
- `test_nonexistent_path_is_usage_error`:不存在路径 → exit 2,stderr 含 does not exist。
- `test_rules_positive_and_negative_samples`:import `scan_line`,对 6 条规则逐条正/反样例断言。

## 暂存清单(git add,未 commit)

- `scripts/check_secrets_static.py`(新增,实现)
- `scripts/tests/test_check_secrets_static.py`(新增,测试)
- `scripts/tests/fixtures/secrets_scan_dirty/{app_settings.py,service.env,deploy.yml,fake_key.pem}`
- `scripts/tests/fixtures/secrets_scan_clean/{readme.md,config_sample.py,public.env,blob.bin}`

## 已知限制(已写入脚本 docstring)

- 扫描 `scripts/` 自身可能因正则字面量自匹配(测试只扫夹具)。
- 赋值规则匹配关键词子串(`tokenizer` 视同 `token`);JSON 引号键
  (`"api_key": "..."`)不匹配(规则要求 `:`/`=` 前为非引号键)。

## 未尽事项

无阻塞项。可选后续(超出本任务边界,未做):CI/pre-commit 挂接、
`.env.example` 占位值的 env 规则白名单。
