# 呀呀法语 YaYa — frontend/

PWA 前端（零构建，原生 ES Modules，无打包步骤）。

## 前端单元测试（TASK-0099 基建）

- **零构建原则**：`node:test` + `node:assert/strict` 原生跑，`package.json` 无任何 `dependencies`，不 npm install。
- **运行**（Node ≥ 18，建议 ≥ 20；当前基线 v24）：

  ```bash
  cd frontend
  npm test            # = node --test tests/*.test.mjs
  # 或直接：node --test tests/*.test.mjs
  # 单文件：node --test tests/pron.test.mjs
  ```

- **测试范围**（`tests/*.test.mjs`，每文件独立子进程，互不污染全局桩）：
  - 行为测试：`store`（纯工具/兜底数据）、`api`（信封解析，fetch 桩）、`pron`（词归一化/规则索引/进度记账）、`shadow`（跟读六档评分）、`chat`（词形清理/连读启发/离线兜底对话）、`grammar`（本地复扫）、`audio`（ASR 热词/上下文/mime 选择）、`exam`（题型/作答判定）、`miccheck`（三态判定，需最小 document 桩）。
  - 源码契约测试：`entry.contract.test.mjs` 只读源码文本，固化 main.js 移动端导航映射（M_VIEW_IDS × M_SWITCH_FNS）与 sw.js 预缓存清单（新增视图未登记 SW 即红），不改产品代码。
- **约定**：测试只测「可 import 且无 DOM 的纯逻辑」；对必须 mock 的边界（fetch / document / MediaRecorder / localStorage）用进程内桩，不引第三方库。
- **红线**：不改 `js/`、`sw.js`、`index.html` 等任何产品代码；若函数需重构才可测，如实登记到不可纯测清单，不在测试车道内重构。
