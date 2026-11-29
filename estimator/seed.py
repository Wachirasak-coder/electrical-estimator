from datetime import date

from estimator.constants import DEFAULT_CATEGORIES
from estimator.db import create_project, insert_row


def seed_sample(conn, today=None):
    today = today or date.today()
    today_text = today.isoformat()
    project_id = create_project(conn, {
        "name": "อาคารสำนักงานตัวอย่าง",
        "client": "บริษัท ตัวอย่าง จำกัด",
        "bid_date": "2026-12-15",
        "location": "กรุงเทพมหานคร",
        "notes": "ตัวเลขทั้งหมดเป็นตัวอย่างสำหรับลองระบบ ไม่ใช่ราคาเสนอจริง",
        "is_sample": 1,
        "pricing_mode": "markup",
        "markup_compound": 0,
        "overhead_pct": "10",
        "risk_pct": "0",
        "contingency_pct": "5",
        "profit_pct": "10",
        "vat_pct": "7",
        "factor_f": "1.30",
        "labor_rate_per_hour": "250",
        "created_at": today_text,
    })
    categories = {}
    for index, (name, name_th) in enumerate(DEFAULT_CATEGORIES, start=1):
        categories[name] = insert_row(conn, "category", {
            "project_id": project_id,
            "name": name,
            "name_th": name_th,
            "sort_order": index,
        })
    insert_row(conn, "document", {
        "project_id": project_id,
        "doc_type": "BOQ",
        "title": "บัญชีปริมาณตัวอย่าง",
        "revision": "A",
        "notes": "ไม่มีไฟล์แนบ เป็นข้อมูลตัวอย่าง",
    })
    drawing_id = insert_row(conn, "drawing", {
        "project_id": project_id,
        "number": "E-001",
        "title": "แบบไฟฟ้าแสงสว่าง",
        "revision": "A",
        "draw_date": "2026-11-01",
        "legend_note": "สัญลักษณ์ตามตำนานแบบ",
        "conflict_note": "จำนวนโคมในตารางกับแปลนไม่ตรงกัน",
    })
    insert_row(conn, "rfi", {
        "project_id": project_id,
        "drawing_id": drawing_id,
        "question": "ขอทราบจำนวนโคมไฟชั้น 2 ที่ใช้จริง",
        "status": "open",
        "answer": "",
    })
    for item in (
        {"description": "เดินสายและติดตั้งดวงโคมตามแบบ", "in_scope": 1, "responsible": "เรา"},
        {"description": "จัดหาและติดตั้งตู้ MDB", "in_scope": 1, "responsible": "เรา"},
        {
            "description": "ค่าธรรมเนียมการไฟฟ้านครหลวง",
            "in_scope": 0,
            "responsible": "ลูกค้า",
            "is_exclusion": 1,
        },
        {
            "description": "ราคาไม่รวมงานฝ้าและทาสี",
            "in_scope": 1,
            "responsible": "เรา",
            "is_clarification": 1,
        },
    ):
        insert_row(conn, "scope_item", {"project_id": project_id, "condition_text": "", "is_exclusion": 0, "is_clarification": 0, **item})
    lines = [
        {
            "category": "Lighting",
            "description": "สาย THW 2.5 ตร.มม.",
            "unit": "ม.",
            "quantity": "1000",
            "material_code": "THW-2.5",
            "waste_pct": "15",
            "makeup_qty": "0",
            "labor_mode": "manhour",
            "labor_unit": "0.04",
            "difficulty": "1",
            "floor_zone": "ชั้น 1-4",
            "ref_drawing": "E-001",
        },
        {
            "category": "Lighting",
            "description": "โคมไฟ LED 36W",
            "unit": "ชุด",
            "quantity": "80",
            "material_code": "LED-36",
            "waste_pct": "5",
            "makeup_qty": "0",
            "labor_mode": "per_unit",
            "labor_unit": "150",
            "difficulty": "1.1",
            "floor_zone": "ชั้น 1-4",
            "ref_drawing": "E-001",
        },
        {
            "category": "Main Distribution",
            "description": "สาย feeder 185 ตร.มม.",
            "unit": "ม.",
            "quantity": "40",
            "material_code": "FEED-185",
            "waste_pct": "10",
            "makeup_qty": "2",
            "labor_mode": "manhour",
            "labor_unit": "0.5",
            "difficulty": "1.2",
            "floor_zone": "ห้องไฟฟ้า",
            "ref_drawing": "E-010",
        },
        {
            "category": "Fire Alarm",
            "description": "อุปกรณ์ตรวจจับควัน",
            "unit": "ชุด",
            "quantity": "20",
            "material_code": "SMK-01",
            "waste_pct": "5",
            "makeup_qty": "0",
            "labor_mode": "per_unit",
            "labor_unit": "200",
            "difficulty": "1",
            "floor_zone": "ทุกชั้น",
            "ref_drawing": "FA-001",
        },
    ]
    for line in lines:
        category = line.pop("category")
        insert_row(conn, "takeoff_line", {
            "project_id": project_id,
            "category_id": categories[category],
            "formula": "",
            "taken_by": "ตัวอย่าง",
            "taken_date": today_text,
            **line,
        })
    supplier_a = insert_row(conn, "supplier", {"project_id": project_id, "name": "ร้านตัวอย่าง ก"})
    supplier_b = insert_row(conn, "supplier", {"project_id": project_id, "name": "ร้านตัวอย่าง ข"})
    quotes = [
        ("THW-2.5", "สาย THW 2.5 ตร.มม.", "ม.", supplier_a, "12", "0", today_text, 1),
        ("THW-2.5", "สาย THW 2.5 ตร.มม.", "ม.", supplier_b, "15", "0", today_text, 0),
        ("LED-36", "โคมไฟ LED 36W", "ชุด", supplier_a, "850", "5", today_text, 1),
        ("LED-36", "โคมไฟ LED 36W ราคาเก่า", "ชุด", supplier_b, "900", "0", "2020-01-01", 0),
        ("FEED-185", "สาย feeder 185 ตร.มม.", "ม.", supplier_a, "450", "0", today_text, 1),
        ("SMK-01", "อุปกรณ์ตรวจจับควัน", "ชุด", supplier_a, "700", "0", today_text, 1),
    ]
    for code, description, unit, supplier_id, price, discount, quote_date, selected in quotes:
        insert_row(conn, "price_quote", {
            "project_id": project_id,
            "material_code": code,
            "description": description,
            "unit": unit,
            "supplier_id": supplier_id,
            "unit_price": price,
            "discount_pct": discount,
            "quote_date": quote_date,
            "selected": selected,
            "notes": "",
        })
    insert_row(conn, "equipment_line", {
        "project_id": project_id,
        "category_id": None,
        "description": "เช่านั่งร้าน",
        "amount": "15000",
    })
    insert_row(conn, "indirect_cost", {"project_id": project_id, "description": "ผู้ควบคุมงาน", "amount": "20000"})
    insert_row(conn, "indirect_cost", {"project_id": project_id, "description": "ขนส่ง", "amount": "5000"})
    insert_row(conn, "risk_item", {
        "project_id": project_id,
        "category_id": categories["Main Distribution"],
        "description": "ราคาทองแดงผันผวน",
        "likelihood": 3,
        "impact": 4,
        "allowance": "10000",
        "mitigation": "ล็อกราคากับผู้ขายก่อนยื่นซอง",
    })
    return project_id
