"""Constraint engine: variable expansion, domain precomputation, and infeasibility analysis."""

from __future__ import annotations

from collections import defaultdict

from core.models import (
    DomainValue,
    ProblemDataset,
    SessionVariable,
)


def expand_sessions(problem: ProblemDataset) -> list[SessionVariable]:
    """Expand each TeachingAssignment into individual SessionVariable instances."""
    groups = problem.group_map()
    subjects = problem.subject_map()
    sessions: list[SessionVariable] = []

    for assign in problem.assignments:
        subj = subjects[assign.subject_id]
        grp = groups[assign.group_id]
        for idx in range(subj.weekly_sessions):
            fixed = assign.fixed_slots[idx] if idx < len(assign.fixed_slots) else None
            sessions.append(
                SessionVariable(
                    session_id=f"{assign.id}_S{idx + 1}",
                    assignment_id=assign.id,
                    session_index=idx + 1,
                    teacher_id=assign.teacher_id,
                    subject_id=assign.subject_id,
                    group_id=assign.group_id,
                    department=subj.department,
                    duration=subj.session_duration,
                    room_type=subj.room_type,
                    student_count=grp.student_count,
                    fixed_slot=fixed,
                )
            )
    return sessions


def _is_slot_valid_for_session(
    problem: ProblemDataset,
    session: SessionVariable,
    day: int,
    start_period: int,
    room_id: str,
) -> bool:
    """Check all unary hard constraints for assigning a session to (day, start_period, room_id)."""
    tc = problem.time_config
    if day < 0 or day >= len(tc.days):
        return False
    if start_period < 0 or start_period + session.duration > tc.periods_per_day:
        return False

    breaks = set(tc.break_periods)
    occupied = range(start_period, start_period + session.duration)
    if any(p in breaks for p in occupied):
        return False

    teachers = problem.teacher_map()
    teacher = teachers.get(session.teacher_id)
    if teacher is None:
        return False
    unavail = set(teacher.unavailable_slots)
    if any((day, p) in unavail for p in occupied):
        return False

    rooms = problem.room_map()
    room = rooms.get(room_id)
    if room is None:
        return False
    if room.capacity < session.student_count:
        return False
    if room.room_type != session.room_type:
        return False

    return True


def compute_valid_domains(
    problem: ProblemDataset,
    sessions: list[SessionVariable],
) -> dict[str, list[DomainValue]]:
    """Precompute valid (day, start_period, room_id) domain values for every session."""
    tc = problem.time_config
    domains: dict[str, list[DomainValue]] = {}

    for session in sessions:
        if session.fixed_slot is not None:
            d, p, r = session.fixed_slot
            domains[session.session_id] = (
                [(d, p, r)] if _is_slot_valid_for_session(problem, session, d, p, r) else []
            )
            continue

        valid: list[DomainValue] = []
        eligible_rooms = [
            r
            for r in problem.classrooms
            if r.capacity >= session.student_count and r.room_type == session.room_type
        ]
        for day in range(len(tc.days)):
            for start_p in range(tc.periods_per_day - session.duration + 1):
                for room in eligible_rooms:
                    if _is_slot_valid_for_session(problem, session, day, start_p, room.id):
                        valid.append((day, start_p, room.id))
        domains[session.session_id] = valid

    return domains


