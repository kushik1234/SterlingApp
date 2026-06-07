"""
Sterling Manufacturing — Client Order Portal
=============================================
A Flask web application that lets retail clients (like Staples or Grand & Toy)
browse products, place orders, and track their order history.

Stack chosen to mirror what Sterling described in the job posting:
  - Python (Flask) for the backend        → shows Python capability
  - SQLite for data persistence           → shows SQL / database thinking
  - Vanilla JS on the frontend            → no React, no Vue, just the DOM
  - QWeb-style Jinja2 templates           → mirrors Odoo's templating approach

Author: Kushik
"""

from flask import Flask, render_template, request, jsonify, session, redirect, url_for
import sqlite3
import os
from datetime import datetime

# ---------------------------------------------------------------------------
# App Setup
# ---------------------------------------------------------------------------

app = Flask(__name__)
# Secret key is required for Flask's session (cookie-based login state).
# In production this would come from an environment variable, never hardcoded.
app.secret_key = os.environ.get("SECRET_KEY", "dev-secret-change-in-prod")

DATABASE = "sterling.db"


# ---------------------------------------------------------------------------
# Database helpers
# ---------------------------------------------------------------------------

def get_db():
    """
    Open a connection to the SQLite database.

    We use row_factory = sqlite3.Row so that query results behave like
    dictionaries: row["product_name"] instead of row[2].
    This is a common pattern in Flask apps before you add an ORM like
    SQLAlchemy (which is what Odoo uses under the hood).
    """
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """
    Create the schema and seed demo data on first run.

    SQL concepts demonstrated here:
      - PRIMARY KEY         → unique identifier for each row
      - FOREIGN KEY         → links orders to clients and products (referential integrity)
      - TEXT / REAL / INTEGER → SQLite's type system
      - DEFAULT             → auto-set values (timestamps, status)
      - CHECK               → simple validation at the DB layer

    Why SQLite and not PostgreSQL?
      SQLite is a file-based database — perfect for a self-contained portfolio
      project. Sterling runs Odoo which uses PostgreSQL; the SQL syntax is
      nearly identical, so this transfers directly.
    """
    conn = get_db()
    c = conn.cursor()

    # --- Clients table ---
    # Each retail partner (Staples, Grand & Toy, Hamster) is a client.
    c.execute("""
        CREATE TABLE IF NOT EXISTS clients (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            name        TEXT    NOT NULL,
            email       TEXT    NOT NULL UNIQUE,
            password    TEXT    NOT NULL,
            company     TEXT    NOT NULL,
            created_at  TEXT    DEFAULT (datetime('now'))
        )
    """)

    # --- Products table ---
    # Inventory items that clients can order.
    c.execute("""
        CREATE TABLE IF NOT EXISTS products (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            sku         TEXT    NOT NULL UNIQUE,
            name        TEXT    NOT NULL,
            category    TEXT    NOT NULL,
            unit_price  REAL    NOT NULL CHECK(unit_price >= 0),
            stock_qty   INTEGER NOT NULL DEFAULT 0 CHECK(stock_qty >= 0),
            description TEXT
        )
    """)

    # --- Orders table ---
    # A single order belongs to one client and can contain many line items.
    # The status column uses a CHECK constraint to enforce the workflow:
    #   pending → confirmed → shipped → delivered
    c.execute("""
        CREATE TABLE IF NOT EXISTS orders (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            client_id   INTEGER NOT NULL REFERENCES clients(id),
            status      TEXT    NOT NULL DEFAULT 'pending'
                            CHECK(status IN ('pending','confirmed','shipped','delivered','cancelled')),
            notes       TEXT,
            created_at  TEXT    DEFAULT (datetime('now')),
            updated_at  TEXT    DEFAULT (datetime('now'))
        )
    """)

    # --- Order line items table ---
    # Each row is one product on one order, with the price locked at order time.
    # We store unit_price here even though it's on the product — this is
    # intentional: if the product price changes tomorrow, historical orders
    # should still show what the client actually paid.
    c.execute("""
        CREATE TABLE IF NOT EXISTS order_items (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id    INTEGER NOT NULL REFERENCES orders(id),
            product_id  INTEGER NOT NULL REFERENCES products(id),
            quantity    INTEGER NOT NULL CHECK(quantity > 0),
            unit_price  REAL    NOT NULL
        )
    """)

    # --- Seed demo data (only if tables are empty) ---
    if c.execute("SELECT COUNT(*) FROM clients").fetchone()[0] == 0:
        _seed_demo_data(c)

    conn.commit()
    conn.close()


