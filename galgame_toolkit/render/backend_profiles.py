"""角色可动后端适配目录。

这里只记录后端类型、成熟度、依赖和接入条件；具体渲染后端通过
`render.character_backend.CharacterBackend` 接口独立实现，核心剧情层不绑定模型格式。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class BackendProfile:
    """单个角色后端的适配说明。"""

    backend_key: str
    display_name: str
    category: str
    maturity: str
    python_support: str
    dependency_shape: str
    rendering_requirement: str
    best_for: list[str]
    risks: list[str]
    license_note: str
    status: str = "planned"
    meta: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "backend_key": self.backend_key,
            "display_name": self.display_name,
            "category": self.category,
            "maturity": self.maturity,
            "python_support": self.python_support,
            "dependency_shape": self.dependency_shape,
            "rendering_requirement": self.rendering_requirement,
            "best_for": self.best_for,
            "risks": self.risks,
            "license_note": self.license_note,
            "status": self.status,
            "meta": self.meta,
        }


BACKEND_PROFILES: list[BackendProfile] = [
    BackendProfile(
        backend_key="static_sprite",
        display_name="静态差分立绘",
        category="静态差分",
        maturity="已接入",
        python_support="纯 Python，无强制第三方依赖",
        dependency_shape="直接由资源注册表读取表情/服装差分图片路径",
        rendering_requirement="图片缓存和可选 pygame 预览后端；无骨骼形变",
        best_for=[
            "视觉小说、对话演出、原型验证",
            "低显存/低功耗本地环境",
            "角色只有表情和服装差分，不需要眨眼嘴型连续形变",
        ],
        risks=["表情切换是跳变，不能做平滑呼吸、眨眼、口型同步"],
        license_note="工具库不内置素材；使用者自行导入并核对授权。",
        status="ready",
    ),
    BackendProfile(
        backend_key="live2d_py",
        display_name="Live2D Cubism（live2d-py 封装）",
        category="热门 2D 可动",
        maturity="第三方 Python 封装；C Extension 与 OpenGL 上下文存在踩坑风险",
        python_support="live2d-py 对 Cubism 2.1 及更早版本有纯 Python 实现；Cubism 3.0+ 通过 Native SDK 封装",
        dependency_shape="需要 Live2D Cubism Core/Framework 授权与编译上下文；PyPI 包本身不携带 Cubism Core",
        rendering_requirement="需要 OpenGL 上下文，可配合 pygame/PyQt/PySide/GLFW 等窗口库",
        best_for=[
            "需要眨眼、视线、嘴型、头发/衣服物理形变的日系 VN",
            "已有 Cubism 2/3/4 模型资产",
        ],
        risks=[
            "版本、位数、编译环境和 OpenGL 绑定容易出兼容问题",
            "模型参数名、Physics、Expressions 与 Motion 需要逐模型适配",
            "库分发不能把 Live2D SDK 和受许可模型一起打包",
        ],
        license_note="Live2D SDK 与模型授权以官方条款为准；内部测试可在本地跑流程，对外发布前必须核对许可。",
        status="planned",
    ),
    BackendProfile(
        backend_key="vts_bridge",
        display_name="VTube Studio 外部播放器桥接",
        category="热门外部播放器",
        maturity="Python WebSocket 客户端可行；渲染和面部追踪由 VTS 完成",
        python_support="pyvts / VTubeBridge 一类 API 封装通过异步 WebSocket 与本地 VTS 通信",
        dependency_shape="本机安装 VTube Studio，Python 侧只发送模型加载、参数、热键、表情等指令",
        rendering_requirement="不在 Python 内直接绘制 Live2D；画面可通过 OBS 透明源/NDI 等外部链路获取",
        best_for=[
            "直播、录制、演示环境，不想在剧情引擎内维护原生渲染",
            "复用现有 Live2D 模型和追踪能力",
        ],
        risks=[
            "强依赖外部程序和网络/本地链路，离线打包体验差",
            "角色参数、模型 ID 与 VTS 工程绑定",
            "不是剧情画面内嵌渲染方案",
        ],
        license_note="VTS、Live2D 模型与追踪素材授权分别核对；桥接代码不随带任何模型资产。",
        status="planned",
    ),
    BackendProfile(
        backend_key="spine",
        display_name="Spine 骨骼动画",
        category="专业骨骼动画",
        maturity="官方 Python 运行时不稳；社区绑定需 pybind11/Cython 并自行处理网格渲染",
        python_support="Spine 官方运行时主要覆盖 Web/Unity/Unreal/Godot/Android/iOS/C++ 等；Python 常需自行绑定 C++ Runtime",
        dependency_shape="可选社区 spine-python 纯解析库；完整动画渲染通常要绑定 spine-c/spine-cpp，再接 OpenGL/网格绘制",
        rendering_requirement="需要三角形网格、图集混合纹理和骨骼状态渲染；普通 pygame blit 不足以承载 Spine 变形",
        best_for=[
            "动作、战斗、走位、骨骼分层动画要求高的项目",
            "已有 Spine 编辑器授权和成熟动画资产",
        ],
        risks=[
            "Python 侧接入成本高，版本同步容易错位",
            "运行时再分发与编辑器授权要求严格",
            "需要额外网格渲染后端，不适合当前纯占位预览层",
        ],
        license_note="使用和分发 Spine Runtimes 必须遵守官方许可；发布前确认使用者持有对应 Spine 授权。",
        status="planned",
    ),
    BackendProfile(
        backend_key="dragonbones",
        display_name="DragonBones / LoongBones 骨骼动画",
        category="免费/开源骨骼动画",
        maturity="运行时覆盖 Web/Cocos/Unity/Unreal/Godot 插件；Python 原生运行时弱",
        python_support="官方路线以 JS/TS、C++、游戏引擎插件为主；Python 侧可先解析 JSON/图集，再由外部引擎或自写渲染播放",
        dependency_shape="编辑器导出骨骼数据、图集和动画；Python 后端读取数据，渲染仍需可动骨骼/网格绘制层",
        rendering_requirement="需要骨骼层级、槽位、图集混合和网格形变支持；当前静态后端只能登记路径，不播放动画",
        best_for=[
            "预算有限但需要骨骼绑定、IK、网格形变的独立项目",
            "后续准备落到 Godot/Unity/Web，Python 侧只做工程与数据校验",
        ],
        risks=[
            "Python 原生播放链不完整，社区维护度和文档需二次验证",
            "编辑器与运行时版本、图集格式要对齐",
            "动画质量和美术流程依赖外部编辑器",
        ],
        license_note="DragonBones/LoongBones 编辑器与运行时许可以官方仓库/站点为准；模型素材单独核对授权。",
        status="planned",
    ),
    BackendProfile(
        backend_key="ruic_avatar",
        display_name="RuiC/Avatar 工程适配（纯 Python Rig2D）",
        category="本地虚拟形象工程",
        maturity="纯 Python 2D 部件骨骼后端已接入：层级姿态求值、关键帧插值、动作循环/回绕、分层绘制；RuiC 原生工程格式、面部追踪与编辑器仍未接入",
        python_support="RuiC-2D 本体以 Node.js 服务 + JS/Canvas/WebGL + Python 图像流水线组织；本库只在 Python 侧提供通用部件骨骼运行时，不复用其前端工程",
        dependency_shape="适配器读取工程/分层图/动作定义，转换为本库 `CharacterRig`，由 `MotionPlayer` 求值部件姿态；原生 RuiC 工程解析仍待补齐",
        rendering_requirement="部件按姿态分层 blit（位置/旋转/缩放/透明度/可见性）；网格控制点形变、原生 WASM 与浏览器透明源不在本后端范围",
        best_for=[
            "参考 RuiC 的部件、表情、动作工程结构",
            "在纯 Python/可选 pygame 环境做 2D 部件分层可动原型",
            "后续做外部播放器桥接或工程转换",
        ],
        risks=[
            "RuiC 示例角色、配音和部分素材许可不等同于 MIT 代码许可",
            "不能把仓库内置素材、WASM、字体随工具库外流",
            "格式演进快，适配器需要锁定版本",
        ],
        license_note="代码 MIT 不代表角色素材可商用；复用素材前必须核对 README、LICENSE 和素材来源条款。",
        status="interface-ready",
    ),
    BackendProfile(
        backend_key="frame_sequence",
        display_name="序列帧/GIF/APNG",
        category="补充帧动画",
        maturity="当前仅识别图片资源；未做帧顺序、时长、循环和播放器",
        python_support="纯 Python 可解析文件名/帧表；解码播放依赖 Pillow、pygame 或外部后端",
        dependency_shape="素材目录按表情/动作分组，Manifest 登记帧序列路径与播放参数",
        rendering_requirement="需要帧缓存、时间轴、循环策略和透明通道绘制",
        best_for=[
            "像素风、Q 版、简单呼吸/走路循环",
            "无法绑定骨骼或模型格式时的兜底方案",
        ],
        risks=["动作扩展受限于手绘帧数；画质和一致性依赖逐帧美术"],
        license_note="帧素材授权由使用者自行确认；工具库不内置外部帧图。",
        status="planned",
    ),
]


def list_backend_profiles() -> list[BackendProfile]:
    """返回后端适配表。"""

    return list(BACKEND_PROFILES)


def get_backend_profile(backend_key: str) -> BackendProfile | None:
    """按后端 key 获取适配说明。"""

    for profile in BACKEND_PROFILES:
        if profile.backend_key == backend_key:
            return profile
    return None


def backend_selection_summary() -> dict[str, list[dict[str, Any]]]:
    """按类别汇总适配项，供 README/CLI 快速查看。"""

    grouped: dict[str, list[dict[str, Any]]] = {}
    for profile in BACKEND_PROFILES:
        grouped.setdefault(profile.category, []).append(profile.to_dict())
    return grouped
