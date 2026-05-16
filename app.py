"""
Sales API — Flask + SQLite
Zapier-compatible REST endpoints
"""

import sqlite3
from flask import Flask, jsonify, request, g

app = Flask(__name__)
DB = "sales.db"

# ── DB helpers ──────────────────────────────────────────────────────────────

def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB)
        g.db.row_factory = sqlite3.Row
    return g.db

@app.teardown_appcontext
def close_db(_):
    db = g.pop("db", None)
    if db:
        db.close()

def rows_to_list(rows):
    return [dict(r) for r in rows]

# ── Utility ──────────────────────────────────────────────────────────────────

def paginate(query, params=()):
    page  = max(int(request.args.get("page", 1)), 1)
    limit = min(int(request.args.get("limit", 20)), 100)
    offset = (page - 1) * limit
    rows = get_db().execute(f"{query} LIMIT ? OFFSET ?", (*params, limit, offset)).fetchall()
    return rows_to_list(rows), page, limit

# ── Root ─────────────────────────────────────────────────────────────────────

@app.route("/")
def index():
    return jsonify({
        "name": "Sales API",
        "version": "1.0",
        "endpoints": [
            "/customers", "/customers/<id>",
            "/products",  "/products/<id>",
            "/orders",    "/orders/<id>",
            "/order_items",
            "/sales_reps",
            "/summary/stats",
            "/summary/top_products",
            "/summary/revenue_by_month",
        ]
    })

# ── Customers ─────────────────────────────────────────────────────────────────

@app.route("/customers")
def list_customers():
    data, page, limit = paginate("SELECT * FROM customers ORDER BY id")
    return jsonify({"page": page, "limit": limit, "data": data})

@app.route("/customers/<int:cid>")
def get_customer(cid):
    row = get_db().execute("SELECT * FROM customers WHERE id=?", (cid,)).fetchone()
    if not row:
        return jsonify({"error": "Not found"}), 404
    customer = dict(row)
    orders = get_db().execute(
        "SELECT id, status, total, created_at FROM orders WHERE customer_id=? ORDER BY created_at DESC",
        (cid,)
    ).fetchall()
    customer["orders"] = rows_to_list(orders)
    return jsonify(customer)

# ── Products ──────────────────────────────────────────────────────────────────

@app.route("/products")
def list_products():
    category = request.args.get("category")
    if category:
        data, page, limit = paginate(
            "SELECT * FROM products WHERE category=? ORDER BY id", (category,)
        )
    else:
        data, page, limit = paginate("SELECT * FROM products ORDER BY id")
    return jsonify({"page": page, "limit": limit, "data": data})

@app.route("/products/<int:pid>")
def get_product(pid):
    row = get_db().execute("SELECT * FROM products WHERE id=?", (pid,)).fetchone()
    if not row:
        return jsonify({"error": "Not found"}), 404
    return jsonify(dict(row))

# ── Orders ────────────────────────────────────────────────────────────────────

@app.route("/orders")
def list_orders():
    status = request.args.get("status")
    rep_id = request.args.get("rep_id")
    conditions, params = [], []
    if status:
        conditions.append("o.status=?"); params.append(status)
    if rep_id:
        conditions.append("o.rep_id=?"); params.append(rep_id)
    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""
    query = f"""
        SELECT o.id, o.status, o.total, o.created_at,
               c.name AS customer_name, c.email AS customer_email,
               s.name AS rep_name
        FROM orders o
        JOIN customers  c ON c.id = o.customer_id
        JOIN sales_reps s ON s.id = o.rep_id
        {where}
        ORDER BY o.created_at DESC
    """
    data, page, limit = paginate(query, tuple(params))
    return jsonify({"page": page, "limit": limit, "data": data})

@app.route("/orders/<int:oid>")
def get_order(oid):
    db  = get_db()
    row = db.execute("""
        SELECT o.*, c.name AS customer_name, c.email AS customer_email,
               s.name AS rep_name, s.region
        FROM orders o
        JOIN customers  c ON c.id = o.customer_id
        JOIN sales_reps s ON s.id = o.rep_id
        WHERE o.id=?
    """, (oid,)).fetchone()
    if not row:
        return jsonify({"error": "Not found"}), 404
    order = dict(row)
    items = db.execute("""
        SELECT oi.quantity, oi.unit_price,
               p.name AS product, p.category
        FROM order_items oi
        JOIN products p ON p.id = oi.product_id
        WHERE oi.order_id=?
    """, (oid,)).fetchall()
    order["items"] = rows_to_list(items)
    return jsonify(order)

# ── Order Items ───────────────────────────────────────────────────────────────

@app.route("/order_items")
def list_order_items():
    data, page, limit = paginate("""
        SELECT oi.id, oi.order_id, oi.quantity, oi.unit_price,
               p.name AS product, p.category
        FROM order_items oi
        JOIN products p ON p.id = oi.product_id
        ORDER BY oi.id
    """)
    return jsonify({"page": page, "limit": limit, "data": data})

# ── Sales Reps ────────────────────────────────────────────────────────────────

@app.route("/sales_reps")
def list_reps():
    rows = get_db().execute("""
        SELECT s.*, COUNT(o.id) AS total_orders,
               ROUND(SUM(o.total),2) AS total_revenue
        FROM sales_reps s
        LEFT JOIN orders o ON o.rep_id = s.id
        GROUP BY s.id ORDER BY total_revenue DESC
    """).fetchall()
    return jsonify(rows_to_list(rows))

# ── Summary / Analytics ───────────────────────────────────────────────────────

@app.route("/summary/stats")
def stats():
    db = get_db()
    row = db.execute("""
        SELECT COUNT(*)                        AS total_orders,
               ROUND(SUM(total),2)            AS total_revenue,
               ROUND(AVG(total),2)            AS avg_order_value,
               COUNT(DISTINCT customer_id)    AS unique_customers
        FROM orders WHERE status != 'cancelled'
    """).fetchone()
    by_status = db.execute("""
        SELECT status, COUNT(*) AS count, ROUND(SUM(total),2) AS revenue
        FROM orders GROUP BY status
    """).fetchall()
    result = dict(row)
    result["by_status"] = rows_to_list(by_status)
    return jsonify(result)

@app.route("/summary/top_products")
def top_products():
    rows = get_db().execute("""
        SELECT p.name, p.category,
               SUM(oi.quantity)                        AS units_sold,
               ROUND(SUM(oi.quantity * oi.unit_price),2) AS revenue
        FROM order_items oi
        JOIN products p ON p.id = oi.product_id
        JOIN orders   o ON o.id = oi.order_id
        WHERE o.status != 'cancelled'
        GROUP BY p.id ORDER BY revenue DESC LIMIT 10
    """).fetchall()
    return jsonify(rows_to_list(rows))

@app.route("/summary/revenue_by_month")
def revenue_by_month():
    rows = get_db().execute("""
        SELECT strftime('%Y-%m', created_at) AS month,
               COUNT(*)                      AS orders,
               ROUND(SUM(total),2)          AS revenue
        FROM orders WHERE status != 'cancelled'
        GROUP BY month ORDER BY month
    """).fetchall()
    return jsonify(rows_to_list(rows))

# ── Run ───────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    app.run(debug=True, port=5000)
