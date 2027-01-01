"""CSV and multi-sheet Excel timetable export utilities."""

from __future__ import annotations

import io

import pandas as pd

from core.models import ProblemDataset, TimetableSolution
from utils.visualization import build_timetable_grid, solution_to_dataframe


def export_solution_csv(problem: ProblemDataset, solution: TimetableSolution) -> bytes:
    """Export the flat schedule table as UTF-8 CSV bytes."""
    df = solution_to_dataframe(problem, solution)
    return df.to_csv(index=False).encode("utf-8")


def export_solution_excel(problem: ProblemDataset, solution: TimetableSolution) -> bytes:
    """Export a formatted multi-sheet Excel workbook (All, By Group, By Teacher, By Room)."""
    buf = io.BytesIO()
    flat_df = solution_to_dataframe(problem, solution)

    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        flat_df.to_excel(writer, sheet_name="All Sessions", index=False)

        # Student Group grids
        row_cursor = 0
        sheet_name = "By Student Group"
        for grp in problem.student_groups:
            grid = build_timetable_grid(problem, solution, "Student Group", grp.id)
            pd.DataFrame([[f"Student Group: {grp.name}"]]).to_excel(
                writer, sheet_name=sheet_name, startrow=row_cursor, header=False, index=False
            )
            grid.to_excel(writer, sheet_name=sheet_name, startrow=row_cursor + 1)
            row_cursor += len(grid) + 4

        # Professor grids
        row_cursor = 0
        sheet_name = "By Professor"
        for teacher in problem.teachers:
            grid = build_timetable_grid(problem, solution, "Professor", teacher.id)
            pd.DataFrame([[f"Professor: {teacher.name}"]]).to_excel(
                writer, sheet_name=sheet_name, startrow=row_cursor, header=False, index=False
            )
            grid.to_excel(writer, sheet_name=sheet_name, startrow=row_cursor + 1)
            row_cursor += len(grid) + 4

        # Classroom grids
        row_cursor = 0
        sheet_name = "By Classroom"
        for room in problem.classrooms:
            grid = build_timetable_grid(problem, solution, "Classroom", room.id)
            pd.DataFrame([[f"Classroom: {room.name} ({room.room_type})"]]).to_excel(
                writer, sheet_name=sheet_name, startrow=row_cursor, header=False, index=False
            )
            grid.to_excel(writer, sheet_name=sheet_name, startrow=row_cursor + 1)
            row_cursor += len(grid) + 4

    buf.seek(0)
    return buf.getvalue()
