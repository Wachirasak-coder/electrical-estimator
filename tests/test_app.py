import io
import json
import sqlite3

from openpyxl import Workbook, load_workbook
from pypdf import PdfReader

from estimator.app import create_app
from estimator.constants import CHECKS, DEFAULT_CATEGORIES


def make_client(tmp_path, seed=True):
    app = create_app(db_path=str(tmp_path / "app.db"), seed=seed, upload_dir=str(tmp_path / "uploads"))
    app.config["TESTING"] = True
    return app.test_client()


def test_sample_project_shows_hand_calculated_total(tmp_path):
    client = make_client(tmp_path)
    page = client.get("/p/1")
    html = page.get_data(as_text=True)
    assert page.status_code == 200
    assert "อาคารสำนักงานตัวอย่าง" in html
    assert "ทำแล้ว 9 จาก 10 ขั้น" in html
    assert "265,132.63" in html
    assert "219,669.93" in html
    assert "ราคาเก่า" in html
    for name, _thai in DEFAULT_CATEGORIES:
        assert name in html


def test_new_project_starts_with_seven_categories(tmp_path):
    client = make_client(tmp_path, seed=False)
    response = client.post("/projects", data={"name": "งานทดสอบ", "client": "ลูกค้าทดสอบ"}, follow_redirects=True)
    html = response.get_data(as_text=True)
    assert "งานทดสอบ" in html
    for name, _thai in DEFAULT_CATEGORIES:
        assert name in html


def test_formula_updates_quantity(tmp_path):
    client = make_client(tmp_path)
    db = sqlite3.connect(tmp_path / "app.db")
    category_id = db.execute("SELECT id FROM category WHERE name='Receptacle'").fetchone()[0]
    response = client.post("/p/1/takeoff", data={
        "category_id": category_id,
        "description": "รายการสูตร",
        "unit": "จุด",
        "quantity": "0",
        "formula": "12*8+4",
        "waste_pct": "0",
        "makeup_qty": "0",
        "labor_mode": "per_unit",
        "labor_unit": "0",
        "difficulty": "1",
    }, follow_redirects=True)
    assert "รายการสูตร" in response.get_data(as_text=True)
    stored = db.execute("SELECT quantity FROM takeoff_line WHERE description='รายการสูตร'").fetchone()[0]
    assert stored == "100"


def test_cannot_approve_until_checklist_is_complete(tmp_path):
    client = make_client(tmp_path)
    blocked = client.post("/p/1/quotations", data={"status": "Approved", "reviewer": "ผู้ตรวจ"}, follow_redirects=True)
    assert "ติ๊กตรวจทานครบ" in blocked.get_data(as_text=True)
    assert "รุ่น 1" not in blocked.get_data(as_text=True)
    data = {key: "1" for key, _label in CHECKS}
    data.update({"status": "Approved", "reviewer": "ผู้ตรวจตัวอย่าง"})
    approved = client.post("/p/1/quotations", data=data, follow_redirects=True)
    html = approved.get_data(as_text=True)
    assert "อนุมัติ" in html
    assert "265,132.63" in html


def test_quotation_pdf_and_excel_keep_snapshot(tmp_path):
    client = make_client(tmp_path)
    data = {key: "1" for key, _label in CHECKS}
    data.update({"status": "Draft", "reviewer": "ผู้ตรวจตัวอย่าง"})
    client.post("/p/1/quotations", data=data)
    pdf = client.get("/p/1/quotations/1.pdf")
    assert pdf.status_code == 200
    assert pdf.data.startswith(b"%PDF")
    text = "\n".join(page.extract_text() or "" for page in PdfReader(io.BytesIO(pdf.data)).pages)
    assert "อาคารสำนักงานตัวอย่าง" in text
    assert "265,132.63" in text
    sheet = load_workbook(io.BytesIO(client.get("/p/1/quotations/1.xlsx").data))["สรุปราคา"]
    values = [cell.value for row in sheet.iter_rows() for cell in row]
    assert "265,132.63" in values

    client.post("/p/1/quotes", data={
        "material_code": "THW-2.5",
        "description": "ราคาใหม่",
        "unit": "ม.",
        "unit_price": "1000",
        "discount_pct": "0",
        "quote_date": "2026-11-29",
        "use_price": "1",
    })
    page = client.get("/p/1").get_data(as_text=True)
    assert "รุ่น 1 · ร่าง · 265,132.63 บาท" in page
    assert page.split('id="grand-total">')[1].split("<")[0] != "265,132.63"
    db = sqlite3.connect(tmp_path / "app.db")
    snapshot = json.loads(db.execute("SELECT snapshot_json FROM quotation WHERE id=1").fetchone()[0])
    assert snapshot["totals"]["active_grand"] == "265132.63"


def test_excel_import_and_file_upload(tmp_path):
    client = make_client(tmp_path)
    book = Workbook()
    sheet = book.active
    sheet.append(["หมวด", "รายการ", "หน่วย", "จำนวน", "รหัสวัสดุ", "ของเผื่อ%", "เผื่อเข้าตู้", "ชั้น/โซน", "อ้างอิงแบบ", "โหมดแรง", "แรงต่อหน่วย", "ความยาก", "สูตร"])
    sheet.append(["Lighting", "สายทดสอบ", "ม.", 10, "TEST-1", 0, 0, "ชั้น 1", "E-009", "บาทต่อหน่วย", 20, 1, ""])
    payload = io.BytesIO()
    book.save(payload)
    imported = client.post("/p/1/takeoff/import", data={"file": (io.BytesIO(payload.getvalue()), "boq.xlsx")}, follow_redirects=True)
    assert "สายทดสอบ" in imported.get_data(as_text=True)
    uploaded = client.post(
        "/p/1/documents",
        data={"doc_type": "แบบ", "title": "แบบทดสอบ", "file": (io.BytesIO(b"%PDF-1.4 test"), "note.pdf")},
        follow_redirects=True,
    )
    assert "แบบทดสอบ" in uploaded.get_data(as_text=True)
    rejected = client.post(
        "/p/1/documents",
        data={"doc_type": "อื่นๆ", "title": "ไฟล์ต้องห้าม", "file": (io.BytesIO(b"MZ"), "bad.exe")},
        follow_redirects=True,
    )
    assert "ชนิดไฟล์นี้ไม่รองรับ" in rejected.get_data(as_text=True)


def test_factor_f_mode_becomes_the_quote_total(tmp_path):
    client = make_client(tmp_path)
    response = client.post("/p/1/pricing", data={
        "pricing_mode": "factor_f",
        "overhead_pct": "10",
        "risk_pct": "0",
        "contingency_pct": "5",
        "profit_pct": "10",
        "vat_pct": "7",
        "factor_f": "1.30",
        "labor_rate_per_hour": "250",
    }, follow_redirects=True)
    html = response.get_data(as_text=True)
    assert html.split('id="grand-total">')[1].startswith("219,669.93")
