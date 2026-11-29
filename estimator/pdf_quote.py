from pathlib import Path

from fpdf import FPDF

from estimator.calc import fmt_money, fmt_qty
from estimator.constants import STATUS_TH

ROOT = Path(__file__).resolve().parent.parent


def _font_bytes_ok(path):
    try:
        size = Path(path).stat().st_size
        data = Path(path).read_bytes()[:4]
    except OSError:
        return False
    if size < 80000:
        return False
    return data.startswith(b"\x00\x01\x00\x00") or data.startswith((b"OTTO", b"true", b"ttcf"))


def font_candidates():
    return [
        ROOT / "fonts" / "NotoSansThai-Regular.ttf",
        Path(r"C:\Windows\Fonts\leelawui.ttf"),
        Path(r"C:\Windows\Fonts\leelawad.ttf"),
        Path(r"C:\Windows\Fonts\tahoma.ttf"),
        Path("/usr/share/fonts/truetype/noto/NotoSansThai-Regular.ttf"),
    ]


def load_pdf():
    errors = []
    for path in font_candidates():
        if not path.is_file() or not _font_bytes_ok(path):
            continue
        pdf = FPDF(format="A4")
        try:
            pdf.add_font("Thai", "", str(path))
        except Exception as exc:
            errors.append(f"{path.name}: {exc}")
            continue
        pdf.set_auto_page_break(auto=True, margin=15)
        pdf.set_margins(15, 15, 15)
        pdf.add_page()
        pdf.set_font("Thai", size=12)
        return pdf
    detail = "; ".join(errors) or "ไม่พบไฟล์ฟอนต์"
    raise RuntimeError(f"ไม่พบฟอนต์ภาษาไทยที่ใช้ทำ PDF ได้ ({detail})")


def _text(pdf, text, size=11, height=6, color=(20, 28, 40)):
    pdf.set_text_color(*color)
    pdf.set_font("Thai", size=size)
    width = pdf.w - pdf.l_margin - pdf.r_margin
    line = ""
    for char in str(text or ""):
        if char == "\n":
            pdf.cell(width, height, line, new_x="LMARGIN", new_y="NEXT")
            line = ""
            continue
        if pdf.get_string_width(line + char) > width:
            pdf.cell(width, height, line, new_x="LMARGIN", new_y="NEXT")
            line = char
        else:
            line += char
    pdf.cell(width, height, line, new_x="LMARGIN", new_y="NEXT")


def _row(pdf, values, widths, aligns):
    height = 7
    pdf.set_font("Thai", size=9)
    pdf.set_text_color(20, 28, 40)
    for value, width, align in zip(values, widths, aligns):
        pdf.cell(width, height, str(value), border=1, align=align, new_x="RIGHT", new_y="TOP")
    pdf.ln(height)


