DEFAULT_CATEGORIES = [
    ("Main Distribution", "ระบบจ่ายไฟหลัก"),
    ("Lighting", "แสงสว่าง"),
    ("Receptacle", "เต้ารับ"),
    ("Power", "โหลดกำลัง"),
    ("Grounding", "กราวด์"),
    ("Communication", "สื่อสาร"),
    ("Fire Alarm", "สัญญาณเพลิง"),
]

DOC_TYPES = ["แบบ", "Spec", "BOQ", "TOR", "อื่นๆ"]
RESPONSIBLE = ["เรา", "ลูกค้า", "ผู้รับเหมาอื่น"]
LABOR_MODES = [("manhour", "ชั่วโมงต่อหน่วย"), ("per_unit", "บาทต่อหน่วย")]
STATUSES = ["Draft", "Review", "Approved", "Sent"]
STATUS_TH = {
    "Draft": "ร่าง",
    "Review": "รอตรวจ",
    "Approved": "อนุมัติ",
    "Sent": "ส่งแล้ว",
}
CHECKS = [
    ("scope_ok", "ตรวจขอบเขตแล้ว"),
    ("drawing_ok", "ตรวจแบบและ RFI แล้ว"),
    ("price_ok", "ตรวจราคาแล้ว"),
    ("labor_ok", "ตรวจค่าแรงแล้ว"),
    ("risk_ok", "ตรวจความเสี่ยงแล้ว"),
    ("exclusion_ok", "ข้อยกเว้นอยู่ในใบเสนอราคา"),
]
STEP_LABELS = [
    (1, "รับเอกสาร"),
    (2, "ขอบเขตงาน"),
    (3, "ตรวจแบบและ RFI"),
    (4, "หมวดงาน"),
    (5, "ถอดปริมาณ"),
    (6, "วัสดุและราคา"),
    (7, "ค่าแรง"),
    (8, "สรุปต้นทุน"),
    (9, "ความเสี่ยงและราคาขาย"),
    (10, "ใบเสนอราคา"),
]
ALLOWED_UPLOADS = {".pdf", ".png", ".jpg", ".jpeg", ".xlsx", ".xls", ".csv", ".doc", ".docx", ".dwg", ".zip"}
PRICE_MAX_AGE_DAYS = 90
