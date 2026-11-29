# Electrical Estimator — สเปกโปรแกรมประมาณราคางานระบบไฟฟ้า

เป้าหมาย: โปรแกรมช่วย Estimator ทำครบ 10 ขั้นตอน ตั้งแต่รับเอกสารถึงออกใบเสนอราคา
ไม่ใช่แค่ถอดปริมาณ แต่ต้องตรวจ Scope, คำนวณต้นทุน และประเมินความเสี่ยงได้

## 1. Workflow 10 ขั้นตอน → โมดูลในโปรแกรม

| # | ขั้นตอน | โมดูล / หน้าจอ | ข้อมูลหลักที่เก็บ |
|---|---|---|---|
| 1 | รับเอกสารโครงการ | Project & Documents | ชื่อโครงการ, ลูกค้า, วันยื่นซอง, ไฟล์แบบ/Spec/BOQ/TOR (แนบไฟล์ + ประเภท + Revision) |
| 2 | ศึกษาขอบเขตงาน | Scope Checklist | รายการ Scope: ใน/นอกขอบเขต, ผู้รับผิดชอบ (เรา/ลูกค้า/ผู้รับเหมาอื่น), เงื่อนไข, Exclusions, Clarifications |
| 3 | ตรวจสอบแบบ | Drawing Register & RFI | เลขแบบ, Rev, วันที่, Legend, Note, ข้อขัดแย้งแบบ-Spec-BOQ → สร้าง RFI/คำถามชี้แจง |
| 4 | แบ่งหมวดงาน | Work Breakdown | หมวดเริ่มต้น: Main Distribution, Lighting, Receptacle, Power, Grounding, Communication, Fire Alarm (เพิ่มเองได้ เช่น Lightning Protection, CCTV, Security) |
| 5 | ถอดปริมาณ | Takeoff Sheet | ต่อรายการ: หมวด, อ้างอิงแบบ/ชั้น/โซน, รายการ, หน่วย, จำนวน (นับ) หรือระยะ (ม.), สูตรคำนวณ, ผู้ถอด, วันที่ |
| 6 | จัดทำ Material List | Material List | รวมจาก Takeoff ตามรหัสวัสดุ + % Waste ต่อประเภท + Make-up สายเข้าตู้ → ปริมาณสั่งซื้อ |
| 7 | สืบราคาวัสดุ | Price Book & Quotes | ราคาต่อ Supplier, วันที่ราคา, ส่วนลด, Price List, ใบเสนอราคา; เลือกราคาที่ใช้; เตือนราคาเก่า |
| 8 | คำนวณค่าแรง | Labor | Labor Unit (ชม./หน่วย) หรือ ค่าแรงต่อหน่วย (บาท/หน่วย), อัตราค่าแรง/ชม., Difficulty Factor (ความสูง, พื้นที่จำกัด, ทำงานกลางคืน, อาคารเปิดใช้งาน) |
| 9 | สรุปต้นทุน | Cost Summary | Material + Labor + Equipment (เช่าเครื่องมือ/นั่งร้าน/ลิฟต์) + Indirect (ผู้ควบคุมงาน, ที่พัก, ขนส่ง, ประกัน, Bond) แยกตามหมวด |
| 10 | กำหนดราคาขาย | Pricing & Quotation | Overhead %, Risk %, Contingency %, Profit %, VAT 7%; ทางเลือก Factor F (งานราชการ); ตรวจทาน (Checklist + ผู้อนุมัติ) → ออกใบเสนอราคา PDF/Excel |

## 2. สูตรคำนวณหลัก

```
ปริมาณสั่งซื้อ      = ปริมาณถอด × (1 + Waste%) + Make-up
ค่าวัสดุ            = ปริมาณสั่งซื้อ × ราคาต่อหน่วย × (1 − ส่วนลด%)
Man-hour           = ปริมาณถอด × Labor Unit × Difficulty Factor
ค่าแรง              = Man-hour × อัตราค่าแรงต่อชั่วโมง
                    (หรือ ปริมาณถอด × ค่าแรงต่อหน่วย × Difficulty Factor)
ต้นทุนทางตรง        = วัสดุ + ค่าแรง + เครื่องจักร/อุปกรณ์
ต้นทุนรวม           = ต้นทุนทางตรง + Indirect Cost
ราคาขายก่อน VAT     = ต้นทุนรวม × (1 + Overhead% + Risk% + Contingency% + Profit%)
                    (ให้เลือกได้ว่าบวกแบบรวมหรือแบบทบต้น)
ราคาขาย (รวม VAT)   = ราคาขายก่อน VAT × 1.07
โหมดงานราชการ        = ทุน (วัสดุ+ค่าแรง) × Factor F  ตามตาราง Factor F กรมบัญชีกลาง
```

