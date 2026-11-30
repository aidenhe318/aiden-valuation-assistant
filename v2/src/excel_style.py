"""统一的 Excel 紧凑居中格式；只调整展示，不改变公式、数值或隐藏状态。"""

from __future__ import annotations

from copy import copy
import math
import unicodedata

from openpyxl.styles import Alignment
from openpyxl.utils import get_column_letter

BODY_ROW_HEIGHT = 18.5
TITLE_ROW_HEIGHT = 24.5
MAX_COLUMN_WIDTH = 40.0
MIN_COLUMN_WIDTH = 9.0


def _display_width(value: object) -> int:
    """按东亚宽字符估算内容宽度，避免中文列被系统性压窄。"""
    text = "" if value is None else str(value)
    return sum(2 if unicodedata.east_asian_width(char) in {"W", "F"} else 1 for char in text)


def _fit_columns(sheet, title_rows: set[int], header_rows: set[int]) -> None:
    """正文优先适配内容；表头允许换行，不为长表头无限加宽。"""
    merged_cells = {
        coordinate
        for merged in sheet.merged_cells.ranges
        for coordinate in merged.cells
    }
    for column in range(1, sheet.max_column + 1):
        body_width = 0
        header_width = 0
        for row in range(1, sheet.max_row + 1):
            cell = sheet.cell(row, column)
            if cell.value is None or cell.coordinate in merged_cells or row in title_rows:
                continue
            width = _display_width(cell.value) + 2
            if row in header_rows:
                header_width = max(header_width, min(width, 24.0))
            else:
                body_width = max(body_width, width)
        width = min(max(MIN_COLUMN_WIDTH, body_width, header_width), MAX_COLUMN_WIDTH)
        sheet.column_dimensions[get_column_letter(column)].width = width


def _fit_row_heights(sheet, title_rows: set[int], header_rows: set[int]) -> None:
    """默认单行 18.5；长说明按约 16.5/额外行加高，标题固定 24.5。"""
    merged_widths = {
        (merged.min_row, merged.min_col): sum(
            sheet.column_dimensions[get_column_letter(column)].width or MIN_COLUMN_WIDTH
            for column in range(merged.min_col, merged.max_col + 1)
        )
        for merged in sheet.merged_cells.ranges
    }
    for row in range(1, sheet.max_row + 1):
        if row in title_rows:
            sheet.row_dimensions[row].height = TITLE_ROW_HEIGHT
            continue
        if row in header_rows:
            sheet.row_dimensions[row].height = BODY_ROW_HEIGHT
            continue
        lines = 1
        for cell in sheet[row]:
            if cell.value is None:
                continue
            width = merged_widths.get(
                (cell.row, cell.column),
                sheet.column_dimensions[cell.column_letter].width or MIN_COLUMN_WIDTH,
            )
            lines = max(lines, math.ceil(_display_width(cell.value) / max(width - 2, 1)))
        sheet.row_dimensions[row].height = min(BODY_ROW_HEIGHT + 16.5 * (lines - 1), 101.0)


def apply_compact_centered_style(
    sheet,
    *,
    title_rows: tuple[int, ...] = (),
    header_rows: tuple[int, ...] = (1,),
) -> None:
    """应用居中、自动换行、紧凑行高列宽；默认关闭冻结和筛选。"""
    titles = set(title_rows)
    headers = set(header_rows)
    sheet.freeze_panes = None
    sheet.auto_filter.ref = None
    # 清除冻结窗格遗留选择状态，避免 Excel 在 Workbooks.Open 阶段拒绝文件。
    sheet.sheet_view.selection = []
    sheet.sheet_view.showGridLines = False

    for row in sheet.iter_rows():
        for cell in row:
            font = copy(cell.font)
            font.name = "Microsoft YaHei"
            font.size = 16 if cell.row in titles else 11 if cell.row in headers else 10
            cell.font = font
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

    _fit_columns(sheet, titles, headers)
    _fit_row_heights(sheet, titles, headers)
