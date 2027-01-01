"""Independent Schedule Validator verifying all 10 hard constraints and metrics."""

from __future__ import annotations

from collections import defaultdict

from core.constraints import expand_sessions
from core.fitness import evaluate_soft_constraints
from core.models import (
    HardViolation,
    ProblemDataset,
    SoftConstraintWeights,
    TimetableSolution,
    ValidationResult,
)


def validate_solution(
    problem: ProblemDataset,
    solution: TimetableSolution,
    weights: SoftConstraintWeights | None = None,
) -> ValidationResult:
    """Independently audit a TimetableSolution against all hard and soft constraints."""
    if weights is None:
        weights = SoftConstraintWeights()

    sessions = expand_sessions(problem)
    session_map = {s.session_id: s for s in sessions}
    teachers = problem.teacher_map()
    rooms = problem.room_map()
    groups = problem.group_map()
    tc = problem.time_config
    breaks = set(tc.break_periods)

    violations: list[HardViolation] = []

    teacher_slots: dict[tuple[str, int, int], list[str]] = defaultdict(list)
    group_slots: dict[tuple[str, int, int], list[str]] = defaultdict(list)
    room_slots: dict[tuple[str, int, int], list[str]] = defaultdict(list)
    scheduled_ids: list[str] = []
    occupied_room_periods = 0

    for a in solution.assignments:
        scheduled_ids.append(a.session_id)
        expected = session_map.get(a.session_id)

        # Bounds & duration check
        if a.day < 0 or a.day >= len(tc.days):
            violations.append(
                HardViolation(
                    constraint_type="session_duration",
                    description=f"Session {a.session_id} has invalid day index {a.day}.",
                    entities=[a.session_id],
                )
            )
            continue

        if a.start_period < 0 or a.start_period + a.duration > tc.periods_per_day:
            violations.append(
                HardViolation(
                    constraint_type="session_duration",
                    description=(
                        f"Session {a.session_id} (start={a.start_period}, duration={a.duration}) "
                        f"exceeds daily periods ({tc.periods_per_day})."
                    ),
                    entities=[a.session_id],
                )
            )
            continue

        if expected is not None and a.duration != expected.duration:
            violations.append(
                HardViolation(
                    constraint_type="session_duration",
                    description=(
                        f"Session {a.session_id} has duration {a.duration}, "
                        f"expected {expected.duration}."
                    ),
                    entities=[a.session_id],
                )
            )

        # Fixed session check
        if expected is not None and expected.fixed_slot is not None:
            fd, fp, fr = expected.fixed_slot
            if (a.day, a.start_period, a.room_id) != (fd, fp, fr):
                violations.append(
                    HardViolation(
                        constraint_type="fixed_session",
                        description=(
                            f"Fixed session {a.session_id} must be at ({fd}, {fp}, {fr}), "
                            f"got ({a.day}, {a.start_period}, {a.room_id})."
                        ),
                        entities=[a.session_id],
                    )
                )

        # Room capacity & type
        room = rooms.get(a.room_id)
        group = groups.get(a.group_id)
        if room is None:
            violations.append(
                HardViolation(
                    constraint_type="room_capacity",
                    description=f"Unknown room '{a.room_id}' for session {a.session_id}.",
                    entities=[a.session_id, a.room_id],
                )
            )
        else:
            if group is not None and room.capacity < group.student_count:
                violations.append(
                    HardViolation(
                        constraint_type="room_capacity",
                        description=(
                            f"Room {room.name} (capacity {room.capacity}) is too small for "
                            f"{group.name} ({group.student_count} students)."
                        ),
                        entities=[a.session_id, a.room_id, a.group_id],
                    )
                )
            if expected is not None and room.room_type != expected.room_type:
                violations.append(
                    HardViolation(
                        constraint_type="room_type",
                        description=(
                            f"Session {a.session_id} requires '{expected.room_type}', "
                            f"but assigned room {room.name} is '{room.room_type}'."
                        ),
                        entities=[a.session_id, a.room_id],
                    )
                )

        teacher = teachers.get(a.teacher_id)
        unavail = set(teacher.unavailable_slots) if teacher else set()

        for p in a.occupied_periods():
            occupied_room_periods += 1
            if p in breaks:
                violations.append(
                    HardViolation(
                        constraint_type="break_period",
                        description=f"Session {a.session_id} overlaps break period {p} on day {a.day}.",
                        entities=[a.session_id],
                    )
                )
            if (a.day, p) in unavail:
                violations.append(
                    HardViolation(
                        constraint_type="teacher_availability",
                        description=(
                            f"Teacher {a.teacher_id} is unavailable at day {a.day}, period {p} "
                            f"for {a.session_id}."
                        ),
                        entities=[a.session_id, a.teacher_id],
                    )
                )
            teacher_slots[(a.teacher_id, a.day, p)].append(a.session_id)
            group_slots[(a.group_id, a.day, p)].append(a.session_id)
            room_slots[(a.room_id, a.day, p)].append(a.session_id)

    # Overlap checks
    for (tid, d, p), sids in teacher_slots.items():
        if len(sids) > 1:
            violations.append(
                HardViolation(
                    constraint_type="professor_conflict",
                    description=f"Teacher {tid} double-booked on day {d}, period {p}: {sids}.",
                    entities=[tid, *sids],
                )
            )
    for (gid, d, p), sids in group_slots.items():
        if len(sids) > 1:
            violations.append(
                HardViolation(
                    constraint_type="student_conflict",
                    description=f"Student group {gid} double-booked on day {d}, period {p}: {sids}.",
                    entities=[gid, *sids],
                )
            )
    for (rid, d, p), sids in room_slots.items():
        if len(sids) > 1:
            violations.append(
                HardViolation(
                    constraint_type="classroom_conflict",
                    description=f"Classroom {rid} double-booked on day {d}, period {p}: {sids}.",
                    entities=[rid, *sids],
                )
            )

    # Weekly requirements check (missing or duplicate sessions)
    scheduled_set = set(scheduled_ids)
    expected_set = set(session_map.keys())
    if len(scheduled_ids) != len(scheduled_set):
        violations.append(
            HardViolation(
                constraint_type="weekly_requirements",
                description="Duplicate session assignments detected.",
                entities=[],
            )
        )
    missing = sorted(expected_set - scheduled_set)
    if missing:
        violations.append(
            HardViolation(
                constraint_type="weekly_requirements",
                description=f"{len(missing)} required session(s) not scheduled: {missing[:5]}",
                entities=missing,
            )
        )

    soft_breakdown, total_penalty, student_idle, prof_idle = evaluate_soft_constraints(
        problem, solution.assignments, weights
    )

    total_possible_room_slots = len(problem.classrooms) * len(tc.days) * len(tc.teaching_periods())
    room_util = (
        round((occupied_room_periods / total_possible_room_slots) * 100.0, 2)
        if total_possible_room_slots > 0
        else 0.0
    )

    return ValidationResult(
        is_valid=len(violations) == 0,
        hard_violations=violations,
        soft_breakdown=soft_breakdown,
        total_penalty=total_penalty,
        sessions_scheduled=len(scheduled_set & expected_set),
        total_sessions=len(sessions),
        room_utilization_pct=room_util,
        student_idle_periods=student_idle,
        professor_idle_periods=prof_idle,
    )
