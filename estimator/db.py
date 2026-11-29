import sqlite3
from pathlib import Path

SCHEMA = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS project (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    client TEXT NOT NULL DEFAULT '',
    bid_date TEXT NOT NULL DEFAULT '',
    location TEXT NOT NULL DEFAULT '',
    notes TEXT NOT NULL DEFAULT '',
    is_sample INTEGER NOT NULL DEFAULT 0,
    pricing_mode TEXT NOT NULL DEFAULT 'markup',
    markup_compound INTEGER NOT NULL DEFAULT 0,
    overhead_pct TEXT NOT NULL DEFAULT '10',
    risk_pct TEXT NOT NULL DEFAULT '5',
    contingency_pct TEXT NOT NULL DEFAULT '5',
    profit_pct TEXT NOT NULL DEFAULT '10',
    vat_pct TEXT NOT NULL DEFAULT '7',
    factor_f TEXT NOT NULL DEFAULT '0',
    labor_rate_per_hour TEXT NOT NULL DEFAULT '0',
    created_at TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS document (
    id INTEGER PRIMARY KEY,
    project_id INTEGER NOT NULL REFERENCES project(id) ON DELETE CASCADE,
    doc_type TEXT NOT NULL DEFAULT 'อื่นๆ',
    title TEXT NOT NULL DEFAULT '',
    revision TEXT NOT NULL DEFAULT '',
    file_name TEXT NOT NULL DEFAULT '',
    stored_path TEXT NOT NULL DEFAULT '',
    notes TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS drawing (
    id INTEGER PRIMARY KEY,
    project_id INTEGER NOT NULL REFERENCES project(id) ON DELETE CASCADE,
    number TEXT NOT NULL DEFAULT '',
    title TEXT NOT NULL DEFAULT '',
    revision TEXT NOT NULL DEFAULT '',
    draw_date TEXT NOT NULL DEFAULT '',
    legend_note TEXT NOT NULL DEFAULT '',
    conflict_note TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS rfi (
    id INTEGER PRIMARY KEY,
    project_id INTEGER NOT NULL REFERENCES project(id) ON DELETE CASCADE,
    drawing_id INTEGER REFERENCES drawing(id) ON DELETE SET NULL,
    question TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'open',
    answer TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS scope_item (
    id INTEGER PRIMARY KEY,
    project_id INTEGER NOT NULL REFERENCES project(id) ON DELETE CASCADE,
    description TEXT NOT NULL DEFAULT '',
    in_scope INTEGER NOT NULL DEFAULT 1,
    responsible TEXT NOT NULL DEFAULT 'เรา',
    condition_text TEXT NOT NULL DEFAULT '',
    is_exclusion INTEGER NOT NULL DEFAULT 0,
    is_clarification INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS category (
    id INTEGER PRIMARY KEY,
    project_id INTEGER NOT NULL REFERENCES project(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    name_th TEXT NOT NULL DEFAULT '',
    sort_order INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS takeoff_line (
    id INTEGER PRIMARY KEY,
    project_id INTEGER NOT NULL REFERENCES project(id) ON DELETE CASCADE,
    category_id INTEGER REFERENCES category(id) ON DELETE SET NULL,
    ref_drawing TEXT NOT NULL DEFAULT '',
    floor_zone TEXT NOT NULL DEFAULT '',
    description TEXT NOT NULL DEFAULT '',
    unit TEXT NOT NULL DEFAULT '',
    quantity TEXT NOT NULL DEFAULT '0',
    formula TEXT NOT NULL DEFAULT '',
    material_code TEXT NOT NULL DEFAULT '',
    waste_pct TEXT NOT NULL DEFAULT '0',
    makeup_qty TEXT NOT NULL DEFAULT '0',
    labor_mode TEXT NOT NULL DEFAULT 'manhour',
    labor_unit TEXT NOT NULL DEFAULT '0',
    difficulty TEXT NOT NULL DEFAULT '1',
    taken_by TEXT NOT NULL DEFAULT '',
    taken_date TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS supplier (
    id INTEGER PRIMARY KEY,
    project_id INTEGER NOT NULL REFERENCES project(id) ON DELETE CASCADE,
    name TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS price_quote (
    id INTEGER PRIMARY KEY,
    project_id INTEGER NOT NULL REFERENCES project(id) ON DELETE CASCADE,
    material_code TEXT NOT NULL DEFAULT '',
    description TEXT NOT NULL DEFAULT '',
    unit TEXT NOT NULL DEFAULT '',
    supplier_id INTEGER REFERENCES supplier(id) ON DELETE SET NULL,
    unit_price TEXT NOT NULL DEFAULT '0',
    discount_pct TEXT NOT NULL DEFAULT '0',
    quote_date TEXT NOT NULL DEFAULT '',
    selected INTEGER NOT NULL DEFAULT 0,
    notes TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS equipment_line (
    id INTEGER PRIMARY KEY,
    project_id INTEGER NOT NULL REFERENCES project(id) ON DELETE CASCADE,
    category_id INTEGER REFERENCES category(id) ON DELETE SET NULL,
    description TEXT NOT NULL DEFAULT '',
    amount TEXT NOT NULL DEFAULT '0'
);

CREATE TABLE IF NOT EXISTS indirect_cost (
    id INTEGER PRIMARY KEY,
    project_id INTEGER NOT NULL REFERENCES project(id) ON DELETE CASCADE,
    description TEXT NOT NULL DEFAULT '',
    amount TEXT NOT NULL DEFAULT '0'
);

CREATE TABLE IF NOT EXISTS risk_item (
    id INTEGER PRIMARY KEY,
    project_id INTEGER NOT NULL REFERENCES project(id) ON DELETE CASCADE,
    category_id INTEGER REFERENCES category(id) ON DELETE SET NULL,
    description TEXT NOT NULL DEFAULT '',
    likelihood INTEGER NOT NULL DEFAULT 1,
    impact INTEGER NOT NULL DEFAULT 1,
    allowance TEXT NOT NULL DEFAULT '0',
    mitigation TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS quotation (
    id INTEGER PRIMARY KEY,
    project_id INTEGER NOT NULL REFERENCES project(id) ON DELETE CASCADE,
    version INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'Draft',
    reviewer TEXT NOT NULL DEFAULT '',
    checklist_json TEXT NOT NULL DEFAULT '{}',
    snapshot_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL DEFAULT '',
    notes TEXT NOT NULL DEFAULT ''
);
"""

TABLES = {
    "document": ["project_id", "doc_type", "title", "revision", "file_name", "stored_path", "notes"],
    "drawing": ["project_id", "number", "title", "revision", "draw_date", "legend_note", "conflict_note"],
    "rfi": ["project_id", "drawing_id", "question", "status", "answer"],
    "scope_item": ["project_id", "description", "in_scope", "responsible", "condition_text", "is_exclusion", "is_clarification"],
    "category": ["project_id", "name", "name_th", "sort_order"],
    "takeoff_line": [
        "project_id", "category_id", "ref_drawing", "floor_zone", "description", "unit",
        "quantity", "formula", "material_code", "waste_pct", "makeup_qty", "labor_mode",
        "labor_unit", "difficulty", "taken_by", "taken_date",
    ],
    "supplier": ["project_id", "name"],
    "price_quote": [
        "project_id", "material_code", "description", "unit", "supplier_id", "unit_price",
        "discount_pct", "quote_date", "selected", "notes",
    ],
    "equipment_line": ["project_id", "category_id", "description", "amount"],
    "indirect_cost": ["project_id", "description", "amount"],
    "risk_item": ["project_id", "category_id", "description", "likelihood", "impact", "allowance", "mitigation"],
    "quotation": ["project_id", "version", "status", "reviewer", "checklist_json", "snapshot_json", "created_at", "notes"],
}


def connect(path):
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    new = not path.exists()
    conn = connect(path)
    conn.executescript(SCHEMA)
    conn.commit()
    return conn, new


def insert_row(conn, table, data):
    if table not in TABLES:
        raise ValueError(table)
    cols = [col for col in TABLES[table] if col in data]
    sql = f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({', '.join('?' for _ in cols)})"
    cur = conn.execute(sql, [data[col] for col in cols])
    return cur.lastrowid


def update_row(conn, table, row_id, project_id, data):
    if table not in TABLES:
        raise ValueError(table)
    cols = [col for col in TABLES[table] if col in data and col != "project_id"]
    if not cols:
        return
    assignments = ", ".join(f"{col}=?" for col in cols)
    sql = f"UPDATE {table} SET {assignments} WHERE id=? AND project_id=?"
    conn.execute(sql, [data[col] for col in cols] + [row_id, project_id])


def delete_row(conn, table, row_id, project_id):
    if table not in TABLES:
        raise ValueError(table)
    conn.execute(f"DELETE FROM {table} WHERE id=? AND project_id=?", (row_id, project_id))


def rows(conn, table, project_id, order="id"):
    if table not in TABLES:
        raise ValueError(table)
    if order not in {"id", "sort_order", "version"}:
        order = "id"
    return conn.execute(
        f"SELECT * FROM {table} WHERE project_id=? ORDER BY {order}, id",
        (project_id,),
    ).fetchall()


def get_project(conn, project_id):
    return conn.execute("SELECT * FROM project WHERE id=?", (project_id,)).fetchone()


def list_projects(conn):
    return conn.execute("SELECT * FROM project ORDER BY id DESC").fetchall()


PROJECT_FIELDS = [
    "name", "client", "bid_date", "location", "notes", "pricing_mode", "markup_compound",
    "overhead_pct", "risk_pct", "contingency_pct", "profit_pct", "vat_pct", "factor_f",
    "labor_rate_per_hour",
]


def update_project(conn, project_id, data):
    cols = [col for col in PROJECT_FIELDS if col in data]
    if not cols:
        return
    assignments = ", ".join(f"{col}=?" for col in cols)
    conn.execute(
        f"UPDATE project SET {assignments} WHERE id=?",
        [data[col] for col in cols] + [project_id],
    )


def get_child(conn, table, row_id, project_id):
    if table not in TABLES:
        raise ValueError(table)
    return conn.execute(
        f"SELECT * FROM {table} WHERE id=? AND project_id=?",
        (row_id, project_id),
    ).fetchone()


def create_project(conn, data):
    cols = [
        "name", "client", "bid_date", "location", "notes", "is_sample", "pricing_mode",
        "markup_compound", "overhead_pct", "risk_pct", "contingency_pct", "profit_pct",
        "vat_pct", "factor_f", "labor_rate_per_hour", "created_at",
    ]
    payload = {col: data.get(col, "") for col in cols}
    payload["name"] = data["name"]
    sql = f"INSERT INTO project ({', '.join(cols)}) VALUES ({', '.join('?' for _ in cols)})"
    cur = conn.execute(sql, [payload[col] for col in cols])
    return cur.lastrowid


def next_version(conn, project_id):
    row = conn.execute(
        "SELECT COALESCE(MAX(version), 0) + 1 AS n FROM quotation WHERE project_id=?",
        (project_id,),
    ).fetchone()
    return int(row["n"])


def select_quote(conn, project_id, quote_id):
    quote = conn.execute(
        "SELECT * FROM price_quote WHERE id=? AND project_id=?",
        (quote_id, project_id),
    ).fetchone()
    if quote is None:
        return
    conn.execute(
        "UPDATE price_quote SET selected=0 WHERE project_id=? AND material_code=?",
        (project_id, quote["material_code"]),
    )
    conn.execute(
        "UPDATE price_quote SET selected=1 WHERE id=? AND project_id=?",
        (quote_id, project_id),
    )


def quote_count(conn, project_id, material_code):
    row = conn.execute(
        "SELECT COUNT(*) AS n FROM price_quote WHERE project_id=? AND material_code=?",
        (project_id, material_code),
    ).fetchone()
    return int(row["n"])
