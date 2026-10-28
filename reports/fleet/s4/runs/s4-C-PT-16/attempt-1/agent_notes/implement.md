# PT-16 静态密钥扫描门 — 实施阶段报告

实施日期:2026-10-27。按 `.s4/plan.md` 顺序执行:夹具(脏→净)→ 测试 → 红 → 脚本 → 绿 → 退出码矩阵 → git add。

## 红灯记录(plan §3.2)

脚本未实现时运行验收命令,红信号为单元层导入错误(以 ImportError 为准,忽略管道退出码):

```
ModuleNotFoundError: No module named 'scripts.check_secrets_static'
FAILED (errors=1)
```

## 实施过程偏离

仅一处测试侧修正(不影响规格):CLI 输出解析正则 `(?P<file>.+)` 贪婪,
把 `history.log` 时间戳片段 `10:01:00` 中的冒号吞入文件名组;改为 `(?P<file>[^:]+)` 后
15/15 全绿。扫描器本身一次通过,未改动规则。

## 验收结果(详见 .s4/final.md)

- 验收命令 `--paths scripts/tests/test_check_secrets_static.py`:15 tests,OK,退出码 0。
- 退出码矩阵:脏目录→1(10 命中/5 文件/5 规则全触发)、干净目录→0(零误报)、
  不存在路径→2、缺 `--paths`→2、单文件→1。
- 相邻既有回归(scripts/tests 三个既有文件,97 tests)全通过,无干扰。
- `git add` 恰好 10 个允许路径新文件;`git diff --name-only` 为空(未改任何已跟踪文件)。