def _seed_demo_data(c):
    """Insert realistic demo data so the app is immediately usable."""

    # Demo clients (passwords stored in plaintext here for simplicity;
    # in production use werkzeug.security.generate_password_hash)
    clients = [
        ("Sarah Chen",    "sarah@staples.ca",    "staples123",  "Staples Canada"),
        ("Marc Tremblay", "marc@grandandtoy.ca", "gt2024",      "Grand & Toy"),
        ("Ayasha Okafor", "ayasha@hamster.ca",   "hamster99",   "Hamster"),
    ]
    c.executemany(
        "INSERT INTO clients (name, email, password, company) VALUES (?,?,?,?)",
        clients
    )

    # Demo product catalogue
    products = [
        ("STR-001", "Standard Envelope Box (500ct)",    "Envelopes",     24.99,  150, "White #10 business envelopes"),
        ("STR-002", "Premium Letterhead Pack (250ct)",  "Paper",         34.50,   80, "96 bright, 24lb letterhead stock"),
        ("STR-003", "Carbonless Form Set 3-Part",       "Forms",         18.75,  200, "Snap-set, 8.5x11"),
        ("STR-004", "Thermal Label Roll 4x6",           "Labels",        12.00,  500, "Compatible with Zebra/Dymo"),
        ("STR-005", "Hanging File Folders (25pk)",      "Filing",         9.25,  300, "Letter size, assorted tabs"),
        ("STR-006", "Recycled Copy Paper Case (10rm)",  "Paper",         54.00,   60, "92 bright, FSC certified"),
        ("STR-007", "Index Dividers 8-Tab (12 sets)",   "Filing",        15.99,  180, "Multicolor, pre-printed A-Z"),
        ("STR-008", "Mailing Labels 1x4 (500ct)",       "Labels",         8.50,  400, "Laser/inkjet compatible"),
    ]
    c.executemany(
        "INSERT INTO products (sku, name, category, unit_price, stock_qty, description) VALUES (?,?,?,?,?,?)",
        products
    )

    # Demo orders for Staples (client_id = 1)
    c.execute(
        "INSERT INTO orders (client_id, status, notes) VALUES (1, 'delivered', 'Rush order — Q1 restock')"
    )
    order1 = c.lastrowid
    c.executemany(
        "INSERT INTO order_items (order_id, product_id, quantity, unit_price) VALUES (?,?,?,?)",
        [(order1, 1, 10, 24.99), (order1, 3, 20, 18.75), (order1, 6, 5, 54.00)]
    )

    c.execute(
        "INSERT INTO orders (client_id, status) VALUES (1, 'confirmed')"
    )
    order2 = c.lastrowid
    c.executemany(
        "INSERT INTO order_items (order_id, product_id, quantity, unit_price) VALUES (?,?,?,?)",
        [(order2, 2, 8, 34.50), (order2, 4, 15, 12.00)]
    )

    # Demo order for Grand & Toy (client_id = 2)
    c.execute(
        "INSERT INTO orders (client_id, status, notes) VALUES (2, 'shipped', 'Attention: Loading dock B')"
    )
    order3 = c.lastrowid
    c.executemany(
        "INSERT INTO order_items (order_id, product_id, quantity, unit_price) VALUES (?,?,?,?)",
        [(order3, 5, 12, 9.25), (order3, 7, 6, 15.99), (order3, 8, 30, 8.50)]
    )


# ---------------------------------------------------------------------------
# Routes — Authentication
# ---------------------------------------------------------------------------

@app.route("/")
def index():
    """Root: redirect to portal if logged in, otherwise to login page."""
    if "client_id" in session:
        return redirect(url_for("portal"))
    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    """
    GET  → render the login form
    POST → validate credentials, set session, redirect to portal

    Flask's session is a signed cookie — the server sets it, the browser
    stores it, and it's sent with every subsequent request. This is how
    Odoo's portal login works at the HTTP level too.
    """
    error = None

    if request.method == "POST":
        email    = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        conn = get_db()
        # Parameterised query — the ? placeholders prevent SQL injection.
        # Never build queries with f-strings or string concatenation.
        client = conn.execute(
            "SELECT * FROM clients WHERE LOWER(email) = ? AND password = ?",
            (email, password)
        ).fetchone()
        conn.close()

        if client:
            # Store the client's ID and name in the session cookie
            session["client_id"]   = client["id"]
            session["client_name"] = client["name"]
            session["company"]     = client["company"]
            return redirect(url_for("portal"))
        else:
            error = "Invalid email or password."

    return render_template("login.html", error=error)


