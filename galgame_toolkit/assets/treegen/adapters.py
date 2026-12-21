"""treegen 程序化树木生成附属工具登记。

treegen 是科研端副产物（Blender 程序化树木建模），独立于本工具库内核：

- 工具库只登记适配说明 + 薄 subprocess 门面，**不导入**其 numpy / bpy 内核，
  避免把 Blender 运行时与重依赖牵拉进纯数据工具层；
- 真实建模 / 渲染需要外部 Blender 5.x 环境，缺环境时守卫降级，不伪装产物；
- 源码随仓库分发在 ``reference/treegen/``，打包 zip 链接见 :data:`TREEGEN_ADAPTER_PROFILES`
  的 ``meta.report_url``。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class TreegenAdapterProfile:
    """单个 treegen 附属工具的适配说明。"""

    adapter_key: str
    backend_kind: str
    display_name: str
    capability: str
    source_type: str
    runtime_requirement: str
    optional_dependency: str | None
    artifact_format: str
    maturity: str
    notes: str
    risks: list[str] = field(default_factory=list)
    meta: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "adapter_key": self.adapter_key,
            "backend_kind": self.backend_kind,
            "display_name": self.display_name,
            "capability": self.capability,
            "source_type": self.source_type,
            "runtime_requirement": self.runtime_requirement,
            "optional_dependency": self.optional_dependency,
            "artifact_format": self.artifact_format,
            "maturity": self.maturity,
            "notes": self.notes,
            "risks": self.risks,
            "meta": self.meta,
        }


TREEGEN_ADAPTER_PROFILES: list[TreegenAdapterProfile] = [
    TreegenAdapterProfile(
        adapter_key="treegen_blender",
        backend_kind="external_cli",
        display_name="treegen 程序化树木生成（Blender 外部脚本）",
        capability=(
            "纯 numpy 内核生成骨架 / 枝干 / 叶片 / 地面数组，经 Blender 适配层出网格、树皮、"
            "叶片与场景；支持 hybrid / colonize / recursive 三种骨架，单棵与批量（seeds），"
            "向光性、密度梯度、叶片 / 树冠倍率可调；CLI 与 MCP stdio 双入口，结构化结果以一行 "
            "JSON 走 stdout（前缀 TREEGEN_RESULT）"
        ),
        source_type="bundled_reference",
        runtime_requirement=(
            "源码随仓库在 reference/treegen/；需本机 Python 3.8+ 与 Blender 5.x（可执行文件经 "
            "TREEGEN_BLENDER 环境变量或 PATH 探测）；内核依赖 numpy。工具库不随包导入其内核，"
            "缺 Blender 或源码目录时门面返回未产出警告，不伪装建模 / 渲染产物"
        ),
        optional_dependency="numpy",
        artifact_format="blend / png（full / leaf / trunk 机位）/ contact-sheet",
        maturity="alpha",
        notes=(
            "科研端副产物，作为场景背景 / 植被附属工具登记；定位是 Agent 可调用的外部脚本流水线，"
            "不是内置建模能力。参数 schema 以 treegen/schema.py 为唯一口径：seed / seeds / mode / "
            "views / quality / leaf_target / leaf_scale / crown_scale / light / phototropism / "
            "gradient 等。真实建模与 Cycles 渲染耗时取决于档位与显卡，批量 / final 档可能数分钟到"
            "数十分钟。"
        ),
        risks=[
            "与外部 Blender 运行时强绑定，纯 Python 环境无可用建模入口；工具库不构造内核、不自带 Blender",
            "网格 / 渲染产物体积大（单棵 .blend 可达数十 MB），不随仓库打包分发",
            "叶片数量为目标值而非硬约束，实际数量随骨架枝梢偏离；显卡采样设备（OptiX / CUDA / CPU）回退影响耗时",
        ],
        meta={
            "source_dir": "reference/treegen/",
            "version": "0.5.2",
            "integration": "external-cli",
            "report_url": "https://www.feishu.cn/drive/file/QS6CbJ2sKoaSH9xQeY3cNFTqncg",
        },
    ),
]


def list_treegen_adapters() -> list[TreegenAdapterProfile]:
    """列出全部 treegen 附属工具适配说明。"""

    return list(TREEGEN_ADAPTER_PROFILES)


def get_treegen_adapter(adapter_key: str) -> TreegenAdapterProfile | None:
    """按 key 取单个适配说明；找不到返回 None。"""

    for profile in TREEGEN_ADAPTER_PROFILES:
        if profile.adapter_key == adapter_key:
            return profile
    return None
