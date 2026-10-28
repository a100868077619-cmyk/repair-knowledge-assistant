# final:scripts/check_secrets_static.py 静态密钥检测试点

> 【实现阶段】智能体产出,依据 `.s4/plan.md`(冻结规格)完成。
> 全程:未 commit / 未 push / 未联网 / 未装依赖 / 未触发云服务。

## 1. 改动清单(全部为新增;只改允许路径)

| 文件 | 类型 | 说明 |
| --- | --- | --- |
| `scripts/check_secrets_static.py` | 新增 | 静态密钥/凭证模式扫描器(纯 stdlib,只检测不删除不联网) |
| `scripts/tests/test_check_secrets_static.py` | 新增 | unittest 测试,8 用例(CLI 语义走子进程,规则语义走 import) |
| `scripts/tests/fixtures/secrets_scan_dirty/app_settings.py` | 新增 | 假 AK/SK + 引号赋值(3 命中) |
| `scripts/tests/fixtures/secrets_scan_dirty/service.env` | 新增 | 假 ghp_ token + .env 赋值(3 命中) |
| `scripts/tests/fixtures/secrets_scan_dirty/deploy.yml` | 新增 | yml api_key 引号赋值(1 命中) |
| `scripts/tests/fixtures/secrets_scan_dirty/fake_key.pem` | 新增 | 假 RSA 私钥块(1 命中) |
| `scripts/tests/fixtures/secrets_scan_clean/readme.md` | 新增 | 散文提及关键词,零命中 |
| `scripts/tests/fixtures/secrets_scan_clean/config_sample.py` | 新增 | env 引用/None/空串/占位值近失,零命中 |
| `scripts/tests/fixtures/secrets_scan_clean/public.env` | 新增 | PUBLIC 键/短值近失,零命中 |
| `scripts/tests/fixtures/secrets_scan_clean/blob.bin` | 新增 | 含 NUL + 内嵌假 LTAI 文本的二进制,验证跳过,零命中 |

以上 10 个文件均已 `git add`(只 add 不 commit)。
夹具样例全部为自造假值(`LTAIFAKE…`/`AKIAFAKE…`/`ghp_FAKE…`/伪造 base64 pem),
未复制任何真实凭证。

## 2. 新增/修改的测试

仅新增 `scripts/tests/test_check_secrets_static.py`,未修改任何既有测试:

1. `test_dirty_tree_detects_all_planted_secrets` — dirty 树 exit 1,8 个
   (文件,行号,规则)三元组全量钉死,`scanned_files=4 findings=8`。
2. `test_output_is_masked` — 输出脱敏:stdout/stderr 不含任何完整假值,
   每条 HIT 行含 `preview=` 且以 `***` 结尾。
3. `test_clean_tree_zero_findings` — clean 树 exit 0,无 HIT 行。
4. `test_single_file_target` — `--paths <fake_key.pem>` → exit 1。
5. `test_mixed_paths` — clean 目录 + dirty 单文件 → exit 1,命中恰 1 条。
6. `test_missing_paths_argument_is_usage_error` — 无参数 → exit 2,stderr 含 usage。
7. `test_nonexistent_path_is_usage_error` — 不存在路径 → exit 2。
8. `test_rules_positive_and_negative_samples` — import `scan_line`,
   6 条规则逐条正/反样例断言。

先红后绿:脚本未存在时 unittest `FAILED (errors=1)`
(`ModuleNotFoundError: No module named 'check_secrets_static'`,退出码 1);
实现后 8/8 通过。

## 3. 验收命令及结果(仓库根,逐条退出码)