def analyze_infeasibility(
    problem: ProblemDataset,
    sessions: list[SessionVariable] | None = None,
    domains: dict[str, list[DomainValue]] | None = None,
) -> list[str]:
    """Detect mathematical and resource-capacity reasons why a problem may be infeasible."""
    if sessions is None:
        sessions = expand_sessions(problem)
    if domains is None:
        domains = compute_valid_domains(problem, sessions)

    reasons: list[str] = []
    tc = problem.time_config
    teaching_periods = tc.teaching_periods()
    total_slots_per_week = len(tc.days) * len(teaching_periods)
    teachers = problem.teacher_map()
    groups = problem.group_map()
    subjects = problem.subject_map()

    # 1. Empty domains
    for s in sessions:
        if not domains.get(s.session_id):
            subj_name = subjects[s.subject_id].name if s.subject_id in subjects else s.subject_id
            grp_name = groups[s.group_id].name if s.group_id in groups else s.group_id
            matching_rooms = [
                r
                for r in problem.classrooms
                if r.room_type == s.room_type and r.capacity >= s.student_count
            ]
            if not matching_rooms:
                reasons.append(
                    f"No classroom of type '{s.room_type}' has capacity >= {s.student_count} "
                    f"for {subj_name} ({grp_name})."
                )
            elif s.fixed_slot is not None:
                reasons.append(
                    f"Fixed slot {s.fixed_slot} for {subj_name} ({grp_name}) violates room, "
                    f"break, or teacher availability constraints."
                )
            else:
                reasons.append(
                    f"Session {s.session_id} ({subj_name}, duration {s.duration}) has 0 valid "
                    f"time-slot/room assignments."
                )

    # 2. Teacher demand vs availability
    teacher_periods: dict[str, int] = defaultdict(int)
    for s in sessions:
        teacher_periods[s.teacher_id] += s.duration
    for tid, required in teacher_periods.items():
        teacher = teachers.get(tid)
        if teacher is None:
            reasons.append(f"Unknown teacher ID '{tid}' referenced in assignments.")
            continue
        unavail_teaching = sum(
            1 for (d, p) in set(teacher.unavailable_slots) if p in teaching_periods and 0 <= d < len(tc.days)
        )
        available = total_slots_per_week - unavail_teaching
        if required > available:
            reasons.append(
                f"Professor {teacher.name} ({tid}) must teach {required} periods, "
                f"but is only available for {available} periods."
            )

    # 3. Student group demand vs weekly teaching slots
    group_periods: dict[str, int] = defaultdict(int)
    for s in sessions:
        group_periods[s.group_id] += s.duration
    for gid, required in group_periods.items():
        if required > total_slots_per_week:
            grp_name = groups[gid].name if gid in groups else gid
            reasons.append(
                f"Student group {grp_name} ({gid}) requires {required} periods/week, "
                f"exceeding the {total_slots_per_week} available weekly slots."
            )

    # 4. Room-type capacity across the week
    room_type_demand: dict[str, int] = defaultdict(int)
    for s in sessions:
        room_type_demand[s.room_type] += s.duration
    room_type_supply: dict[str, int] = defaultdict(int)
    for r in problem.classrooms:
        room_type_supply[r.room_type] += total_slots_per_week
    for rtype, demand in room_type_demand.items():
        supply = room_type_supply.get(rtype, 0)
        if demand > supply:
            reasons.append(
                f"Room type '{rtype}' requires {demand} period-slots/week, "
                f"but only {supply} period-slots are available across matching rooms."
            )

    # 5. Fixed-slot conflicts
    fixed_sessions = [s for s in sessions if s.fixed_slot is not None]
    for i, s1 in enumerate(fixed_sessions):
        d1, p1, r1 = s1.fixed_slot  # type: ignore[misc]
        occ1 = set(range(p1, p1 + s1.duration))
        for s2 in fixed_sessions[i + 1 :]:
            d2, p2, r2 = s2.fixed_slot  # type: ignore[misc]
            if d1 != d2:
                continue
            occ2 = set(range(p2, p2 + s2.duration))
            if not (occ1 & occ2):
                continue
            if s1.teacher_id == s2.teacher_id:
                reasons.append(
                    f"Fixed sessions {s1.session_id} and {s2.session_id} double-book teacher {s1.teacher_id}."
                )
            if s1.group_id == s2.group_id:
                reasons.append(
                    f"Fixed sessions {s1.session_id} and {s2.session_id} double-book group {s1.group_id}."
                )
            if r1 == r2:
                reasons.append(
                    f"Fixed sessions {s1.session_id} and {s2.session_id} double-book room {r1}."
                )

    return reasons
