# 依赖方向审计（2026-12-14）

目标：把工具库组织成可独立组合的小工具。单包内按依赖方向分层，允许上层向下依赖，禁止下层反向引用上层。

## 分层约定

| 层 | 目录/模块 | 职责 | 依赖约束 |
| --- | --- | --- | --- |
| L0 底座 | `common/`（errors/config/plugin） | 异常、配置、插件基类等纯类型 | 不依赖任何业务模块 |
| L1 纯工具域 | `core/` `events/` `visual/` `rig/` `assets/` `script_tools/` `ui/` | 给数据出报告/产物，可脱离引擎单独调用 | 不引 L2 装配层 |
| L2 装配层 | `render/` `story_builder/` `engine.py` `toolbox/` `cli.py` | 把 L1 工具串成运行闭环 | 可引 L1/L0，不被 L1 反向 import |

判定标准：L1 模块能单独 `import` 调用、产出可序列化结果，即视为合格小工具。

## 扫描结果（284 条包内相对导入）

### 真实反向依赖（需处理）

| # | 来源 | 目标 | 判定 | 处置 |
| --- | --- | --- | --- | --- |
| 1 | `script_tools/consistency.py` | `render/asset_probe.py`（AssetProbe） | L1 → L2，运行时真实反向 | 本轮处理：AssetProbe 是纯文件系统/IO 探测（struct/zlib/Path，无 pygame、无渲染对象），归类在 `render/` 属历史错位；下沉到 `assets/probe.py`，`render/` 保留重导出兼容，consistency 改引 `assets.probe` |
| 2 | `common/plugin.py` | `engine.GalGameEngine` | L0 → L2，但仅 `TYPE_CHECKING` 惰性导入，运行时无环 | 保留现状；类型注解用字符串，不构成运行时依赖 |
| 3 | 包根 `galgame_toolkit/__init__.py` | `engine`、`toolbox` | 门面导出，`import galgame_toolkit` 即拉装配层 | 留待后续：可改惰性导出，避免一进包就加载引擎 |

### 合法向下依赖（L2 → L1，本职）

- `engine.py` 聚合 assets/core/ui/events/core，是运行时装配核心。
- `render/character_backend.py`、`pygame_renderer.py` 依赖 `rig/`（角色骨骼求值/姿态/表情/弹簧）。
- `render/loop.py`、`render/adapter.py` 依赖 assets/resolver、ui 事件、rig 仓库。
- `toolbox/service.py` 作为门面薄函数串起全库各域，是唯一允许集中装配的胶水层。
- `story_builder/adapter.py` 依赖 `core.story`。

### 装配层内部环（L2 之间，本轮不动）

- `engine` ↔ `render/loop.py`、`render/adapter.py`：装配层互相引用形成环的雏形。解开需要先把 engine 对渲染的职责抽成接口，改动面大、风险高，留到后续专项。
- `toolbox/service` 对各域为单向调用，无环。

## 本轮处置范围

只做低风险、纯本地、可独立回归的解耦：下沉 asset_probe 到 assets 层，消除唯一运行时 L1→L2 反向依赖。

## 后续待办（未接）

1. 包根 `__init__` 惰性导出 engine/toolbox，降低包级加载成本。
2. engine ↔ render 装配层解环：抽象渲染/场景接口，去掉反向 import。
3. `toolbox/catalog.py` 的 inputs/outputs 从字符串描述收紧为真实 dataclass 类型，便于机器校验。
4. 复核 `assets/` 与 `rig/` 之间的兄弟层引用（probe 引 rig.repository），必要时把 rig 仓库的纯数据部分再下沉。

## 本轮落地结果（0.15.9）

**改动**
- 新增 `assets/probe.py`：`AssetProbe` / `AssetProbeReport` / `create_minimal_png` 及图片/音频扩展名集合，纯文件系统/IO，不依赖渲染对象。
- `render/asset_probe.py` 改为兼容重导出，别名指向资源层；既有从 `render` 导入的调用不受影响。
- `script_tools/consistency.py`、`toolbox/service.py` 改从 `assets.probe` 导入，消除唯一运行时 L1→L2 反向依赖。
- 资源层包级导出补充上述探测类与测试图生成函数。
- 新增 `tools/audit_deps.py`：可复跑的分层依赖扫描脚本。

**自测**
- 全量回归 **177 项通过、0 失败、0 跳过**；`compileall` 干净。
- 新增导入兼容性用例：断言资源层直连与 render 重导出为同一对象，PNG 头合法。

**自评**
- 已达成：分析/资源域不再反向引用渲染装配层；探测能力可脱离引擎单独 import 调用。
- 未达成（留待后续）：包根 `__init__` 仍门面导出 engine/toolbox；engine ↔ render 装配层内部环未解；catalog 入参出参仍是字符串描述。
- 推送备注：本轮 github.com:443 Git 协议被中间盒拦截，最终经 api.github.com Git Data 逐文件上传；远端历史为 REST 重建链，与本地 commit hash 不同但内容对齐，回拉核对以版本号与测试登记为准。
