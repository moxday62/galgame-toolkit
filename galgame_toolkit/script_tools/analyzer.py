"""剧情结构分析工具。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ..core.story import StoryScript


@dataclass
class ScriptAnalysis:
    total_nodes: int
    end_nodes: list[str]
    dead_nodes: list[str]
    unreachable_nodes: list[str]
    adjacency: dict[str, list[str]] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "total_nodes": self.total_nodes,
            "end_nodes": self.end_nodes,
            "dead_nodes": self.dead_nodes,
            "unreachable_nodes": self.unreachable_nodes,
            "adjacency": self.adjacency,
        }


class ScriptAnalyzer:
    """分析结局节点、孤立节点与不可达节点。"""

    def analyze(self, script: StoryScript, start_node: str | None = None) -> ScriptAnalysis:
        adjacency: dict[str, list[str]] = {}
        end_nodes: list[str] = []

        for node_id, node in script.nodes.items():
            targets: list[str] = []
            if node.next:
                targets.append(node.next)
            for choice in node.choices:
                if choice.get("next"):
                    targets.append(choice["next"])
            adjacency[node_id] = targets

            if not targets or node.ending:
                end_nodes.append(node_id)

        dead_nodes = [
            node_id
            for node_id, targets in adjacency.items()
            if not targets
        ]

        unreachable: list[str] = []
        if start_node:
            visited = self._walk(start_node, adjacency)
            unreachable = [
                node_id for node_id in script.nodes if node_id not in visited
            ]

        return ScriptAnalysis(
            total_nodes=len(script.nodes),
            end_nodes=end_nodes,
            dead_nodes=dead_nodes,
            unreachable_nodes=unreachable,
            adjacency=adjacency,
        )

    @staticmethod
    def _walk(
        start_node: str,
        adjacency: dict[str, list[str]],
    ) -> set[str]:
        visited: set[str] = set()
        stack = [start_node]

        while stack:
            current = stack.pop()
            if current in visited:
                continue
            visited.add(current)
            stack.extend(adjacency.get(current, []))

        return visited
