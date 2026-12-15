"""工具库统一异常体系。"""

from __future__ import annotations


class GalgameError(Exception):
    """工具库基础异常。"""


class ScriptError(GalgameError):
    """剧情脚本格式、节点引用或条件错误。"""


class NodeNotFoundError(ScriptError):
    """跳转目标节点不存在。"""

    def __init__(self, node_id: str):
        self.node_id = node_id
        super().__init__(f"剧情节点不存在: {node_id}")


class DuplicateNodeError(ScriptError):
    """剧情节点 ID 重复。"""

    def __init__(self, node_id: str):
        self.node_id = node_id
        super().__init__(f"剧情节点 ID 重复: {node_id}")


class ConditionError(ScriptError):
    """条件表达式或比较符错误。"""


class ScriptFormatError(ScriptError):
    """脚本 JSON 结构、字段或类型不合法。"""


class ChoiceError(ScriptError):
    """选项缺失、越界或配置错误。"""


class AssetError(GalgameError):
    """资源注册、路径或加载错误。"""


class AssetNotFoundError(AssetError):
    """按 ID 查询资源不存在。"""

    def __init__(self, asset_id: str, asset_type: str = "asset"):
        self.asset_id = asset_id
        self.asset_type = asset_type
        super().__init__(f"{asset_type} 资源不存在: {asset_id}")


class SaveError(GalgameError):
    """存档读写或格式错误。"""


class EngineStateError(GalgameError):
    """引擎当前状态不允许执行该操作。"""


class NovelParseError(GalgameError):
    """小说资料读取或解析失败：文件缺失、编码无法识别、空文档等。"""
