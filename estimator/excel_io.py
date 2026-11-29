from io import BytesIO

from openpyxl import Workbook, load_workbook

from estimator.calc import fmt_money, fmt_qty, normalize

IMPORT_HEADERS = [
    "หมวด", "รายการ", "หน่วย", "จำนวน", "รหัสวัสดุ", "ของเผื่อ%", "เผื่อเข้าตู้",
    "ชั้น/โซน", "อ้างอิงแบบ", "โหมดแรง", "แรงต่อหน่วย", "ความยาก", "สูตร",
]

HEADER_KEYS = {
    "หมวด": "category",
    "รายการ": "description",
    "หน่วย": "unit",
    "จำนวน": "quantity",
    "รหัสวัสดุ": "material_code",
    "ของเผื่อ%": "waste_pct",
    "เผื่อ%": "waste_pct",
    "เผื่อเข้าตู้": "makeup_qty",
    "ชั้น/โซน": "floor_zone",
    "อ้างอิงแบบ": "ref_drawing",
    "โหมดแรง": "labor_mode",
    "แรงต่อหน่วย": "labor_unit",
    "ความยาก": "difficulty",
    "สูตร": "formula",
}


def _workbook_bytes(workbook):
    buffer = BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def template_workbook():
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "ถอดปริมาณ"
    sheet.append(IMPORT_HEADERS)
    sheet.append(["Lighting", "ตัวอย่างรายการ", "ม.", 10, "CODE-1", 5, 0, "ชั้น 1", "E-001", "ชั่วโมงต่อหน่วย", 0.1, 1, ""])
    return _workbook_bytes(workbook)


def _mode(value):
    text = str(value or "").strip()
    if text in {"per_unit", "บาท", "บาทต่อหน่วย"}:
        return "per_unit"
    return "manhour"


def parse_boq(file_bytes):
    workbook = load_workbook(BytesIO(file_bytes), data_only=True)
    sheet = workbook.active
    rows = list(sheet.iter_rows(values_only=True))
    if not rows:
        raise ValueError("ไฟล์ว่าง")
    headers = [str(cell).strip() if cell is not None else "" for cell in rows[0]]
    keys = [HEADER_KEYS.get(header) for header in headers]
    if "description" not in keys or "quantity" not in keys:
        raise ValueError("ต้องมีคอลัมน์ รายการ และ จำนวน")
    parsed = []
    for raw in rows[1:]:
        if raw is None or all(cell is None or str(cell).strip() == "" for cell in raw):
            continue
        item = {
            "category": "",
            "description": "",
            "unit": "",
            "quantity": "0",
            "material_code": "",
            "waste_pct": "0",
            "makeup_qty": "0",
            "floor_zone": "",
            "ref_drawing": "",
            "labor_mode": "manhour",
            "labor_unit": "0",
            "difficulty": "1",
            "formula": "",
        }
        for key, cell in zip(keys, raw):
            if key is None or cell is None:
                continue
            item[key] = str(cell).strip()
        if not item["description"]:
            continue
        item["labor_mode"] = _mode(item["labor_mode"])
        for number_key in ("quantity", "waste_pct", "makeup_qty", "labor_unit", "difficulty"):
            if item[number_key] == "":
                item[number_key] = "0" if number_key != "difficulty" else "1"
            item[number_key] = normalize(item[number_key])
        parsed.append(item)
    if not parsed:
        raise ValueError("ไม่พบรายการในไฟล์")
    return parsed


def _write_sheet(workbook, title, headers, data_rows):
    sheet = workbook.active if workbook.active.title == "Sheet" and workbook.active.max_row == 1 and workbook.active["A1"].value is None else workbook.create_sheet(title)
    if sheet.title != title:
        sheet.title = title
    sheet.append(headers)
    for data in data_rows:
        sheet.append(data)
    return sheet


def quotation_workbook(snapshot):
    workbook = Workbook()
    totals = snapshot["totals"]
    summary_rows = [
        ["โครงการ", snapshot["project_name"]],
        ["ลูกค้า", snapshot["client"]],
        ["รุ่น", snapshot["version"]],
        ["สถานะ", snapshot["status"]],
        ["โหมดราคา", "Factor F" if snapshot["pricing_mode"] == "factor_f" else "บวกเปอร์เซ็นต์"],
        ["ค่าวัสดุ", fmt_money(totals["material_total"])],
        ["ค่าแรง", fmt_money(totals["labor_total"])],
        ["เครื่องจักร", fmt_money(totals["equipment_total"])],
        ["ทางอ้อม", fmt_money(totals["indirect_total"])],
        ["ต้นทุนรวม", fmt_money(totals["cost_total"])],
        ["ค่าเผื่อความเสี่ยง", fmt_money(totals["risk_allowance"])],
        ["ราคาก่อน VAT", fmt_money(totals["active_before_vat"])],
        ["VAT", fmt_money(totals["active_vat"])],
        ["ราคารวม", fmt_money(totals["active_grand"])],
    ]
    sheet = workbook.active
    sheet.title = "สรุปราคา"
    for row in summary_rows:
        sheet.append(row)
    boq = workbook.create_sheet("BOQ")
    boq.append(["หมวด", "รายการ", "หน่วย", "จำนวน", "ปริมาณสั่งซื้อ", "รหัสวัสดุ", "ค่าวัสดุ", "ค่าแรง"])
    for line in snapshot["lines"]:
        boq.append([
            line["category"], line["description"], line["unit"], fmt_qty(line["quantity"]),
            fmt_qty(line["order_qty"]), line["material_code"], fmt_money(line["material_cost"]),
            fmt_money(line["labor_cost"]),
        ])
    scope = workbook.create_sheet("ขอบเขต")
    scope.append(["รายการ", "ในขอบเขต", "ผู้รับผิดชอบ", "ข้อยกเว้น", "คำชี้แจง", "เงื่อนไข"])
    for item in snapshot["scopes"]:
        scope.append([
            item["description"], "ใช่" if item["in_scope"] else "ไม่", item["responsible"],
            "ใช่" if item["is_exclusion"] else "", "ใช่" if item["is_clarification"] else "",
            item["condition_text"],
        ])
    return _workbook_bytes(workbook)