@app.route("/logout")
def logout():
    """Clear the session and send the user back to login."""
    session.clear()
    return redirect(url_for("login"))


# ---------------------------------------------------------------------------
# Routes — Client Portal
# ---------------------------------------------------------------------------

def login_required(f):
    """
    Simple decorator to protect routes that require a logged-in client.
    In production Flask apps you'd use flask_login, but writing this
    manually shows you understand what the library does underneath.
    """
    from functools import wraps
    @wraps(f)
    def decorated(*args, **kwargs):
        if "client_id" not in session:
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return decorated


@app.route("/portal")
@login_required
def portal():
    """
    Main portal dashboard.
    Shows the client's recent orders and a product catalogue summary.
    """
    conn = get_db()
    client_id = session["client_id"]

    # JOIN orders and order_items to compute the total value of each order.
    # This is a common pattern: aggregate at the DB layer rather than
    # pulling all rows into Python and summing there.
    orders = conn.execute("""
        SELECT
            o.id,
            o.status,
            o.created_at,
            o.notes,
            COUNT(oi.id)              AS item_count,
            SUM(oi.quantity * oi.unit_price) AS total_value
        FROM orders o
        LEFT JOIN order_items oi ON oi.order_id = o.id
        WHERE o.client_id = ?
        GROUP BY o.id
        ORDER BY o.created_at DESC
    """, (client_id,)).fetchall()

    # Summary stats for the dashboard cards
    stats = conn.execute("""
        SELECT
            COUNT(DISTINCT o.id)                                            AS total_orders,
            SUM(oi.quantity * oi.unit_price)                                AS lifetime_spend,
            SUM(CASE WHEN o.status NOT IN ('delivered','cancelled')
                     THEN 1 ELSE 0 END)                                     AS active_orders
        FROM orders o
        LEFT JOIN order_items oi ON oi.order_id = o.id
        WHERE o.client_id = ?
    """, (client_id,)).fetchone()

    conn.close()
    return render_template("portal.html", orders=orders, stats=stats)


@app.route("/portal/catalogue")
@login_required
def catalogue():
    """
    Product catalogue page.
    Clients browse available products and add them to a cart (handled in JS).
    """
    conn = get_db()
    category = request.args.get("category", "")  # optional filter from URL ?category=Paper

    if category:
        products = conn.execute(
            "SELECT * FROM products WHERE category = ? AND stock_qty > 0 ORDER BY category, name",
            (category,)
        ).fetchall()
    else:
        products = conn.execute(
            "SELECT * FROM products WHERE stock_qty > 0 ORDER BY category, name"
        ).fetchall()

    # Distinct categories for the filter buttons
    categories = conn.execute(
        "SELECT DISTINCT category FROM products ORDER BY category"
    ).fetchall()
    conn.close()

    return render_template("catalogue.html",
                           products=products,
                           categories=categories,
                           active_category=category)


@app.route("/portal/order/<int:order_id>")
@login_required
def order_detail(order_id):
    """
    Detail view for a single order.
    Shows all line items with quantities, unit prices, and line totals.
    Note the WHERE clause includes client_id — a client should never be
    able to view another client's order just by changing the URL number.
    """
    conn = get_db()
    client_id = session["client_id"]

    order = conn.execute(
        "SELECT * FROM orders WHERE id = ? AND client_id = ?",
        (order_id, client_id)
    ).fetchone()

    if not order:
        conn.close()
        return "Order not found or access denied", 404

    # JOIN products to get the product name alongside the line item data
    items = conn.execute("""
        SELECT
            p.name          AS product_name,
            p.sku,
            oi.quantity,
            oi.unit_price,
            oi.quantity * oi.unit_price AS line_total
        FROM order_items oi
        JOIN products p ON p.id = oi.product_id
        WHERE oi.order_id = ?
    """, (order_id,)).fetchall()

    order_total = sum(row["line_total"] for row in items)
    conn.close()

    return render_template("order_detail.html",
                           order=order,
                           items=items,
                           order_total=order_total)


