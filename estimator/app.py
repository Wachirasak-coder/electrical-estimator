import json
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from flask import Flask, abort, flash, g, redirect, render_template, request, send_file, url_for
from io import BytesIO

from estimator.calc import eval_formula, normalize
from estimator.constants import (
    ALLOWED_UPLOADS,
    CHECKS,
    DEFAULT_CATEGORIES,
    DOC_TYPES,
    LABOR_MODES,
    RESPONSIBLE,
    STATUS_TH,
    STATUSES,
    STEP_LABELS,
)
from estimator.db import (
    connect,
    create_project,
    delete_row,
    get_child,
    get_project,
    init_db,
    insert_row,
    list_projects,
    next_version,
    quote_count,
    rows,
    select_quote,
    update_project,
    update_row,
)
from estimator.excel_io import parse_boq, quotation_workbook, template_workbook
from estimator.pdf_quote import build_pdf
from estimator.seed import seed_sample
from estimator.services import compute_project, step_flags


class FormError(Exception):
    pass


def plain(value):
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, dict):
        return {key: plain(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [plain(item) for item in value]
    return value


def create_app(db_path=None, seed=False, upload_dir=None):
    app = Flask(__name__)
    root = Path(__file__).resolve().parent.parent
    instance = root / "instance"
    instance.mkdir(exist_ok=True)
    app.config["DB_PATH"] = db_path or str(instance / "estimator.db")
    app.config["UPLOAD_DIR"] = upload_dir or str(instance / "uploads")
    app.config["SECRET_KEY"] = "estimator-local"
    app.config["MAX_CONTENT_LENGTH"] = 20 * 1024 * 1024
    Path(app.config["UPLOAD_DIR"]).mkdir(parents=True, exist_ok=True)
    app.config["SEED_ON_CREATE"] = seed

    conn, new = init_db(app.config["DB_PATH"])
    try:
        if new and seed:
            seed_sample(conn)
            conn.commit()
    finally:
        conn.close()

    @app.template_filter("money")
    def money_filter(value):
        from estimator.calc import fmt_money
        return fmt_money(value)

    @app.template_filter("qty")
    def qty_filter(value):
        from estimator.calc import fmt_qty
        return fmt_qty(value)

    @app.template_filter("status_th")
    def status_filter(value):
        return STATUS_TH.get(value, value)

    def get_db():
        if "db" not in g:
            g.db = connect(app.config["DB_PATH"])
        return g.db

    @app.teardown_appcontext
    def close_db(_exc):
        db = g.pop("db", None)
        if db is not None:
            if _exc is None:
                db.commit()
            else:
                db.rollback()
            db.close()

    def back(pid, step, message=None, error=False):
        if message:
            flash(message, "err" if error else "ok")
        return redirect(url_for("project_page", pid=pid) + f"#step-{step}")

    def text(name, required=False):
        value = (request.form.get(name) or "").strip()
        if required and not value:
            raise FormError("กรอกข้อมูลให้ครบ")
        return value

    def num(name, default="0"):
        raw = (request.form.get(name) or "").strip()
        if raw == "":
            raw = default
        try:
            return normalize(raw)
        except ValueError as exc:
            raise FormError("กรอกตัวเลขไม่ถูกต้อง") from exc

    def flag(name):
        return 1 if request.form.get(name) else 0

    def optional_id(name):
        raw = (request.form.get(name) or "").strip()
        if not raw:
            return None
        try:
            return int(raw)
        except ValueError as exc:
            raise FormError("ข้อมูลอ้างอิงไม่ถูกต้อง") from exc

    def choice(name, allowed, default):
        value = text(name) or default
        if value not in allowed:
            raise FormError("ตัวเลือกไม่ถูกต้อง")
        return value

    def score(name):
        try:
            value = int(text(name, required=True))
        except ValueError as exc:
            raise FormError("คะแนนต้องเป็นเลข 1 ถึง 5") from exc
        if value < 1 or value > 5:
            raise FormError("คะแนนต้องเป็นเลข 1 ถึง 5")
        return value

    def require_project(pid):
        project = get_project(get_db(), pid)
        if project is None:
            abort(404)
        return project

    def save_upload(pid, storage):
        if storage is None or not storage.filename:
            return "", ""
        suffix = Path(storage.filename).suffix.lower()
        if suffix not in ALLOWED_UPLOADS:
            raise FormError("ชนิดไฟล์นี้ไม่รองรับ")
        original = Path(storage.filename).name.replace("\\", "_").replace("/", "_")
        stored = f"{datetime.now().strftime('%Y%m%d%H%M%S%f')}{suffix}"
        folder = Path(app.config["UPLOAD_DIR"]) / str(pid)
        folder.mkdir(parents=True, exist_ok=True)
        storage.save(folder / stored)
        return original, stored

    def snapshot_for(ctx, status, reviewer, checks, notes):
        project = ctx["project"]
        summary = ctx["summary"]
        return plain({
            "project_name": project["name"],
            "client": project["client"],
            "bid_date": project["bid_date"],
            "location": project["location"],
            "notes": project["notes"],
            "is_sample": int(project["is_sample"] or 0),
            "version": next_version(get_db(), project["id"]),
            "status": status,
            "reviewer": reviewer,
            "created_at": datetime.now().isoformat(timespec="minutes"),
            "pricing_mode": project["pricing_mode"],
            "markup_compound": int(project["markup_compound"] or 0),
            "overhead_pct": project["overhead_pct"],
            "risk_pct": project["risk_pct"],
            "contingency_pct": project["contingency_pct"],
            "profit_pct": project["profit_pct"],
            "vat_pct": project["vat_pct"],
            "factor_f": project["factor_f"],
            "labor_rate_per_hour": project["labor_rate_per_hour"],
            "categories": summary["categories"],
            "totals": summary["totals"],
            "lines": summary["lines"],
            "materials": summary["materials"],
            "scopes": [dict(item) for item in ctx["scopes"]],
            "rfis": [dict(item) for item in ctx["rfis"]],
            "warnings": summary["warnings"],
            "checks": checks,
            "quote_notes": notes,
        })

    def checks_from_form():
        return {key: bool(request.form.get(key)) for key, _label in CHECKS}

    def ensure_approval(status, checks):
        if status in {"Approved", "Sent"} and not all(checks.values()):
            raise FormError("อนุมัติหรือส่งได้เมื่อติ๊กตรวจทานครบทุกข้อ")

    @app.get("/")
    def home():
        db = get_db()
        cards = []
        for project in list_projects(db):
            ctx = compute_project(db, project["id"])
            cards.append({"project": project, "grand": ctx["summary"]["totals"]["active_grand"]})
        return render_template("index.html", cards=cards, categories=DEFAULT_CATEGORIES)

    @app.post("/projects")
    def create():
        name = (request.form.get("name") or "").strip()
        if not name:
            flash("ต้องใส่ชื่อโครงการ", "err")
            return redirect(url_for("home"))
        db = get_db()
        project_id = create_project(db, {
            "name": name,
            "client": (request.form.get("client") or "").strip(),
            "bid_date": (request.form.get("bid_date") or "").strip(),
            "location": (request.form.get("location") or "").strip(),
            "notes": "",
            "is_sample": 0,
            "pricing_mode": "markup",
            "markup_compound": 0,
            "overhead_pct": "10",
            "risk_pct": "5",
            "contingency_pct": "5",
            "profit_pct": "10",
            "vat_pct": "7",
            "factor_f": "0",
            "labor_rate_per_hour": "0",
            "created_at": date.today().isoformat(),
        })
        for index, (category_name, name_th) in enumerate(DEFAULT_CATEGORIES, start=1):
            insert_row(db, "category", {
                "project_id": project_id,
                "name": category_name,
                "name_th": name_th,
                "sort_order": index,
            })
        flash("สร้างโครงการแล้ว", "ok")
        return redirect(url_for("project_page", pid=project_id))

    @app.get("/p/<int:pid>")
    def project_page(pid):
        require_project(pid)
        ctx = compute_project(get_db(), pid)
        flags = step_flags(ctx)
        done_count = sum(1 for value in flags.values() if value)
        quotations = []
        for item in ctx["quotations"]:
            data = dict(item)
            snap = json.loads(item["snapshot_json"])
            data["grand"] = snap["totals"]["active_grand"]
            data["checks"] = json.loads(item["checklist_json"])
            quotations.append(data)
        supplier_name = {item["id"]: item["name"] for item in ctx["suppliers"]}
        quotes = []
        for item in ctx["quotes"]:
            data = dict(item)
            data["supplier_name"] = supplier_name.get(item["supplier_id"], "-")
            from estimator.calc import is_old_price
            data["old"] = is_old_price(item["quote_date"])
            quotes.append(data)
        return render_template(
            "project.html",
            project=ctx["project"],
            documents=ctx["documents"],
            drawings=ctx["drawings"],
            rfis=ctx["rfis"],
            scopes=ctx["scopes"],
            categories=ctx["categories"],
            lines=ctx["lines"],
            suppliers=ctx["suppliers"],
            quotes=quotes,
            equipment=ctx["equipment"],
            indirect=ctx["indirect"],
            risks=ctx["risks"],
            quotations=quotations,
            summary=ctx["summary"],
            totals=ctx["summary"]["totals"],
            flags=flags,
            done_count=done_count,
            steps=STEP_LABELS,
            doc_types=DOC_TYPES,
            responsible=RESPONSIBLE,
            labor_modes=LABOR_MODES,
            statuses=STATUSES,
            checks=CHECKS,
        )

    @app.post("/p/<int:pid>/header")
    def save_header(pid):
        require_project(pid)
        try:
            update_project(get_db(), pid, {
                "name": text("name", required=True),
                "client": text("client"),
                "bid_date": text("bid_date"),
                "location": text("location"),
                "notes": text("notes"),
            })
        except FormError as exc:
            return back(pid, 1, str(exc), error=True)
        return back(pid, 1, "บันทึกหัวโครงการแล้ว")

    @app.post("/p/<int:pid>/documents")
    def add_document(pid):
        require_project(pid)
        try:
            original, stored = save_upload(pid, request.files.get("file"))
            insert_row(get_db(), "document", {
                "project_id": pid,
                "doc_type": choice("doc_type", DOC_TYPES, "อื่นๆ"),
                "title": text("title", required=True),
                "revision": text("revision"),
                "file_name": original,
                "stored_path": stored,
                "notes": text("notes"),
            })
        except FormError as exc:
            return back(pid, 1, str(exc), error=True)
        return back(pid, 1, "เพิ่มเอกสารแล้ว")

    @app.post("/p/<int:pid>/documents/<int:item_id>/delete")
    def delete_document(pid, item_id):
        require_project(pid)
        row = get_child(get_db(), "document", item_id, pid)
        if row and row["stored_path"]:
            path = Path(app.config["UPLOAD_DIR"]) / str(pid) / row["stored_path"]
            if path.is_file():
                path.unlink()
        delete_row(get_db(), "document", item_id, pid)
        return back(pid, 1, "ลบเอกสารแล้ว")

    @app.get("/p/<int:pid>/documents/<int:item_id>/file")
    def download_document(pid, item_id):
        require_project(pid)
        row = get_child(get_db(), "document", item_id, pid)
        if row is None or not row["stored_path"]:
            abort(404)
        folder = Path(app.config["UPLOAD_DIR"]) / str(pid)
        path = (folder / row["stored_path"]).resolve()
        if folder.resolve() not in path.parents or not path.is_file():
            abort(404)
        return send_file(path, as_attachment=True, download_name=row["file_name"] or path.name)

    @app.post("/p/<int:pid>/drawings")
    def add_drawing(pid):
        require_project(pid)
        try:
            insert_row(get_db(), "drawing", {
                "project_id": pid,
                "number": text("number", required=True),
                "title": text("title"),
                "revision": text("revision"),
                "draw_date": text("draw_date"),
                "legend_note": text("legend_note"),
                "conflict_note": text("conflict_note"),
            })
        except FormError as exc:
            return back(pid, 3, str(exc), error=True)
        return back(pid, 3, "เพิ่มแบบแล้ว")

    @app.post("/p/<int:pid>/drawings/<int:item_id>/delete")
    def delete_drawing(pid, item_id):
        require_project(pid)
        delete_row(get_db(), "drawing", item_id, pid)
        return back(pid, 3, "ลบแบบแล้ว")

    @app.post("/p/<int:pid>/rfis")
    def add_rfi(pid):
        require_project(pid)
        try:
            insert_row(get_db(), "rfi", {
                "project_id": pid,
                "drawing_id": optional_id("drawing_id"),
                "question": text("question", required=True),
                "status": choice("status", ["open", "answered"], "open"),
                "answer": text("answer"),
            })
        except FormError as exc:
            return back(pid, 3, str(exc), error=True)
        return back(pid, 3, "บันทึก RFI แล้ว")

    @app.post("/p/<int:pid>/rfis/<int:item_id>/delete")
    def delete_rfi(pid, item_id):
        require_project(pid)
        delete_row(get_db(), "rfi", item_id, pid)
        return back(pid, 3, "ลบ RFI แล้ว")

    @app.post("/p/<int:pid>/scope")
    def add_scope(pid):
        require_project(pid)
        try:
            insert_row(get_db(), "scope_item", {
                "project_id": pid,
                "description": text("description", required=True),
                "in_scope": 0 if request.form.get("in_scope") == "0" else 1,
                "responsible": choice("responsible", RESPONSIBLE, "เรา"),
                "condition_text": text("condition_text"),
                "is_exclusion": flag("is_exclusion"),
                "is_clarification": flag("is_clarification"),
            })
        except FormError as exc:
            return back(pid, 2, str(exc), error=True)
        return back(pid, 2, "เพิ่มขอบเขตแล้ว")

    @app.post("/p/<int:pid>/scope/<int:item_id>/delete")
    def delete_scope(pid, item_id):
        require_project(pid)
        delete_row(get_db(), "scope_item", item_id, pid)
        return back(pid, 2, "ลบขอบเขตแล้ว")

    @app.post("/p/<int:pid>/categories")
    def add_category(pid):
        require_project(pid)
        try:
            name = text("name", required=True)
            current = rows(get_db(), "category", pid, "sort_order")
            insert_row(get_db(), "category", {
                "project_id": pid,
                "name": name,
                "name_th": text("name_th"),
                "sort_order": len(current) + 1,
            })
        except FormError as exc:
            return back(pid, 4, str(exc), error=True)
        return back(pid, 4, "เพิ่มหมวดแล้ว")

    @app.post("/p/<int:pid>/categories/<int:item_id>/delete")
    def delete_category(pid, item_id):
        require_project(pid)
        delete_row(get_db(), "category", item_id, pid)
        return back(pid, 4, "ลบหมวดแล้ว รายการถอดที่อ้างหมวดนี้จะไปอยู่ที่ไม่ระบุหมวด")

    def takeoff_data(pid):
        formula = text("formula")
        quantity = num("quantity", "0")
        if formula:
            try:
                quantity = normalize(eval_formula(formula))
            except ValueError as exc:
                raise FormError(str(exc)) from exc
        return {
            "category_id": optional_id("category_id"),
            "ref_drawing": text("ref_drawing"),
            "floor_zone": text("floor_zone"),
            "description": text("description", required=True),
            "unit": text("unit", required=True),
            "quantity": quantity,
            "formula": formula,
            "material_code": text("material_code"),
            "waste_pct": num("waste_pct", "0"),
            "makeup_qty": num("makeup_qty", "0"),
            "labor_mode": choice("labor_mode", [key for key, _label in LABOR_MODES], "manhour"),
            "labor_unit": num("labor_unit", "0"),
            "difficulty": num("difficulty", "1"),
            "taken_by": text("taken_by"),
            "taken_date": text("taken_date") or date.today().isoformat(),
        }

    @app.post("/p/<int:pid>/takeoff")
    def save_takeoff(pid):
        require_project(pid)
        try:
            data = takeoff_data(pid)
            line_id = optional_id("line_id")
            if line_id:
                update_row(get_db(), "takeoff_line", line_id, pid, data)
            else:
                data["project_id"] = pid
                insert_row(get_db(), "takeoff_line", data)
        except FormError as exc:
            return back(pid, 5, str(exc), error=True)
        return back(pid, 5, "บันทึกถอดปริมาณแล้ว")

    @app.post("/p/<int:pid>/takeoff/<int:item_id>/delete")
    def delete_takeoff(pid, item_id):
        require_project(pid)
        delete_row(get_db(), "takeoff_line", item_id, pid)
        return back(pid, 5, "ลบรายการถอดแล้ว")

    @app.post("/p/<int:pid>/takeoff/import")
    def import_takeoff(pid):
        require_project(pid)
        storage = request.files.get("file")
        if storage is None or not storage.filename:
            return back(pid, 5, "ยังไม่ได้เลือกไฟล์", error=True)
        try:
            parsed = parse_boq(storage.read())
        except Exception as exc:
            return back(pid, 5, f"นำเข้าไม่ได้: {exc}", error=True)
        db = get_db()
        categories = {item["name"].casefold(): item["id"] for item in rows(db, "category", pid, "sort_order")}
        for item in parsed:
            category_name = item["category"].casefold()
            category_id = categories.get(category_name)
            if item["category"] and category_id is None:
                category_id = insert_row(db, "category", {
                    "project_id": pid,
                    "name": item["category"],
                    "name_th": "",
                    "sort_order": len(categories) + 1,
                })
                categories[category_name] = category_id
            quantity = item["quantity"]
            if item["formula"]:
                try:
                    quantity = normalize(eval_formula(item["formula"]))
                except ValueError as exc:
                    return back(pid, 5, str(exc), error=True)
            insert_row(db, "takeoff_line", {
                "project_id": pid,
                "category_id": category_id,
                "ref_drawing": item["ref_drawing"],
                "floor_zone": item["floor_zone"],
                "description": item["description"],
                "unit": item["unit"] or "หน่วย",
                "quantity": quantity,
                "formula": item["formula"],
                "material_code": item["material_code"],
                "waste_pct": item["waste_pct"],
                "makeup_qty": item["makeup_qty"],
                "labor_mode": item["labor_mode"],
                "labor_unit": item["labor_unit"],
                "difficulty": item["difficulty"],
                "taken_by": "นำเข้า Excel",
                "taken_date": date.today().isoformat(),
            })
        return back(pid, 5, f"นำเข้า {len(parsed)} รายการแล้ว")

    @app.get("/boq-template.xlsx")
    def boq_template():
        return send_file(
            BytesIO(template_workbook()),
            as_attachment=True,
            download_name="boq-template.xlsx",
            mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )

    @app.post("/p/<int:pid>/suppliers")
    def add_supplier(pid):
        require_project(pid)
        try:
            insert_row(get_db(), "supplier", {"project_id": pid, "name": text("name", required=True)})
        except FormError as exc:
            return back(pid, 6, str(exc), error=True)
        return back(pid, 6, "เพิ่มผู้ขายแล้ว")

    @app.post("/p/<int:pid>/suppliers/<int:item_id>/delete")
    def delete_supplier(pid, item_id):
        require_project(pid)
        delete_row(get_db(), "supplier", item_id, pid)
        return back(pid, 6, "ลบผู้ขายแล้ว")

    @app.post("/p/<int:pid>/quotes")
    def add_quote(pid):
        require_project(pid)
        try:
            code = text("material_code", required=True)
            selected = 1 if flag("use_price") or quote_count(get_db(), pid, code) == 0 else 0
            quote_id = insert_row(get_db(), "price_quote", {
                "project_id": pid,
                "material_code": code,
                "description": text("description"),
                "unit": text("unit"),
                "supplier_id": optional_id("supplier_id"),
                "unit_price": num("unit_price", "0"),
                "discount_pct": num("discount_pct", "0"),
                "quote_date": text("quote_date"),
                "selected": selected,
                "notes": text("notes"),
            })
            if selected:
                select_quote(get_db(), pid, quote_id)
        except FormError as exc:
            return back(pid, 6, str(exc), error=True)
        return back(pid, 6, "บันทึกราคาแล้ว")

    @app.post("/p/<int:pid>/quotes/<int:item_id>/select")
    def choose_quote(pid, item_id):
        require_project(pid)
        select_quote(get_db(), pid, item_id)
        return back(pid, 6, "เลือกใช้ราคานี้แล้ว")

    @app.post("/p/<int:pid>/quotes/<int:item_id>/delete")
    def delete_quote(pid, item_id):
        require_project(pid)
        delete_row(get_db(), "price_quote", item_id, pid)
        return back(pid, 6, "ลบราคาแล้ว")

    @app.post("/p/<int:pid>/equipment")
    def add_equipment(pid):
        require_project(pid)
        try:
            insert_row(get_db(), "equipment_line", {
                "project_id": pid,
                "category_id": optional_id("category_id"),
                "description": text("description", required=True),
                "amount": num("amount", "0"),
            })
        except FormError as exc:
            return back(pid, 8, str(exc), error=True)
        return back(pid, 8, "เพิ่มค่าเครื่องจักรแล้ว")

    @app.post("/p/<int:pid>/equipment/<int:item_id>/delete")
    def delete_equipment(pid, item_id):
        require_project(pid)
        delete_row(get_db(), "equipment_line", item_id, pid)
        return back(pid, 8, "ลบค่าเครื่องจักรแล้ว")

    @app.post("/p/<int:pid>/indirect")
    def add_indirect(pid):
        require_project(pid)
        try:
            insert_row(get_db(), "indirect_cost", {
                "project_id": pid,
                "description": text("description", required=True),
                "amount": num("amount", "0"),
            })
        except FormError as exc:
            return back(pid, 8, str(exc), error=True)
        return back(pid, 8, "เพิ่มค่าใช้จ่ายทางอ้อมแล้ว")

    @app.post("/p/<int:pid>/indirect/<int:item_id>/delete")
    def delete_indirect(pid, item_id):
        require_project(pid)
        delete_row(get_db(), "indirect_cost", item_id, pid)
        return back(pid, 8, "ลบค่าใช้จ่ายทางอ้อมแล้ว")

    @app.post("/p/<int:pid>/risks")
    def add_risk(pid):
        require_project(pid)
        try:
            insert_row(get_db(), "risk_item", {
                "project_id": pid,
                "category_id": optional_id("category_id"),
                "description": text("description", required=True),
                "likelihood": score("likelihood"),
                "impact": score("impact"),
                "allowance": num("allowance", "0"),
                "mitigation": text("mitigation"),
            })
        except FormError as exc:
            return back(pid, 9, str(exc), error=True)
        return back(pid, 9, "บันทึกความเสี่ยงแล้ว")

    @app.post("/p/<int:pid>/risks/<int:item_id>/delete")
    def delete_risk(pid, item_id):
        require_project(pid)
        delete_row(get_db(), "risk_item", item_id, pid)
        return back(pid, 9, "ลบความเสี่ยงแล้ว")

    @app.post("/p/<int:pid>/pricing")
    def save_pricing(pid):
        require_project(pid)
        try:
            mode = choice("pricing_mode", ["markup", "factor_f"], "markup")
            update_project(get_db(), pid, {
                "pricing_mode": mode,
                "markup_compound": flag("markup_compound"),
                "overhead_pct": num("overhead_pct", "0"),
                "risk_pct": num("risk_pct", "0"),
                "contingency_pct": num("contingency_pct", "0"),
                "profit_pct": num("profit_pct", "0"),
                "vat_pct": num("vat_pct", "7"),
                "factor_f": num("factor_f", "0"),
                "labor_rate_per_hour": num("labor_rate_per_hour", "0"),
            })
        except FormError as exc:
            return back(pid, 9, str(exc), error=True)
        return back(pid, 9, "บันทึกอัตราราคาและค่าแรงแล้ว")

    @app.post("/p/<int:pid>/quotations")
    def add_quotation(pid):
        require_project(pid)
        try:
            status = choice("status", STATUSES, "Draft")
            checks = checks_from_form()
            ensure_approval(status, checks)
            project = get_project(get_db(), pid)
            if project["pricing_mode"] == "factor_f" and normalize(project["factor_f"]) in {"0", "0.0"}:
                raise FormError("โหมด Factor F ต้องใส่ตัวคูณก่อนออกใบเสนอราคา")
            ctx = compute_project(get_db(), pid)
            notes = text("notes")
            reviewer = text("reviewer")
            snap = snapshot_for(ctx, status, reviewer, checks, notes)
            insert_row(get_db(), "quotation", {
                "project_id": pid,
                "version": snap["version"],
                "status": status,
                "reviewer": reviewer,
                "checklist_json": json.dumps(checks, ensure_ascii=False),
                "snapshot_json": json.dumps(snap, ensure_ascii=False),
                "created_at": snap["created_at"],
                "notes": notes,
            })
        except FormError as exc:
            return back(pid, 10, str(exc), error=True)
        return back(pid, 10, "ออกใบเสนอราคาแล้ว ตัวเลขของรุ่นนี้ถูกแช่ไว้")

    @app.post("/p/<int:pid>/quotations/<int:qid>/status")
    def quotation_status(pid, qid):
        require_project(pid)
        row = get_child(get_db(), "quotation", qid, pid)
        if row is None:
            abort(404)
        try:
            status = choice("status", STATUSES, "Draft")
            checks = checks_from_form()
            ensure_approval(status, checks)
            update_row(get_db(), "quotation", qid, pid, {
                "status": status,
                "reviewer": text("reviewer"),
                "checklist_json": json.dumps(checks, ensure_ascii=False),
            })
        except FormError as exc:
            return back(pid, 10, str(exc), error=True)
        return back(pid, 10, "ปรับสถานะใบเสนอราคาแล้ว")

    def load_snapshot(pid, qid):
        require_project(pid)
        row = get_child(get_db(), "quotation", qid, pid)
        if row is None:
            abort(404)
        return row, json.loads(row["snapshot_json"])

    @app.get("/p/<int:pid>/quotations/<int:qid>.pdf")
    def quotation_pdf(pid, qid):
        row, snap = load_snapshot(pid, qid)
        try:
            payload = build_pdf(snap)
        except RuntimeError as exc:
            flash(str(exc), "err")
            return redirect(url_for("project_page", pid=pid) + "#step-10")
        return send_file(
            BytesIO(payload),
            as_attachment=True,
            download_name=f"quotation-v{row['version']}.pdf",
            mimetype="application/pdf",
        )

    @app.get("/p/<int:pid>/quotations/<int:qid>.xlsx")
    def quotation_xlsx(pid, qid):
        row, snap = load_snapshot(pid, qid)
        return send_file(
            BytesIO(quotation_workbook(snap)),
            as_attachment=True,
            download_name=f"quotation-v{row['version']}.xlsx",
            mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )

    @app.errorhandler(404)
    def missing(_exc):
        return render_template("404.html"), 404

    @app.errorhandler(413)
    def too_large(_exc):
        return "ไฟล์ใหญ่เกิน 20 MB", 413

    return app