ค่าเริ่มต้นแนะนำ (ต้องแก้ได้ และควรใช้ข้อมูลจากงานจริงของบริษัทแทน):
- Waste: ท่อ ≤ 1" ~10%, สายไฟเล็ก ~15–20%, วัสดุทั่วไป ~5%
- Make-up สาย Feeder: ~2 ม. ที่ตู้ MDB/Switchboard, ~1.5 ม. ที่ Panel (ประมาณจาก 7 ft / 5 ft)
- Difficulty Factor: 1.00 ปกติ, เพิ่มตามเงื่อนไข เช่น 1.10–1.30

## 3. การประเมินความเสี่ยง (Risk Register)

แต่ละความเสี่ยง: รายละเอียด, หมวด, โอกาส (1–5), ผลกระทบ (1–5), คะแนน = โอกาส × ผลกระทบ,
มูลค่าประมาณ (บาท), วิธีรับมือ → รวมเป็น Risk Allowance ในราคาขาย
ตัวอย่าง: แบบไม่ครบ/ขัดแย้ง, ราคาทองแดงผันผวน, ราคา Supplier หมดอายุ, ระยะเวลาสั้น, ขอบเขตไม่ชัด,
เงื่อนไขค่าปรับ, การชำระเงินล่าช้า, งานในอาคารที่เปิดใช้งาน

## 4. Data Model (ตารางหลัก)

- Project, Document (type, rev, file), DrawingRegister, ScopeItem, RFI
- Category (หมวดงาน), Item/Assembly (รายการมาตรฐาน + วัสดุย่อย + Labor Unit)
- TakeoffLine, MaterialLine, Supplier, PriceQuote
- LaborRate, DifficultyFactor, EquipmentLine, IndirectCost
- RiskItem, Markup (Overhead/Risk/Contingency/Profit), FactorFTable
- Quotation (version, status: Draft/Review/Approved/Sent), ReviewChecklist

## 5. ฟีเจอร์ที่ต้องมี (MVP)

1. สร้างโครงการ + แนบเอกสาร + Drawing Register
2. Scope Checklist และ Exclusions/Clarifications ที่พิมพ์ลงใบเสนอราคาได้
3. Takeoff Sheet แยกหมวด/ชั้น/โซน, นำเข้า/ส่งออก Excel (BOQ)
4. Material List อัตโนมัติจาก Takeoff + Waste
5. Price Book + เปรียบเทียบราคา Supplier
6. ค่าแรงแบบ Man-hour หรือบาท/หน่วย + Difficulty Factor
7. Cost Summary แยกหมวด + Indirect
8. Pricing: Overhead/Risk/Contingency/Profit/VAT และโหมด Factor F
9. Risk Register
10. ใบเสนอราคา PDF + BOQ Excel (ภาษาไทย), เก็บ Version/Revision

ขั้นถัดไป (หลัง MVP): อ่าน PDF แบบและนับสัญลักษณ์อัตโนมัติ, วัดระยะบนแบบ, เชื่อมราคาสำนักงานพาณิชย์จังหวัด,
เทียบราคาจริงหลังจบงาน (Estimate vs Actual) เพื่อปรับ Waste/Labor Unit

## 6. แหล่งข้อมูลอ้างอิง

- ค่าแรงงานไฟฟ้า: หนังสือกรมบัญชีกลาง ที่ กค 0433.2/ว 480 ลว. 26 มิ.ย. 2569 (716 รายการ) — สรุปโดย https://www.yotathai.com/labor-rates/electrical (เว็บเอกชน ต้องตรวจกับต้นฉบับ)
- Factor F: หนังสือ ว 481 ลว. 26 มิ.ย. 2569, ดอกเบี้ยอ้างอิง 6% — https://yotathai.com/factorf (ต้องตรวจกับต้นฉบับ)
- ราคาวัสดุ: สำนักงานพาณิชย์จังหวัด / บัญชีราคา สพฐ. 2569
- ตัวอย่าง ปร.4 งานไฟฟ้า: https://www.pharmacy.psu.ac.th/images/stock/Cost_eletic.pdf
- Labor Unit สากล: NECA Manual of Labor Units — https://procore.com/library/estimating-electrical-contractors
- Labor factoring / ต้นทุนแรงงาน: https://www.ecmweb.com/construction/estimating/article/20903843/understanding-labor
- Waste factor: https://hardhatis.com/lee-tips-and-methods/
- ขั้นตอน Takeoff งานพาณิชย์: https://www.simprogroup.com/blog/take-off-commercial-electrical-job

หมายเหตุ: ตัวเลข % ในเอกสารนี้เป็นค่าตั้งต้นตัวอย่าง ไม่ใช่มาตรฐานทางการ
