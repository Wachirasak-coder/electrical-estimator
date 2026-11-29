from datetime import date
from decimal import Decimal

from estimator.calc import D, apply_markup, is_old_price, labor_cost, material_cost, money, order_qty, with_vat


def _bucket():
    return {"material": Decimal("0.00"), "labor": Decimal("0.00"), "equipment": Decimal("0.00")}


def compute_rows(project, lines, categories, quotes, suppliers, equipment, indirect, risks, today=None):
    today = today or date.today()
    supplier_name = {item["id"]: item["name"] for item in suppliers}
    by_code = {}
    for quote in quotes:
        by_code.setdefault(quote["material_code"] or "", []).append(quote)

    def chosen(code):
        options = by_code.get(code or "", [])
        if not options:
            return None
        selected = [quote for quote in options if int(quote["selected"] or 0)]
        pool = selected or options
        return sorted(pool, key=lambda quote: (quote["quote_date"] or "", int(quote["id"] or 0)), reverse=True)[0]

    buckets = {}
    for category in categories:
        buckets[category["id"]] = {"id": category["id"], "name": category["name"], "name_th": category["name_th"], **_bucket()}
    unassigned = {"id": None, "name": "ไม่ระบุหมวด", "name_th": "", **_bucket()}

    enriched = []
    unpriced = 0
    old_chosen = 0
    for line in lines:
        code = (line["material_code"] or "").strip()
        price = chosen(code) if code else None
        ordered = order_qty(line["quantity"], line["waste_pct"], line["makeup_qty"])
        if price is None:
            cost = Decimal("0.00")
            unpriced += 1
            old = False
            unit_price = ""
            discount = ""
            quote_date = ""
            supplier = ""
        else:
            cost = material_cost(ordered, price["unit_price"], price["discount_pct"])
            old = is_old_price(price["quote_date"], today)
            if old:
                old_chosen += 1
            unit_price = price["unit_price"]
            discount = price["discount_pct"]
            quote_date = price["quote_date"] or ""
            supplier = supplier_name.get(price["supplier_id"], "")
        labor, hours = labor_cost(
            line["quantity"], line["labor_mode"], line["labor_unit"], line["difficulty"], project["labor_rate_per_hour"]
        )
        bucket = buckets.get(line["category_id"], unassigned)
        bucket["material"] += cost
        bucket["labor"] += labor
        category_name = bucket["name"]
        enriched.append({
            "id": line["id"],
            "category_id": line["category_id"],
            "category": category_name,
            "description": line["description"],
            "unit": line["unit"],
            "quantity": line["quantity"],
            "formula": line["formula"],
            "material_code": code,
            "waste_pct": line["waste_pct"],
            "makeup_qty": line["makeup_qty"],
            "labor_mode": line["labor_mode"],
            "labor_unit": line["labor_unit"],
            "difficulty": line["difficulty"],
            "ref_drawing": line["ref_drawing"],
            "floor_zone": line["floor_zone"],
            "taken_by": line["taken_by"],
            "taken_date": line["taken_date"],
            "order_qty": ordered,
            "material_cost": cost,
            "labor_cost": labor,
            "labor_hours": hours,
            "unit_price": unit_price,
            "discount_pct": discount,
            "quote_date": quote_date,
            "supplier": supplier,
            "price_old": old,
            "priced": price is not None,
        })

    for item in equipment:
        amount = money(item["amount"])
        bucket = buckets.get(item["category_id"], unassigned)
        bucket["equipment"] += amount

    category_rows = []
    for category in categories:
        bucket = buckets[category["id"]]
        bucket["direct"] = bucket["material"] + bucket["labor"] + bucket["equipment"]
        category_rows.append(bucket)
    if any(unassigned[key] != 0 for key in ("material", "labor", "equipment")):
        unassigned["direct"] = unassigned["material"] + unassigned["labor"] + unassigned["equipment"]
        category_rows.append(unassigned)

    material_total = sum((row["material"] for row in category_rows), Decimal("0.00"))
    labor_total = sum((row["labor"] for row in category_rows), Decimal("0.00"))
    equipment_total = sum((row["equipment"] for row in category_rows), Decimal("0.00"))
    indirect_total = sum((money(item["amount"]) for item in indirect), Decimal("0.00"))
    risk_allowance = sum((money(item["allowance"]) for item in risks), Decimal("0.00"))
    direct_total = material_total + labor_total + equipment_total
    cost_total = direct_total + indirect_total
    after_markup = apply_markup(
        cost_total,
        project["overhead_pct"],
        project["risk_pct"],
        project["contingency_pct"],
        project["profit_pct"],
        project["markup_compound"],
    )
    before_vat, vat_amount, grand_total = with_vat(after_markup + risk_allowance, project["vat_pct"])
    factor_base = material_total + labor_total
    factor_pure = money(factor_base * D(project["factor_f"] or 0))
    factor_before, factor_vat, factor_grand = with_vat(factor_pure + risk_allowance, project["vat_pct"])
    if (project["pricing_mode"] or "markup") == "factor_f":
        active = (factor_before, factor_vat, factor_grand)
    else:
        active = (before_vat, vat_amount, grand_total)

    groups = {}
    for line in enriched:
        key = line["material_code"] or f"รายการ#{line['id']}"
        group = groups.get(key)
        if group is None:
            groups[key] = {
                "code": line["material_code"],
                "description": line["description"],
                "unit": line["unit"],
                "order_qty": D(line["order_qty"]),
                "material_cost": line["material_cost"],
                "unit_price": line["unit_price"],
                "discount_pct": line["discount_pct"],
                "supplier": line["supplier"],
                "quote_date": line["quote_date"],
                "price_old": line["price_old"],
                "priced": line["priced"],
            }
        else:
            group["order_qty"] += D(line["order_qty"])
            group["material_cost"] += line["material_cost"]

    warnings = []
    if unpriced:
        warnings.append(f"มีรายการที่ยังไม่มีราคา {unpriced} รายการ")
    if old_chosen:
        warnings.append(f"ราคาที่เลือกไว้เก่ากว่า 90 วัน หรือไม่มีวันที่ {old_chosen} รายการ")

    return {
        "lines": enriched,
        "materials": list(groups.values()),
        "categories": category_rows,
        "unpriced_count": unpriced,
        "warnings": warnings,
        "totals": {
            "material_total": material_total,
            "labor_total": labor_total,
            "equipment_total": equipment_total,
            "indirect_total": indirect_total,
            "direct_total": direct_total,
            "cost_total": cost_total,
            "risk_allowance": risk_allowance,
            "after_markup": after_markup,
            "before_vat": before_vat,
            "vat_amount": vat_amount,
            "grand_total": grand_total,
            "factor_base": factor_base,
            "factor_pure": factor_pure,
            "factor_before_vat": factor_before,
            "factor_vat": factor_vat,
            "factor_grand": factor_grand,
            "active_before_vat": active[0],
            "active_vat": active[1],
            "active_grand": active[2],
        },
    }


