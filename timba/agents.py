"""Five business roles and an internal compatibility port for repairs."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal, Protocol

from .contracts import AgentResult, AgentRole, AgentTask, ErrorCode, Failure, ProjectState, RuntimeFailure

CancellationCheck = Callable[[], bool]
DesignCheck = Callable[[ProjectState, AgentResult | None], Failure | None]


class Agent(Protocol):
    def run(self, task: AgentTask, *, is_cancelled: CancellationCheck) -> AgentResult:
        """Produce a validated result and check cancellation before external work."""
        ...


class AnalystAgent(Agent, Protocol):
    """Extract requirements, constraints and indispensable missing facts."""

    @property
    def role(self) -> Literal[AgentRole.ANALYST]: ...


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
    analyst: AnalystAgent | None = None
    design_check: DesignCheck | None = None

    def for_role(self, role: AgentRole) -> Agent:
        agent = getattr(self, role.value)
        if agent is None:
            raise RuntimeFailure(Failure(code=ErrorCode.UNAVAILABLE, message="El rol solicitado no está configurado."))
        return agent
