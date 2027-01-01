"""Pydantic v2 data models for ScheduleAI."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

SolverStatus = Literal["OPTIMAL", "FEASIBLE", "INFEASIBLE", "TIMEOUT", "PARTIAL"]
InstitutionMode = Literal["simple", "multi_department"]
DomainValue = tuple[int, int, str]  # (day_idx, start_period_idx, room_id)


class TimeSlotConfig(BaseModel):
    """Weekly grid configuration: working days, periods per day, and mandatory breaks."""

    days: list[str] = Field(default_factory=lambda: ["Mon", "Tue", "Wed", "Thu", "Fri"])
    periods_per_day: int = Field(default=7, ge=1, le=14)
    period_labels: list[str] = Field(
        default_factory=lambda: [
            "09:00-10:00",
            "10:00-11:00",
            "11:00-12:00",
            "12:00-13:00",
            "13:00-14:00",
            "14:00-15:00",
            "15:00-16:00",
        ]
    )
    break_periods: list[int] = Field(default_factory=lambda: [3])

    @model_validator(mode="after")
    def _ensure_period_labels(self) -> TimeSlotConfig:
        if len(self.period_labels) < self.periods_per_day:
            for idx in range(len(self.period_labels), self.periods_per_day):
                self.period_labels.append(f"P{idx + 1}")
        elif len(self.period_labels) > self.periods_per_day:
            self.period_labels = self.period_labels[: self.periods_per_day]
        return self

    def teaching_periods(self) -> list[int]:
        """Return 0-indexed period indices that are not mandatory breaks."""
        breaks = set(self.break_periods)
        return [p for p in range(self.periods_per_day) if p not in breaks]

    def all_teaching_slots(self) -> list[tuple[int, int]]:
        """Return all valid (day_idx, period_idx) teaching slots."""
        periods = self.teaching_periods()
        return [(d, p) for d in range(len(self.days)) for p in periods]


class Teacher(BaseModel):
    """Faculty member with availability and preferences."""

    id: str
    name: str
    department: str = "General"
    unavailable_slots: list[tuple[int, int]] = Field(default_factory=list)
    preferred_slots: list[tuple[int, int]] = Field(default_factory=list)
    preferred_rooms: list[str] = Field(default_factory=list)


class Classroom(BaseModel):
    """Physical teaching space with capacity and room type."""

    id: str
    name: str
    capacity: int = Field(ge=1)
    room_type: str = "Lecture"


class StudentGroup(BaseModel):
    """Cohort of students attending lectures together."""

    id: str
    name: str
    department: str = "General"
    semester: int = Field(default=1, ge=1)
    student_count: int = Field(ge=1)


class Subject(BaseModel):
    """Course subject with weekly session count, duration, and room requirement."""

    id: str
    name: str
    department: str = "General"
    weekly_sessions: int = Field(ge=1)
    session_duration: int = Field(default=1, ge=1, le=4)
    room_type: str = "Lecture"


class TeachingAssignment(BaseModel):
    """Links a teacher, subject, and student group, with optional fixed slots."""

    id: str
    teacher_id: str
    subject_id: str
    group_id: str
    fixed_slots: list[tuple[int, int, str]] = Field(default_factory=list)


class ProblemDataset(BaseModel):
    """Complete scheduling problem definition."""

    name: str
    description: str = ""
    institution_mode: InstitutionMode = "simple"
    time_config: TimeSlotConfig = Field(default_factory=TimeSlotConfig)
    teachers: list[Teacher]
    classrooms: list[Classroom]
    student_groups: list[StudentGroup]
    subjects: list[Subject]
    assignments: list[TeachingAssignment]

    def teacher_map(self) -> dict[str, Teacher]:
        return {t.id: t for t in self.teachers}

    def room_map(self) -> dict[str, Classroom]:
        return {r.id: r for r in self.classrooms}

    def group_map(self) -> dict[str, StudentGroup]:
        return {g.id: g for g in self.student_groups}

    def subject_map(self) -> dict[str, Subject]:
        return {s.id: s for s in self.subjects}

    def assignment_map(self) -> dict[str, TeachingAssignment]:
        return {a.id: a for a in self.assignments}


class SessionVariable(BaseModel):
    """Single schedulable CSP variable X_i representing one lecture or lab session."""

    session_id: str
    assignment_id: str
    session_index: int
    teacher_id: str
    subject_id: str
    group_id: str
    department: str
    duration: int
    room_type: str
    student_count: int
    fixed_slot: DomainValue | None = None


class SoftConstraintWeights(BaseModel):
    """User-configurable soft-constraint importance weights (0-10)."""

    minimize_student_gaps: int = Field(default=10, ge=0, le=10)
    minimize_professor_gaps: int = Field(default=7, ge=0, le=10)
    balance_daily_workload: int = Field(default=8, ge=0, le=10)
    avoid_early_lectures: int = Field(default=3, ge=0, le=10)
    avoid_late_lectures: int = Field(default=4, ge=0, le=10)
    distribute_subjects: int = Field(default=6, ge=0, le=10)
    minimize_room_changes: int = Field(default=3, ge=0, le=10)
    respect_preferred_slots: int = Field(default=5, ge=0, le=10)


class ScheduleAssignment(BaseModel):
    """Concrete assignment of a SessionVariable to (day, start_period, room_id)."""

    session_id: str
    assignment_id: str
    teacher_id: str
    subject_id: str
    group_id: str
    day: int
    start_period: int
    duration: int
    room_id: str

    def occupied_periods(self) -> list[int]:
        return list(range(self.start_period, self.start_period + self.duration))


class SearchTraceEvent(BaseModel):
    """Real instrumentation event recorded by the custom CSP Backtracking solver."""

    step: int
    action: str
    session_id: str = ""
    detail: str = ""
    domain_size: int | None = None
    pruned_count: int = 0


class SolverMetrics(BaseModel):
    """Execution telemetry and solver-specific statistics."""

    algorithm: str
    status: SolverStatus
    execution_time_s: float
    peak_memory_kb: float = 0.0
    nodes_explored: int = 0
    backtracks: int = 0
    optimality_gap: float | None = None
    convergence_history: list[dict[str, float]] = Field(default_factory=list)
    search_trace: list[SearchTraceEvent] = Field(default_factory=list)
    solver_info: dict[str, Any] = Field(default_factory=dict)


class TimetableSolution(BaseModel):
    """Unified output returned by every ScheduleAI solver."""

    assignments: list[ScheduleAssignment] = Field(default_factory=list)
    unscheduled_sessions: list[str] = Field(default_factory=list)
    metrics: SolverMetrics
    infeasibility_reasons: list[str] = Field(default_factory=list)


class HardViolation(BaseModel):
    """Single hard constraint violation detected by the independent validator."""

    constraint_type: str
    description: str
    entities: list[str] = Field(default_factory=list)


class ValidationResult(BaseModel):
    """Complete independent audit of a timetable solution."""

    is_valid: bool
    hard_violations: list[HardViolation] = Field(default_factory=list)
    soft_breakdown: dict[str, float] = Field(default_factory=dict)
    total_penalty: float = 0.0
    sessions_scheduled: int = 0
    total_sessions: int = 0
    room_utilization_pct: float = 0.0
    student_idle_periods: int = 0
    professor_idle_periods: int = 0
