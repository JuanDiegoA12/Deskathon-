"""Five specialization interfaces. Composition lives outside the orchestrator."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal, Protocol

from .contracts import AgentResult, AgentRole, AgentTask

CancellationCheck = Callable[[], bool]


class Agent(Protocol):
    def run(self, task: AgentTask, *, is_cancelled: CancellationCheck) -> AgentResult:
        """Produce a validated result and check cancellation before external work."""
        ...


class ResearchAgent(Agent, Protocol):
    """Investigate the requirement and return evidence."""

    @property
    def role(self) -> Literal[AgentRole.RESEARCHER]: ...


class ArchitectureAgent(Agent, Protocol):
    """Turn requirements and evidence into a build specification."""

    @property
    def role(self) -> Literal[AgentRole.ARCHITECT]: ...


class BuildAgent(Agent, Protocol):
    """Hand the approved specification to an injected build runner."""

    @property
    def role(self) -> Literal[AgentRole.BUILDER]: ...


class ValidationAgent(Agent, Protocol):
    """Validate the candidate artifacts and classify any rejection."""

    @property
    def role(self) -> Literal[AgentRole.VALIDATOR]: ...


class RepairAgent(Agent, Protocol):
    """Produce corrected artifacts from a repairable validation finding."""

    @property
    def role(self) -> Literal[AgentRole.REPAIRER]: ...


@dataclass(frozen=True)
class AgentSet:
    researcher: ResearchAgent
    architect: ArchitectureAgent
    builder: BuildAgent
    validator: ValidationAgent
    repairer: RepairAgent

    def for_role(self, role: AgentRole) -> Agent:
        return getattr(self, role.value)
