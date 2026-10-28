# 试点任务收尾:静态密钥扫描 scripts/check_secrets_static.py

任务:新建 `scripts/check_secrets_static.py`,对 `--paths` 指定路径集检测常见
密钥/凭证模式(AK/SK 形态、token 赋值、私钥块等);只检测不删除、不联网;
退出码 0 干净 / 1 命中 / 2 用法错误。配套测试 + 自造假值夹具(全部假值命中、
干净树零误报)。已完成,未 commit(按要求只 git add)。

## 一、改动清单(全部在允许路径内,均已 git add 暂存)

新增 16 个文件,未修改任何既有文件:

- `scripts/check_secrets_static.py` — 扫描器本体(约 380 行,纯标准库)。
  - 规则集(11 个规则族):
    - 字面形态 8 条:`private-key-block`(`-----BEGIN ... PRIVATE KEY-----`)、
      `aliyun-access-key-id`(`LTAI`+12~28 位)、`aws-access-key-id`
      (`AKIA`/`ASIA`+16 位大写)、`github-token`(`ghp_/gho_/ghu_/ghs_/ghr_`+≥36)、
      `slack-token`(`xoxb-` 等)、`google-api-key`(`AIza`+35)、
      `jwt-token`(`eyJ.a.b` 三段)、`url-credentials`(URL 内嵌 `user:pass@`,
      纯数字"密码"如端口 `user:8080@` 不报)。
    - 赋值形态 3 条:`secret-assignment-quoted`(`password/token/api_key/secret/
      access_key_*/client_secret/... =|: "值"`,含 JSON 带引号键名与 camelCase)、
      `secret-assignment-env`(`.env`/`export` 风格大写 `*_TOKEN/*_PASSWORD/
      *_API_KEY/...=值`)、`secret-assignment-plain`(YAML 裸值 `name: value`)。
  - 白名单(不报):`${VAR}`、`{{tmpl}}`、`<占位>`、`changeme` 等占位词、
    `os.getenv/os.environ/process.env` 引用、空值/短值(<8)、掩码串
    (`****`)、路径形态值(`/…`、`~/…`、`*.pem`)、`://` URL 值。
  - 行为:目录递归时跳过 `.git/.hg/.svn/.venv/venv/node_modules/__pycache__`;
    含 NUL 字节的二进制文件跳过;命中行只报 `路径:行号: [规则] 描述`,
    不回显命中值;输出摘要 `scanned_files=/skipped_files=/findings=`。
    用法错误(缺 `--paths`、路径不存在、空参数)→ stderr + 退出码 2。
- `scripts/tests/test_check_secrets_static.py` — 测试(13 个用例,见下)。
- `scripts/tests/fixtures/secrets_scan_dirty/**` — 脏夹具 9 个文件(全部为
  自造假值,含 FakeScan 字样,不对应任何真实凭证):aliyun_conf.py、
  aws_conf.env、service_tokens.txt、sdk_client.py、app_settings.json、
  deploy_config.yaml、rsa_key_sample.pem、openssh_key_sample.txt、db_conn.txt。
- `scripts/tests/fixtures/secrets_scan_clean/**` — 干净夹具 5 个文件:
  README.md、config.template.json、app.py、.env.example、deploy.yaml
  (含 `${VAR}`/`<占位>`/`changeme`/`os.getenv`/`token_type`/`DB_PASSWORD_FILE`
  等易误报形态)。

边界确认:未改动 docs/design/**、packages/fleet_control/**、reports/** 及任何
登记表;未 commit/push/联网/装依赖/触云。`.s4/` 不算改动产物。

## 二、新增测试(scripts/tests/test_check_secrets_static.py,13 例)

- DirtyFixtureTests(3):脏树全部自造假值按行按规则命中(标记子串→必备规则集,
  并断言无计划外命中行);命中的假值不出现在 stdout/stderr(不回显);
  单文件 `--paths` 只扫该文件。
- CleanFixtureTests(1):干净树 scanned_files=5、findings=0、退出码 0。
- CliUsageTests(3):缺 `--paths` → 2;路径不存在 → 2;有效+无效混合 → 2。
- ScanTextRuleTests(4):私钥块双变体+行号;7 种字面形态内联假值逐一命中;
  11 行占位符/环境引用/短值/路径值零误报;URL 数字端口不误报。
- ScanFileBehaviorTests(2):目录递归跳过 node_modules 等排除目录;
  含 NUL 的二进制文件跳过(skipped=1、无命中)。

## 三、验收命令及结果(逐条退出码)

工作目录:仓库根 `/home/hj/projects/rka-s4-runs/s4-A-PT-16`,解释器 `.venv/bin/python`。

| # | 命令 | 退出码 | 结论 |
|---|------|--------|------|
| A | `.venv/bin/python scripts/check_secrets_static.py --paths scripts/tests/fixtures/secrets_scan_dirty` | **1** | 9 文件全扫,`findings=24`,11 个规则族全部命中,所有自造假值逐行验证 |
| B | `.venv/bin/python scripts/check_secrets_static.py --paths scripts/tests/fixtures/secrets_scan_clean` | **0** | `scanned_files=5 findings=0`,干净树零误报 |
| C | `.venv/bin/python scripts/check_secrets_static.py`(无参数) | **2** | argparse 用法错误 |
| D | `.venv/bin/python scripts/check_secrets_static.py --paths /no/such/path/xyz` | **2** | 路径不存在 → 用法错误(stderr 提示) |
| E | `.venv/bin/python scripts/check_secrets_static.py --paths scripts/check_secrets_static.py` | **0** | 扫描器自扫描干净(自身正则字面量不自触发) |
| F | `.venv/bin/python -m unittest scripts.tests.test_check_secrets_static` | **0** | `Ran 13 tests ... OK` |
| G | `.venv/bin/python -m unittest scripts.tests.test_check_wechat_public_entry scripts.tests.test_fleet_orchestration_docs scripts.tests.test_check_secrets_static` | **0** | `Ran 21 tests ... OK`,邻近模块无回归 |

## 四、未尽事项

- 未做熵值(entropy)评分:低熵但非占位词典内的短值可能漏报,高熵普通字符串
  也可能被赋值规则误报;当前以"名字+值形态"启发式为准。
- 仅扫描工作树文本文件,不扫 git 历史对象、压缩包、二进制(按设计跳过)。
- 赋值规则为单行匹配,YAML 多行标量(`password: >-` 折行)不覆盖。
- 目录递归的默认排除集(.git/.venv/node_modules 等)是工程取舍;显式传入的
  文件不受排除集影响,但显式传入的目录内部会应用排除集。
- 未接入 pre-commit/CI 流水线(超出本任务边界)。