# ---------------------------------------------------------------------------
# API Routes — JSON endpoints consumed by vanilla JS
# ---------------------------------------------------------------------------

@app.route("/api/place-order", methods=["POST"])
@login_required
def place_order():
    """
    Accepts a cart payload from the browser and writes it to the database.

    Expected JSON body:
      {
        "items": [
          { "product_id": 1, "quantity": 3 },
          ...
        ],
        "notes": "Optional delivery note"
      }

    Why a separate API route instead of a regular form POST?
    The frontend cart is managed in JS — it's easier to send JSON from JS
    than to encode a dynamic cart into a standard HTML form.
    Odoo's web client uses the same pattern (JSON-RPC to /web/dataset/call_kw).
    """
    data      = request.get_json()
    items     = data.get("items", [])
    notes     = data.get("notes", "")
    client_id = session["client_id"]

    if not items:
        return jsonify({"success": False, "error": "Cart is empty"}), 400

    conn = get_db()

    # Validate stock availability before touching any orders
    for item in items:
        product = conn.execute(
            "SELECT stock_qty, name FROM products WHERE id = ?",
            (item["product_id"],)
        ).fetchone()

        if not product:
            conn.close()
            return jsonify({"success": False, "error": f"Product {item['product_id']} not found"}), 400

        if product["stock_qty"] < item["quantity"]:
            conn.close()
            return jsonify({
                "success": False,
                "error": f"Insufficient stock for {product['name']} (available: {product['stock_qty']})"
            }), 400

    # All stock checks passed — write the order
    try:
        # Create the order header
        cur = conn.execute(
            "INSERT INTO orders (client_id, status, notes) VALUES (?, 'pending', ?)",
            (client_id, notes)
        )
        order_id = cur.lastrowid

        for item in items:
            # Fetch current price — locked at order time
            price = conn.execute(
                "SELECT unit_price FROM products WHERE id = ?",
                (item["product_id"],)
            ).fetchone()["unit_price"]

            conn.execute(
                "INSERT INTO order_items (order_id, product_id, quantity, unit_price) VALUES (?,?,?,?)",
                (order_id, item["product_id"], item["quantity"], price)
            )

            # Decrement stock
            conn.execute(
                "UPDATE products SET stock_qty = stock_qty - ? WHERE id = ?",
                (item["quantity"], item["product_id"])
            )

        conn.commit()
        return jsonify({"success": True, "order_id": order_id})

    except Exception as e:
        conn.rollback()
        return jsonify({"success": False, "error": str(e)}), 500
    finally:
        conn.close()


@app.route("/api/products")
@login_required
def api_products():
    """
    Returns product list as JSON — used by the cart to look up prices
    and names when building the order summary without a page reload.
    """
    conn = get_db()
    products = conn.execute(
        "SELECT id, sku, name, category, unit_price, stock_qty FROM products WHERE stock_qty > 0"
    ).fetchall()
    conn.close()
    return jsonify([dict(p) for p in products])


# ---------------------------------------------------------------------------
# Internal Inventory Dashboard (bonus: shows understanding of multi-role apps)
# ---------------------------------------------------------------------------

@app.route("/inventory")
def inventory():
    """
    Internal inventory view — not client-facing, just shows all products
    and stock levels. In a real app this would be behind staff authentication.
    Demonstrates that the same database can serve multiple interfaces.
    """
    conn = get_db()

    # Find products that are running low (arbitrary threshold: < 100 units)
    inventory = conn.execute("""
        SELECT
            p.*,
            COALESCE(SUM(oi.quantity), 0) AS units_ordered,
            CASE WHEN p.stock_qty < 100 THEN 1 ELSE 0 END AS low_stock
        FROM products p
        LEFT JOIN order_items oi ON oi.product_id = p.id
        GROUP BY p.id
        ORDER BY p.category, p.name
    """).fetchall()

    conn.close()
    return render_template("inventory.html", inventory=inventory)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    init_db()   # Create schema + seed data on first run
    # debug=True enables auto-reload on file changes and the interactive
    # debugger — never use debug=True in production
    app.run(debug=True, port=5000)
