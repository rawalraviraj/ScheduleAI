"""Unit tests for ScheduleAI scheduling solvers."""

from algorithms.backtracking import BacktrackingCSPSolver
from algorithms.cp_sat import CpSatSolver
from algorithms.greedy import GreedySolver
from core.models import (
    Classroom,
    ProblemDataset,
    StudentGroup,
    Subject,
    Teacher,
    TeachingAssignment,
    TimeSlotConfig,
)
from core.validator import validate_solution
from utils.data_loader import load_preset_dataset


def test_backtracking_solves_small_demo_with_trace() -> None:
    prob = load_preset_dataset("Small")
    solver = BacktrackingCSPSolver(max_trace_events=100)
    sol = solver.solve(prob, time_limit_s=10.0)

    assert sol.metrics.status == "FEASIBLE"
    assert len(sol.unscheduled_sessions) == 0
    assert sol.metrics.nodes_explored > 0
    assert len(sol.metrics.search_trace) > 0
    actions = {ev.action for ev in sol.metrics.search_trace}
    assert "INIT" in actions
    assert "SELECT_MRV" in actions
    assert "SOLVED" in actions

    val = validate_solution(prob, sol)
    assert val.is_valid, f"Hard violations: {val.hard_violations}"


def test_backtracking_handles_tight_backtrack_case() -> None:
    """Tight 2-slot problem where fixed session forces backtracking/MRV ordering."""
    prob = ProblemDataset(
        name="Tight Backtrack",
        time_config=TimeSlotConfig(days=["Mon"], periods_per_day=3, break_periods=[]),
        teachers=[
            Teacher(id="T1", name="Prof 1"),
            Teacher(id="T2", name="Prof 2"),
        ],
        classrooms=[
            Classroom(id="R1", name="Room 1", capacity=30, room_type="Lecture"),
            Classroom(id="L1", name="Lab 1", capacity=30, room_type="Computer Lab"),
        ],
        student_groups=[
            StudentGroup(id="G1", name="Group 1", student_count=25),
        ],
        subjects=[
            Subject(id="S_LEC", name="Lecture", weekly_sessions=1, session_duration=1, room_type="Lecture"),
            Subject(id="S_LAB", name="Lab", weekly_sessions=1, session_duration=2, room_type="Computer Lab"),
        ],
        assignments=[
            TeachingAssignment(id="A1", teacher_id="T1", subject_id="S_LEC", group_id="G1"),
            TeachingAssignment(id="A2", teacher_id="T2", subject_id="S_LAB", group_id="G1"),
        ],
    )

    sol = BacktrackingCSPSolver().solve(prob, time_limit_s=5.0)
    assert sol.metrics.status == "FEASIBLE"
    val = validate_solution(prob, sol)
    assert val.is_valid


def test_backtracking_detects_infeasibility() -> None:
    prob = load_preset_dataset("Small")
    # Remove all Computer Labs -> labs become infeasible
    prob.classrooms = [r for r in prob.classrooms if r.room_type != "Computer Lab"]
    sol = BacktrackingCSPSolver().solve(prob, time_limit_s=5.0)
    assert sol.metrics.status == "INFEASIBLE"
    assert len(sol.infeasibility_reasons) > 0


def test_greedy_vs_backtracking_small_demo() -> None:
    prob = load_preset_dataset("Small")
    greedy_sol = GreedySolver().solve(prob)
    bt_sol = BacktrackingCSPSolver().solve(prob)

    assert validate_solution(prob, greedy_sol).is_valid
    assert validate_solution(prob, bt_sol).is_valid


def test_cp_sat_solves_all_presets() -> None:
    solver = CpSatSolver()
    for size in ("Small", "Medium", "Large"):
        prob = load_preset_dataset(size)
        sol = solver.solve(prob, time_limit_s=25.0)
        assert sol.metrics.status in ("OPTIMAL", "FEASIBLE"), f"{size} failed: {sol.metrics.status}"
        val = validate_solution(prob, sol)
        assert val.is_valid, f"{size} hard violations: {val.hard_violations}"
        assert val.sessions_scheduled == val.total_sessions


def test_cp_sat_detects_infeasibility() -> None:
    prob = load_preset_dataset("Small")
    prob.classrooms = [r for r in prob.classrooms if r.room_type != "Computer Lab"]
    sol = CpSatSolver().solve(prob, time_limit_s=5.0)
    assert sol.metrics.status == "INFEASIBLE"
    assert len(sol.infeasibility_reasons) > 0
