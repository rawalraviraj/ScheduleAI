"""Unit tests for core.validator and core.fitness."""

from algorithms.greedy import GreedySolver
from core.models import (
    ScheduleAssignment,
    SoftConstraintWeights,
    SolverMetrics,
    TimetableSolution,
)
from core.validator import validate_solution
from utils.data_loader import load_preset_dataset


def test_greedy_small_demo_validates_cleanly() -> None:
    prob = load_preset_dataset("Small")
    sol = GreedySolver().solve(prob)
    assert sol.metrics.status == "FEASIBLE"
    val = validate_solution(prob, sol)
    assert val.is_valid, f"Unexpected violations: {val.hard_violations}"
    assert val.sessions_scheduled == val.total_sessions
    assert val.room_utilization_pct > 0


def test_validator_catches_conflicts_and_breaks() -> None:
    prob = load_preset_dataset("Small")
    sol = GreedySolver().solve(prob)
    assert len(sol.assignments) >= 2

    # Inject professor conflict + break overlap + room capacity violation
    bad = TimetableSolution(
        assignments=[
            ScheduleAssignment(
                session_id="A01_S1",
                assignment_id="A01",
                teacher_id="T01",
                subject_id="SUB_ML",
                group_id="G01",
                day=0,
                start_period=3,  # Break period!
                duration=1,
                room_id="R101",
            ),
            ScheduleAssignment(
                session_id="A07_S1",
                assignment_id="A07",
                teacher_id="T01",  # Same teacher at day=0, period=3!
                subject_id="SUB_ML",
                group_id="G02",
                day=0,
                start_period=3,
                duration=1,
                room_id="LAB01",  # Wrong room type (Computer Lab for Lecture)!
            ),
        ],
        metrics=SolverMetrics(algorithm="Test", status="PARTIAL", execution_time_s=0.0),
    )

    val = validate_solution(prob, bad)
    assert not val.is_valid
    types = {v.constraint_type for v in val.hard_violations}
    assert "professor_conflict" in types
    assert "break_period" in types
    assert "room_type" in types
    assert "weekly_requirements" in types


def test_soft_constraint_weights_scale_penalty() -> None:
    prob = load_preset_dataset("Small")
    sol = GreedySolver().solve(prob)

    zero_w = SoftConstraintWeights(
        minimize_student_gaps=0,
        minimize_professor_gaps=0,
        balance_daily_workload=0,
        avoid_early_lectures=0,
        avoid_late_lectures=0,
        distribute_subjects=0,
        minimize_room_changes=0,
        respect_preferred_slots=0,
    )
    res_zero = validate_solution(prob, sol, weights=zero_w)
    assert res_zero.total_penalty == 0.0

    res_default = validate_solution(prob, sol, weights=SoftConstraintWeights())
    assert res_default.total_penalty >= 0.0
