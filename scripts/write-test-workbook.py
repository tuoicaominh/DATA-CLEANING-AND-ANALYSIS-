"""Export the test runner's results using only the Python standard library."""

import json
import re
import sys
from pathlib import Path
from xml.sax.saxutils import escape
from zipfile import ZIP_DEFLATED, ZipFile


SHEET_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
OFFICE_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PACKAGE_REL = "http://schemas.openxmlformats.org/package/2006/relationships"
CONTENT_NS = "http://schemas.openxmlformats.org/package/2006/content-types"
STATUS_STYLES = {"PASS": 2, "FAIL": 3, "PARTIAL": 4, "SKIP": 4, "NOT RUN": 5}


def xml_text(value):
    return escape(re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", str(value))[:32767])


def case_rows(steps):
    for step in steps:
        log = step["Log"]
        if step.get("Format") == "python":
            pattern = r"^(.+? \([^)]+\)) \.\.\. (ok|FAIL|ERROR|skipped.*|expected failure|unexpected success)$"
            for name, verdict in re.findall(pattern, log, re.MULTILINE):
                status = "PASS" if verdict == "ok" else "SKIP" if verdict.startswith(("skipped", "expected")) else "FAIL"
                yield [step["Name"], name, status, "", verdict if status != "PASS" else ""]
        if step.get("Format") == "node":
            pattern = r"^(ok|not ok) \d+ - ([^\n]+)\n((?: +[^\n]*\n)*)"
            for verdict, name, details in re.findall(pattern, log + "\n", re.MULTILINE):
                case, _, directive = name.partition(" # ")
                duration = re.search(r"duration_ms: ([\d.]+)", details)
                status = "SKIP" if directive.upper().startswith(("SKIP", "TODO")) else "PASS" if verdict == "ok" else "FAIL"
                yield [step["Name"], case, status, float(duration[1]) if duration else "", directive or details.strip() if status == "FAIL" else directive]


def worksheet(headers, rows, widths, status_column=None):
    end_column = chr(64 + len(headers))
    last_row = len(rows) + 1
    columns = "".join(f'<col min="{i}" max="{i}" width="{width}" customWidth="1"/>'
                      for i, width in enumerate(widths, 1))
    xml_rows = []
    for number, row in enumerate([headers, *rows], 1):
        cells = []
        for column, value in enumerate(row):
            reference = f"{chr(65 + column)}{number}"
            style = 1 if number == 1 else STATUS_STYLES.get(value, 0) if column == status_column else 0
            if isinstance(value, (int, float)):
                cells.append(f'<c r="{reference}" s="{style}"><v>{value}</v></c>')
            else:
                cells.append(f'<c r="{reference}" s="{style}" t="inlineStr"><is><t xml:space="preserve">{xml_text(value)}</t></is></c>')
        height = ' ht="24" customHeight="1"' if number == 1 else ""
        xml_rows.append(f'<row r="{number}"{height}>{"".join(cells)}</row>')
    return (
        f'<worksheet xmlns="{SHEET_NS}"><dimension ref="A1:{end_column}{last_row}"/>'
        '<sheetViews><sheetView showGridLines="0" workbookViewId="0">'
        '<pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/>'
        '</sheetView></sheetViews><sheetFormatPr defaultRowHeight="18"/>'
        f'<cols>{columns}</cols><sheetData>{"".join(xml_rows)}</sheetData>'
        f'<autoFilter ref="A1:{end_column}{last_row}"/></worksheet>'
    )


def styles():
    colors = ["203D57", "DDF3E4", "FCE0E1", "FFF0CA", "EDF0F4"]
    fills = "".join(f'<fill><patternFill patternType="solid"><fgColor rgb="FF{color}"/>'
                    '<bgColor indexed="64"/></patternFill></fill>' for color in colors)
    formats = "".join(f'<xf numFmtId="0" fontId="{int(index == 2)}" fillId="{index}" borderId="0" '
                      'xfId="0" applyFill="1" applyAlignment="1"><alignment vertical="center"/></xf>'
                      for index in range(2, 7))
    return (
        f'<styleSheet xmlns="{SHEET_NS}"><fonts count="2">'
        '<font><sz val="11"/><name val="Calibri"/></font>'
        '<font><b/><sz val="11"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font></fonts>'
        '<fills count="7"><fill><patternFill patternType="none"/></fill>'
        f'<fill><patternFill patternType="gray125"/></fill>{fills}</fills>'
        '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
        '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
        '<cellXfs count="6"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
        f'{formats}</cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>'
        '</styleSheet>'
    )


def write_workbook(data, path):
    steps = data["steps"]
    sheets = [
        ("Tổng hợp", worksheet(
            ["Bước thực hiện", "Trạng thái", "Tổng ca", "Đạt", "Lỗi", "Bỏ qua", "Giây", "Mã thoát", "Bắt đầu lượt chạy"],
            [[*(step[key] for key in ("Name", "Status", "Total", "Passed", "Failed", "Skipped", "Seconds", "ExitCode")),
              data["started"]] for step in steps], [30, 15, 12, 10, 10, 12, 10, 12, 30], 1)),
        ("Chi tiết ca test", worksheet(
            ["Bộ kiểm thử", "Ca kiểm thử", "Trạng thái", "Thời gian (ms)", "Thông tin lỗi hoặc bỏ qua"],
            list(case_rows(steps)), [30, 108, 15, 19, 55], 2)),
        ("Nhật ký", worksheet(
            ["Bước thực hiện", "Dòng", "Nhật ký"],
            [[step["Name"], number, line] for step in steps
             for number, line in enumerate(step["Log"].splitlines(), 1)], [30, 10, 115])),
    ]
    sheet_refs = []
    worksheet_rels = []
    content_types = [
        ('/xl/workbook.xml', 'sheet.main'), ('/xl/styles.xml', 'styles'),
    ]
    temporary = path.with_suffix(".xlsx.tmp")
    try:
        with ZipFile(temporary, "w", ZIP_DEFLATED) as archive:
            for i, (name, content) in enumerate(sheets, 1):
                part = f"worksheets/sheet{i}.xml"
                sheet_refs.append(f'<sheet name="{escape(name)}" sheetId="{i}" r:id="rId{i}"/>')
                worksheet_rels.append(f'<Relationship Id="rId{i}" Type="{OFFICE_REL}/worksheet" Target="{part}"/>')
                content_types.append(("/xl/" + part, "worksheet"))
                archive.writestr("xl/" + part, content.encode("utf-8"))
            overrides = "".join(
                f'<Override PartName="{part}" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.{kind}+xml"/>'
                for part, kind in content_types
            )
            archive.writestr("[Content_Types].xml", (
                f'<Types xmlns="{CONTENT_NS}"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                f'<Default Extension="xml" ContentType="application/xml"/>{overrides}</Types>'
            ))
            archive.writestr("_rels/.rels", f'<Relationships xmlns="{PACKAGE_REL}"><Relationship Id="rId1" '
                             f'Type="{OFFICE_REL}/officeDocument" Target="xl/workbook.xml"/></Relationships>')
            archive.writestr("xl/workbook.xml", f'<workbook xmlns="{SHEET_NS}" xmlns:r="{OFFICE_REL}">'
                             f'<bookViews><workbookView/></bookViews><sheets>{"".join(sheet_refs)}</sheets></workbook>')
            archive.writestr("xl/_rels/workbook.xml.rels", f'<Relationships xmlns="{PACKAGE_REL}">'
                             f'{"".join(worksheet_rels)}<Relationship Id="styles" Type="{OFFICE_REL}/styles" '
                             'Target="styles.xml"/></Relationships>')
            archive.writestr("xl/styles.xml", styles())
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


if __name__ == "__main__":
    write_workbook(json.loads(sys.stdin.buffer.read().decode("utf-8-sig")), Path(sys.argv[1]))
