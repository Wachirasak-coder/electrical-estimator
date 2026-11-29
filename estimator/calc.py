"""สูตรประมาณราคาตามสเปก Electrical Estimator.

เปอร์เซ็นต์เป็นตัวเลขที่ผู้ใช้กรอก: 10 หมายถึง 10%
เงินปัดเป็นสตางค์แบบครึ่งหนึ่งปัดขึ้น
"""

import ast
from datetime import date, datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

CENT = Decimal("0.01")


def D(value, default="0"):
    if isinstance(value, Decimal):
        return value
    if value is None or value == "":
        value = default
    text = str(value).replace(",", "").strip()
    if text == "":
        text = str(default)
    try:
        return Decimal(text)
    except InvalidOperation as exc:
        raise ValueError("ตัวเลขไม่ถูกต้อง") from exc


def money(value):
    return D(value).quantize(CENT, rounding=ROUND_HALF_UP)


def normalize(value):
    number = D(value)
    text = format(number, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text or "0"


def pct(value):
    return D(value) / Decimal("100")


def order_qty(quantity, waste_pct, makeup):
    return D(quantity) * (1 + pct(waste_pct)) + D(makeup)


def material_cost(order, unit_price, discount_pct):
    raw = D(order) * D(unit_price) * (1 - pct(discount_pct))
    return money(raw)


def labor_cost(quantity, mode, labor_unit, difficulty, hourly_rate):
    diff = D(difficulty or 1)
    qty = D(quantity)
    unit = D(labor_unit)
    if mode == "per_unit":
        return money(qty * unit * diff), Decimal("0")
    hours = qty * unit * diff
    return money(hours * D(hourly_rate)), hours


def apply_markup(base, overhead, risk, contingency, profit, compound):
    amount = D(base)
    parts = [pct(overhead), pct(risk), pct(contingency), pct(profit)]
    if int(compound or 0):
        out = amount
        for part in parts:
            out *= 1 + part
        return money(out)
    return money(amount * (1 + sum(parts, Decimal("0"))))


def with_vat(before_vat, vat_pct):
    before = money(before_vat)
    vat = money(before * pct(vat_pct))
    return before, vat, before + vat


def is_old_price(quote_date, today=None, days=90):
    if not quote_date:
        return True
    today = today or date.today()
    try:
        quoted = datetime.strptime(str(quote_date)[:10], "%Y-%m-%d").date()
    except ValueError:
        return True
    return (today - quoted).days > days


def eval_formula(expr):
    text = str(expr or "").strip().replace(",", "")
    if not text:
        return None
    if len(text) > 100:
        raise ValueError("สูตรยาวเกินไป")
    try:
        tree = ast.parse(text, mode="eval")
    except SyntaxError as exc:
        raise ValueError("สูตรใช้ได้เฉพาะตัวเลขและ + - * /") from exc

    def walk(node):
        if isinstance(node, ast.Expression):
            return walk(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
            return D(node.value)
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            value = walk(node.operand)
            return value if isinstance(node.op, ast.UAdd) else -value
        if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div)):
            left, right = walk(node.left), walk(node.right)
            if isinstance(node.op, ast.Add):
                return left + right
            if isinstance(node.op, ast.Sub):
                return left - right
            if isinstance(node.op, ast.Mult):
                return left * right
            if right == 0:
                raise ValueError("สูตรหารด้วยศูนย์")
            return left / right
        raise ValueError("สูตรใช้ได้เฉพาะตัวเลขและ + - * /")

    result = walk(tree)
    if result < 0:
        raise ValueError("ผลสูตรต้องไม่ติดลบ")
    return result


def fmt_money(value):
    return f"{money(value):,.2f}"


def fmt_qty(value):
    number = D(value).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
    text = f"{number:,.4f}".rstrip("0").rstrip(".")
    return text or "0"
