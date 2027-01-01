"""Unit tests for core.constraints: expansion, domain pruning, and infeasibility analysis."""

from core.constraints import analyze_infeasibility, compute_valid_domains, expand_sessions
from core.models import (
    Classroom,
    ProblemDataset,
    StudentGroup,
    Subject,
    Teacher,
    TeachingAssignment,
    TimeSlotConfig,
)


def _base_problem() -> ProblemDataset:
    return ProblemDataset(
        name="Test Problem",
        time_config=TimeSlotConfig(
            days=["Mon", "Tue", "Wed", "Thu", "Fri"],
            periods_per_day=7,
            break_periods=[3],
        ),
        teachers=[
            Teacher(id="T1", name="Prof. A", unavailable_slots=[(0, 0), (0, 1)]),
            Teacher(id="T2", name="Prof. B"),
        ],
        classrooms=[
            Classroom(id="R1", name="Room 1", capacity=40, room_type="Lecture"),
            Classroom(id="L1", name="Lab 1", capacity=30, room_type="Computer Lab"),
        ],
        student_groups=[
            StudentGroup(id="G1", name="Group 1", student_count=28),
        ],
        subjects=[
            Subject(
                id="S1",
                name="ML",
                weekly_sessions=2,
                session_duration=1,
                room_type="Lecture",
            ),
            Subject(
                id="S2",
                name="ML Lab",
                weekly_sessions=1,
                session_duration=2,
                room_type="Computer Lab",
            ),
        ],
        assignments=[
            TeachingAssignment(id="A1", teacher_id="T1", subject_id="S1", group_id="G1"),
            TeachingAssignment(id="A2", teacher_id="T2", subject_id="S2", group_id="G1"),
        ],
    )


def test_expand_sessions_and_domains() -> None:
    prob = _base_problem()
    sessions = expand_sessions(prob)
    assert len(sessions) == 3

    domains = compute_valid_domains(prob, sessions)
    # T1 is unavailable on (0, 0) and (0, 1), and break is period 3.
    # Valid slots for S1: (5*6 - 2) = 28 slots * 1 Lecture room = 28.
    assert len(domains["A1_S1"]) == 28
    assert all(r == "R1" for _, _, r in domains["A1_S1"])
    assert (0, 0, "R1") not in domains["A1_S1"]
    assert all(p != 3 for _, p, _ in domains["A1_S1"])

    # 2-period lab cannot start at period 2 (would hit break 3), period 3 (break), or period 6 (out of bounds).
    # Valid start periods per day: 0, 1, 4, 5 -> 4 per day * 5 days = 20.
    assert len(domains["A2_S1"]) == 20
    assert all(r == "L1" for _, _, r in domains["A2_S1"])


def test_infeasibility_teacher_hours_exceeded() -> None:
    prob = _base_problem()
    # Make T1 unavailable for 29 out of 30 teaching slots (only 1 slot left) while requiring 2 periods
    all_slots = prob.time_config.all_teaching_slots()
    prob.teachers[0].unavailable_slots = all_slots[:-1]
    reasons = analyze_infeasibility(prob)
    assert any("only available for 1 periods" in r for r in reasons)


def test_infeasibility_room_capacity_and_lab_shortage() -> None:
    prob = _base_problem()
    prob.student_groups[0].student_count = 50  # Exceeds R1 (40) and L1 (30)
    reasons = analyze_infeasibility(prob)
    assert any("capacity >= 50" in r for r in reasons)


def test_infeasibility_conflicting_fixed_sessions() -> None:
    prob = _base_problem()
    prob.assignments[0].fixed_slots = [(1, 0, "R1")]
    prob.assignments[1].fixed_slots = [(1, 0, "L1")]  # Same group G1 at (1, 0)!
    reasons = analyze_infeasibility(prob)
    assert any("double-book group G1" in r for r in reasons)
