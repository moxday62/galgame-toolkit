"""脚本校验与分析工具。"""

from .analyzer import ScriptAnalysis, ScriptAnalyzer
from .condition_report import ConditionAnalyzer, ConditionReport
from .consistency import ResourceConsistencyChecker, ResourceConsistencyIssue, ResourceConsistencyReport
from .overview import ScriptOverview, ScriptOverviewBuilder
from .resource_report import ScriptResourceCollector, ScriptResourceReport
from .save_index import SaveIndex, SaveSlot
from .validator import ScriptValidator, ValidationReport
from .variable_report import VariableReport, VariableUsage, VariableUsageAnalyzer

__all__ = [
    "ScriptValidator",
    "ValidationReport",
    "ScriptAnalyzer",
    "ScriptAnalysis",
    "SaveIndex",
    "SaveSlot",
    "ScriptResourceCollector",
    "ScriptResourceReport",
    "ResourceConsistencyChecker",
    "ResourceConsistencyIssue",
    "ResourceConsistencyReport",
    "ScriptOverview",
    "ScriptOverviewBuilder",
    "VariableReport",
    "VariableUsage",
    "VariableUsageAnalyzer",
    "ConditionAnalyzer",
    "ConditionReport",
]
