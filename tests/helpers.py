from collections.abc import Callable
from dataclasses import dataclass

from timba.contracts import AgentResult, AgentRole, AgentTask


@dataclass
class ScriptedAgent:
    role: AgentRole
    action: Callable[[AgentTask, Callable[[], bool]], object]
    calls: list[AgentTask]

    def run(self, task: AgentTask, *, is_cancelled: Callable[[], bool]) -> object:
        self.calls.append(task)
        return self.action(task, is_cancelled)


def success(task: AgentTask, **payload) -> AgentResult:
    return AgentResult(operation_id=task.operation_id, role=task.role, ok=True, **payload)