def load_context(conn, project_id):
    from estimator.db import rows

    project = conn.execute("SELECT * FROM project WHERE id=?", (project_id,)).fetchone()
    return {
        "project": project,
        "documents": rows(conn, "document", project_id),
        "drawings": rows(conn, "drawing", project_id),
        "rfis": rows(conn, "rfi", project_id),
        "scopes": rows(conn, "scope_item", project_id),
        "categories": rows(conn, "category", project_id, "sort_order"),
        "lines": rows(conn, "takeoff_line", project_id),
        "suppliers": rows(conn, "supplier", project_id),
        "quotes": rows(conn, "price_quote", project_id),
        "equipment": rows(conn, "equipment_line", project_id),
        "indirect": rows(conn, "indirect_cost", project_id),
        "risks": rows(conn, "risk_item", project_id),
        "quotations": rows(conn, "quotation", project_id, "version"),
    }


def compute_project(conn, project_id, today=None):
    ctx = load_context(conn, project_id)
    summary = compute_rows(
        ctx["project"], ctx["lines"], ctx["categories"], ctx["quotes"], ctx["suppliers"],
        ctx["equipment"], ctx["indirect"], ctx["risks"], today=today,
    )
    ctx["summary"] = summary
    return ctx


def step_flags(ctx):
    summary = ctx["summary"]
    totals = summary["totals"]
    return {
        1: len(ctx["documents"]) > 0,
        2: len(ctx["scopes"]) > 0,
        3: len(ctx["drawings"]) > 0,
        4: len(ctx["categories"]) > 0,
        5: len(ctx["lines"]) > 0,
        6: len(ctx["lines"]) > 0 and summary["unpriced_count"] == 0,
        7: totals["labor_total"] > 0,
        8: len(ctx["lines"]) > 0,
        9: len(ctx["risks"]) > 0,
        10: len(ctx["quotations"]) > 0,
    }