| # | 命令 | 退出码 | 结论 |
| --- | --- | --- | --- |
| 1 | `.venv/bin/python -m unittest scripts/tests/test_check_secrets_static.py -v` | **0** | `Ran 8 tests ... OK` |
| 2 | `.venv/bin/python scripts/check_secrets_static.py --paths scripts/tests/fixtures/secrets_scan_dirty` | **1** | 恰 8 命中,三元组与夹具预期完全一致,`scanned_files=4 findings=8` |
| 3 | `.venv/bin/python scripts/check_secrets_static.py --paths scripts/tests/fixtures/secrets_scan_clean` | **0** | `findings=0`(blob.bin 二进制跳过,stderr 有 note) |
| 4 | `.venv/bin/python scripts/check_secrets_static.py` | **2** | argparse usage + 缺 `--paths` 报错 |
| 5 | `.venv/bin/python scripts/check_secrets_static.py --paths /definitely/not/exist` | **2** | `error: path does not exist: /definitely/not/exist` |
| 6 | `git status --short` + `git diff --cached --name-only` | **0** | 暂存区恰为上表 10 个允许路径文件;无越界改动 |

命令 2 的 HIT 输出(preview 脱敏,证据):

```
HIT aliyun-access-key-id .../secrets_scan_dirty/app_settings.py:2 preview=LTAIFA***
HIT aws-access-key-id     .../secrets_scan_dirty/app_settings.py:3 preview=AKIAFA***
HIT secret-assignment     .../secrets_scan_dirty/app_settings.py:4 preview=pQ9xW2***
HIT secret-assignment     .../secrets_scan_dirty/deploy.yml:3        preview=9f8e7d***
HIT private-key-block     .../secrets_scan_dirty/fake_key.pem:1      preview=-----B***
HIT github-token          .../secrets_scan_dirty/service.env:2       preview=ghp_FA***
HIT env-secret-assignment .../secrets_scan_dirty/service.env:2       preview=ghp_FA***
HIT env-secret-assignment .../secrets_scan_dirty/service.env:3       preview=kQ8sW2***
scanned_files=4 findings=8
```

退出码语义(冻结规格)全部满足:0 干净 / 1 命中 / 2 用法错误。
行为红线满足:只读扫描,不删除、不联网、纯标准库。

## 4. 检测规则(6 条)

- `aliyun-access-key-id`:`\bLTAI[0-9A-Za-z]{12,}\b`
- `aws-access-key-id`:`\b(?:AKIA|ASIA)[0-9A-Z]{16}\b`
- `github-token`:`\b(?:gh[pousr]_|github_pat_)[0-9A-Za-z_]{16,}\b`
- `private-key-block`:PEM 私钥头(RSA/EC/OPENSSH/PGP/ENCRYPTED 等)
- `secret-assignment`:关键词键名 + `[:=]` + 引号字面量 ≥8 字符
  (占位值 `${...}`/`{{...}}`/`<...>`/x{3,}/REPLACE_ME/CHANGEME/example*/dummy*/your-* 排除)
- `env-secret-assignment`:`.env` 风格大写键含 PASSWORD/SECRET/TOKEN/KEY/APIKEY
  + `=` + 无引号值 ≥8(键含 PUBLIC 排除,值字符集排除引号/方括号)

防误报近失案例(env 引用、None/空串/占位值、散文、PUBLIC 键、二进制)
全部固化进 clean 夹具作回归仲裁。

## 5. 未尽事项

无阻塞项。已写入脚本 docstring 的已知限制:

- 扫描 `scripts/` 自身可能因正则字面量自匹配(测试只扫夹具)。
- 赋值规则匹配关键词子串(`tokenizer` 视同 `token`);JSON 引号键
  (`"api_key": "..."`)不匹配。

可选后续(超出本任务边界,未做):CI/pre-commit 挂接、
`.env.example` 占位值在 env 规则下的白名单。

## 6. 边界自查

- 改动仅限三类允许路径;`git diff --cached --name-only` 核对通过。
- 未触碰 `docs/design/**`、`packages/fleet_control/**`、`reports/**`、登记表。
- `.s4/`(本文件所在)不算改动产物,保持未跟踪。
- 既有未跟踪项 `.venv`、`apps/client-web/node_modules` 维持原状。