def build_pdf(snapshot):
    pdf = load_pdf()
    pdf.set_title("ใบเสนอราคางานระบบไฟฟ้า")
    if snapshot.get("is_sample"):
        _text(pdf, "เอกสารตัวอย่าง ไม่ใช่ใบเสนอราคาจริง", size=12, color=(150, 40, 40))
    _text(pdf, "ใบเสนอราคางานระบบไฟฟ้า", size=16, height=8)
    status = STATUS_TH.get(snapshot["status"], snapshot["status"])
    _text(pdf, f"โครงการ: {snapshot['project_name']}")
    _text(pdf, f"ลูกค้า: {snapshot['client']}    สถานที่: {snapshot['location']}")
    _text(pdf, f"วันยื่นซอง: {snapshot['bid_date']}    รุ่นที่ {snapshot['version']}    สถานะ: {status}")
    if snapshot.get("notes"):
        _text(pdf, f"หมายเหตุ: {snapshot['notes']}")
    _text(pdf, "ขอบเขตงาน", size=13, height=8)
    for item in snapshot["scopes"]:
        if item["is_exclusion"] or not item["in_scope"]:
            continue
        _text(pdf, f"- {item['description']} ({item['responsible']})")
    _text(pdf, "ข้อยกเว้น", size=13, height=8)
    exclusions = [item for item in snapshot["scopes"] if item["is_exclusion"] or not item["in_scope"]]
    if not exclusions:
        _text(pdf, "- ไม่มี")
    for item in exclusions:
        _text(pdf, f"- {item['description']}")
    clarifications = [item for item in snapshot["scopes"] if item["is_clarification"]]
    if clarifications:
        _text(pdf, "คำชี้แจง", size=13, height=8)
        for item in clarifications:
            _text(pdf, f"- {item['description']}")
    _text(pdf, "สรุปต้นทุนตามหมวด", size=13, height=8)
    widths = [54, 31, 31, 31, 33]
    _row(pdf, ["หมวด", "วัสดุ", "ค่าแรง", "เครื่องจักร", "รวม"], widths, ["L", "R", "R", "R", "R"])
    for row in snapshot["categories"]:
        _row(
            pdf,
            [
                row["name"],
                fmt_money(row["material"]),
                fmt_money(row["labor"]),
                fmt_money(row["equipment"]),
                fmt_money(row["direct"]),
            ],
            widths,
            ["L", "R", "R", "R", "R"],
        )
    totals = snapshot["totals"]
    mode = "งานราชการ Factor F" if snapshot["pricing_mode"] == "factor_f" else "บวก Overhead / Risk / Contingency / Profit"
    _text(pdf, f"โหมดราคา: {mode}", size=12, height=8)
    _text(pdf, f"ค่าวัสดุ {fmt_money(totals['material_total'])} บาท")
    _text(pdf, f"ค่าแรง {fmt_money(totals['labor_total'])} บาท")
    _text(pdf, f"เครื่องจักร/อุปกรณ์ {fmt_money(totals['equipment_total'])} บาท")
    _text(pdf, f"ค่าใช้จ่ายทางอ้อม {fmt_money(totals['indirect_total'])} บาท")
    _text(pdf, f"ต้นทุนรวมก่อนค่าเผื่อความเสี่ยง {fmt_money(totals['cost_total'])} บาท")
    _text(pdf, f"ค่าเผื่อความเสี่ยง {fmt_money(totals['risk_allowance'])} บาท")
    if snapshot["pricing_mode"] == "factor_f":
        _text(pdf, f"ฐานวัสดุ+ค่าแรง {fmt_money(totals['factor_base'])} x Factor F {snapshot['factor_f']} = {fmt_money(totals['factor_pure'])}")
    else:
        _text(
            pdf,
            "Markup "
            f"OH {snapshot['overhead_pct']}%  Risk {snapshot['risk_pct']}%  "
            f"Contingency {snapshot['contingency_pct']}%  Profit {snapshot['profit_pct']}%  "
            f"แบบ{'ทบต้น' if snapshot['markup_compound'] else 'รวมเปอร์เซ็นต์'}",
        )
        _text(pdf, f"ราคาหลังเปอร์เซ็นต์ {fmt_money(totals['after_markup'])} บาท")
    _text(pdf, f"ราคาก่อน VAT {fmt_money(totals['active_before_vat'])} บาท", size=12)
    _text(pdf, f"VAT {snapshot['vat_pct']}% = {fmt_money(totals['active_vat'])} บาท", size=12)
    _text(pdf, f"รวมทั้งสิ้น {fmt_money(totals['active_grand'])} บาท", size=14, height=8)
    open_rfis = [item for item in snapshot.get("rfis", []) if item.get("status") != "answered"]
    if open_rfis:
        _text(pdf, "RFI ที่ยังไม่ปิด", size=13, height=8)
        for item in open_rfis:
            _text(pdf, f"- {item['question']}")
    if snapshot.get("reviewer"):
        _text(pdf, f"ผู้ตรวจทาน: {snapshot['reviewer']}")
    _text(pdf, "ปริมาณถอดหลัก", size=13, height=8)
    for line in snapshot["lines"]:
        _text(
            pdf,
            f"- {line['category']} {line['description']} {fmt_qty(line['quantity'])} {line['unit']} "
            f"สั่งซื้อ {fmt_qty(line['order_qty'])} วัสดุ {fmt_money(line['material_cost'])} แรง {fmt_money(line['labor_cost'])}",
            size=9,
            height=5,
        )
    return bytes(pdf.output())
