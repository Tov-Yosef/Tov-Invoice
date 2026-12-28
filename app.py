#!/usr/bin/env python3
"""
Tov-Invoice — Generic Invoicing & Job Management System
A lightweight web application for managing SQLite printing databases.
Supports invoice searching, viewing, customer history, 8.5x11 printable invoices and job tickets,
and complete editing and creation of invoices and clients.
"""

import os
import json
import sqlite3
from datetime import datetime
from flask import Flask, render_template, request, redirect, url_for, flash, jsonify, g

app = Flask(__name__)
app.config['SECRET_KEY'] = 'tov-invoice-dev-key-change-me'

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
SETTINGS_FILE = os.path.join(BASE_DIR, "shop_settings.json")


LABEL_PRESETS = {
    "generic": {
        "section_specs": "Job Specifications",
        "section_prep": "Setup & Finishing",
        "spec_materials": "Materials",
        "spec_source": "Source",
        "spec_scope": "Scope / Size",
        "spec_finish_detail": "Finish Detail",
        "spec_tags": "Options / Tags",
        "spec_setup": "Setup / Prep",
        "spec_finishing": "Finishing / Delivery",
        "spec_notes": "Production Notes",
        "ticket_title": "JOB TICKET",
        "signoff_label": "ASSIGNED TO",
    },
    "print": {
        "section_specs": "Paper & Press Specifications",
        "section_prep": "PrePress & Bindery",
        "spec_materials": "Paper Stock",
        "spec_source": "Paper Source",
        "spec_scope": "Paper Size",
        "spec_finish_detail": "Finish Size",
        "spec_tags": "Inks",
        "spec_setup": "PrePress",
        "spec_finishing": "Bindery",
        "spec_notes": "Press Notes",
        "ticket_title": "SHOP JOB TICKET",
        "signoff_label": "PRESS OPERATOR",
    },
    "tech": {
        "section_specs": "Technical Specifications",
        "section_prep": "Discovery & Delivery",
        "spec_materials": "Stack / Platform",
        "spec_source": "Repository / Host",
        "spec_scope": "Scope / Deliverables",
        "spec_finish_detail": "Target Release",
        "spec_tags": "Integrations / Tags",
        "spec_setup": "Discovery / Setup",
        "spec_finishing": "QA / Deployment",
        "spec_notes": "Project Notes",
        "ticket_title": "WORK ORDER",
        "signoff_label": "ENGINEER",
    },
}

def load_shop_settings():
    default_settings = {
        "company_name": "Northwind Studio",
        "tagline": "Client Invoicing & Job Management",
        "address_line1": "100 Market Street, Suite 200",
        "city_state_zip": "Anytown, ST 00000",
        "phone": "(555) 010-0100",
        "email": "billing@example.com",
        "website": "example.com",
        "tax_rate": 6.0,
        "payment_terms": "Net 30 Days",
        "remittance_note": "Thank you for your business! Please include Invoice # with your payment.",
        "label_preset": "generic",
        "labels": dict(LABEL_PRESETS["generic"]),
        "features": {"funnel": False, "scoreboard": False},
    }
    if os.path.exists(SETTINGS_FILE):
        try:
            with open(SETTINGS_FILE, "r") as f:
                loaded = json.load(f)
            labels = dict(LABEL_PRESETS.get(loaded.get("label_preset", "generic"), LABEL_PRESETS["generic"]))
            if isinstance(loaded.get("labels"), dict):
                labels.update(loaded["labels"])
            features = {"funnel": False, "scoreboard": False}
            if isinstance(loaded.get("features"), dict):
                features.update({k: bool(v) for k, v in loaded["features"].items()})
            default_settings.update(loaded)
            default_settings["labels"] = labels
            default_settings["features"] = features
        except Exception:
            pass
    return default_settings


def save_shop_settings(data):
    with open(SETTINGS_FILE, "w") as f:
        json.dump(data, f, indent=2)

def get_local_ip():
    try:
        import socket
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(0.5)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"

@app.context_processor
def inject_globals():
    return {
        'local_ip': get_local_ip(),
        'shop': load_shop_settings()
    }

def get_db():
    if 'db' not in g:
        main_path = os.path.join(DATA_DIR, "example.db")
        if not os.path.exists(main_path):
            # check any db in data dir
            for f in os.listdir(DATA_DIR) if os.path.exists(DATA_DIR) else []:
                if f.endswith(".db"):
                    main_path = os.path.join(DATA_DIR, f)
                    break

        conn = sqlite3.connect(main_path)
        conn.row_factory = sqlite3.Row
        g.db = conn
    return g.db

@app.teardown_appcontext
def close_db(error):
    db = g.pop('db', None)
    if db is not None:
        db.close()

def get_next_invoice_number():
    db = get_db()
    row = db.execute("SELECT \"INV#\" FROM invoices WHERE \"INV#\" GLOB '[0-9]*' ORDER BY CAST(\"INV#\" AS INTEGER) DESC LIMIT 1").fetchone()
    if row and row[0]:
        try:
            return str(int(row[0]) + 1)
        except ValueError:
            pass
    return "10001"

def get_next_client_id():
    db = get_db()
    row = db.execute("SELECT \"ID#\" FROM clients WHERE \"ID#\" GLOB '[0-9]*' ORDER BY CAST(\"ID#\" AS INTEGER) DESC LIMIT 1").fetchone()
    if row and row[0]:
        try:
            return f"{int(row[0]) + 1:04d}"
        except ValueError:
            pass
    return "0001"

def query_invoices(search="", status="", page=1, per_page=30):
    db = get_db()
    where_clauses = ["i.\"INV#\" IS NOT NULL AND i.\"INV#\" != ''"]
    params = []

    if search:
        s = f"%{search.strip()}%"
        where_clauses.append("(i.\"INV#\" LIKE ? OR c.\"Buyer\" LIKE ? OR c.\"Full_Name\" LIKE ? OR i.\"Description\" LIKE ? OR i.\"Customer_PO\" LIKE ?)")
        params.extend([s, s, s, s, s])

    if status:
        if status.lower() == 'open':
            where_clauses.append("(i.\"Status\" IS NULL OR i.\"Status\" != 'CLOSED')")
        else:
            where_clauses.append("i.\"Status\" = ?")
            params.append(status)

    where_str = " AND ".join(where_clauses)

    count_sql = f"""
        SELECT COUNT(DISTINCT i."INV#")
        FROM invoices i
        LEFT JOIN clients c ON i."ID#" = c."ID#"
        WHERE {where_str}
    """
    total = db.execute(count_sql, params).fetchone()[0]

    offset = (page - 1) * per_page
    sql = f"""
        SELECT 
            i."INV#",
            i."ID#",
            MAX(i."Invoice_Date") as Invoice_Date,
            MAX(i."Status") as Status,
            MAX(i."Customer_PO") as Customer_PO,
            GROUP_CONCAT(i."Description", ' | ') as Descriptions,
            SUM(CASE WHEN i."Price" GLOB '*[0-9]*' THEN CAST(i."Price" AS REAL) ELSE 0 END) as Sum_Price,
            MAX(i."TOTAL") as TOTAL,
            MAX(i."Sub_Total_Goods") as Sub_Total_Goods,
            MAX(i."Due_Date") as Due_Date,
            c."Buyer",
            c."Full_Name",
            c."Phone_1"
        FROM invoices i
        LEFT JOIN clients c ON i."ID#" = c."ID#"
        WHERE {where_str}
        GROUP BY i."INV#"
        ORDER BY i.rowid DESC
        LIMIT ? OFFSET ?
    """
    query_params = list(params) + [per_page, offset]
    rows = db.execute(sql, query_params).fetchall()

    total_pages = (total + per_page - 1) // per_page
    return rows, total, total_pages

def get_invoice_by_num(inv_num, from_archive=False):
    db = get_db()
    table = "archives" if from_archive else "invoices"

    rows = db.execute(f'SELECT * FROM {table} WHERE "INV#" = ?', (inv_num,)).fetchall()
    if not rows:
        return None, None, None

    items = [dict(r) for r in rows]
    header = dict(items[0])
    client = None
    if header.get("ID#"):
        c_row = db.execute('SELECT * FROM clients WHERE "ID#" = ?', (header["ID#"],)).fetchone()
        if c_row:
            client = dict(c_row)

    return header, items, client

# =========================================================================
# ROUTES: Invoices
# =========================================================================

@app.route("/")
def index():
    search = request.args.get("q", "").strip()
    status = request.args.get("status", "").strip()
    try:
        page = int(request.args.get("page", 1))
    except ValueError:
        page = 1

    invoices, total, total_pages = query_invoices(search=search, status=status, page=page, per_page=30)
    return render_template("index.html", 
                           invoices=invoices, 
                           search=search, 
                           status=status, 
                           page=page, 
                           total=total, 
                           total_pages=total_pages)

@app.route("/invoice/<inv_num>")
def invoice_detail(inv_num):
    header, items, client = get_invoice_by_num(inv_num, from_archive=False)
    if not header:
        return f"Invoice #{inv_num} not found", 404
    return render_template("invoice_detail.html", header=header, items=items, client=client, is_archive=False)

@app.route("/invoice/new", methods=["GET", "POST"])
def invoice_new():
    db = get_db()
    shop = load_shop_settings()

    if request.method == "POST":
        inv_num = request.form.get("inv_num", "").strip() or get_next_invoice_number()
        client_id = request.form.get("client_id", "").strip()
        inv_date = request.form.get("invoice_date", "").strip() or datetime.today().strftime('%m/%d/%Y')
        due_date = request.form.get("due_date", "").strip()
        paid_date = request.form.get("paid_date", "").strip()
        customer_po = request.form.get("customer_po", "").strip()
        status = request.form.get("status", "INVOICED").strip()

        paper = request.form.get("paper", "").strip()
        paper_source = request.form.get("paper_source", "").strip()
        paper_size = request.form.get("paper_size", "").strip()
        finish_size = request.form.get("finish_size", "").strip()
        inks = request.form.get("inks", "").strip()
        num_up = request.form.get("num_up", "").strip()
        prepress = request.form.get("prepress", "").strip()
        bindery = request.form.get("bindery", "").strip()
        shipping = request.form.get("shipping", "").strip()
        order_notes = request.form.get("order_notes", "").strip()

        tax_rate = request.form.get("tax_rate", str(shop.get("tax_rate", 7.5))).strip()
        tax = request.form.get("tax", "0").strip()
        deposit = request.form.get("deposit", "0").strip()
        total = request.form.get("total", "0").strip()
        subtotal = request.form.get("subtotal", "0").strip()

        descriptions = request.form.getlist("item_description[]")
        quantities = request.form.getlist("item_qty[]")
        prices = request.form.getlist("item_price[]")
        finish_sizes = request.form.getlist("item_finish_size[]")

        if not descriptions or all(d.strip() == "" for d in descriptions):
            descriptions = ["Printing Services"]
            quantities = ["1"]
            prices = [subtotal or "0.00"]
            finish_sizes = [finish_size]

        for i, desc in enumerate(descriptions):
            qty = quantities[i] if i < len(quantities) else ""
            price = prices[i] if i < len(prices) else ""
            fsize = finish_sizes[i] if i < len(finish_sizes) else finish_size
            
            db.execute("""
                INSERT INTO invoices (
                    "ID#", "INV#", "Status", "Description", "Qty", "Price",
                    "Sub_Total_Goods", "Tax_Rate", "Tax", "TOTAL", "Deposit",
                    "Customer_PO", "Invoice_Date", "Due_Date", "Paid_Date",
                    "spec_materials", "spec_source", "spec_scope", "spec_finish_detail",
                    "spec_tags", "#_Up", "spec_setup", "spec_finishing", "Shipping", "Order_Notes", "Today"
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                client_id, inv_num, status, desc, qty, price,
                subtotal, tax_rate, tax, total, deposit,
                customer_po, inv_date, due_date, paid_date,
                paper, paper_source, paper_size, fsize,
                inks, num_up, prepress, bindery, shipping, order_notes,
                datetime.today().strftime('%m/%d/%Y')
            ))

        db.commit()
        flash(f"Invoice #{inv_num} created successfully!", "success")
        return redirect(url_for('invoice_detail', inv_num=inv_num))

    clients = db.execute('SELECT "ID#", "Buyer", "Full_Name", "Bill" FROM clients ORDER BY "Buyer" ASC').fetchall()
    next_inv = get_next_invoice_number()
    today_str = datetime.today().strftime('%m/%d/%Y')
    selected_client_id = request.args.get("client_id", "")

    return render_template("invoice_form.html", 
                           is_new=True, 
                           invoice={}, 
                           items=[], 
                           clients=clients, 
                           next_inv=next_inv, 
                           today_str=today_str,
                           selected_client_id=selected_client_id)

@app.route("/invoice/<inv_num>/edit", methods=["GET", "POST"])
def invoice_edit(inv_num):
    db = get_db()
    header, items, client = get_invoice_by_num(inv_num, from_archive=False)
    if not header:
        return f"Invoice #{inv_num} not found", 404

    if request.method == "POST":
        new_inv_num = request.form.get("inv_num", "").strip() or inv_num
        client_id = request.form.get("client_id", "").strip()
        inv_date = request.form.get("invoice_date", "").strip()
        due_date = request.form.get("due_date", "").strip()
        paid_date = request.form.get("paid_date", "").strip()
        customer_po = request.form.get("customer_po", "").strip()
        status = request.form.get("status", "INVOICED").strip()

        paper = request.form.get("paper", "").strip()
        paper_source = request.form.get("paper_source", "").strip()
        paper_size = request.form.get("paper_size", "").strip()
        finish_size = request.form.get("finish_size", "").strip()
        inks = request.form.get("inks", "").strip()
        num_up = request.form.get("num_up", "").strip()
        prepress = request.form.get("prepress", "").strip()
        bindery = request.form.get("bindery", "").strip()
        shipping = request.form.get("shipping", "").strip()
        order_notes = request.form.get("order_notes", "").strip()

        tax_rate = request.form.get("tax_rate", "").strip()
        tax = request.form.get("tax", "").strip()
        deposit = request.form.get("deposit", "").strip()
        total = request.form.get("total", "").strip()
        subtotal = request.form.get("subtotal", "").strip()

        descriptions = request.form.getlist("item_description[]")
        quantities = request.form.getlist("item_qty[]")
        prices = request.form.getlist("item_price[]")
        finish_sizes = request.form.getlist("item_finish_size[]")

        db.execute('DELETE FROM invoices WHERE "INV#" = ?', (inv_num,))

        for i, desc in enumerate(descriptions):
            qty = quantities[i] if i < len(quantities) else ""
            price = prices[i] if i < len(prices) else ""
            fsize = finish_sizes[i] if i < len(finish_sizes) else finish_size
            
            db.execute("""
                INSERT INTO invoices (
                    "ID#", "INV#", "Status", "Description", "Qty", "Price",
                    "Sub_Total_Goods", "Tax_Rate", "Tax", "TOTAL", "Deposit",
                    "Customer_PO", "Invoice_Date", "Due_Date", "Paid_Date",
                    "spec_materials", "spec_source", "spec_scope", "spec_finish_detail",
                    "spec_tags", "#_Up", "spec_setup", "spec_finishing", "Shipping", "Order_Notes", "Today"
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                client_id, new_inv_num, status, desc, qty, price,
                subtotal, tax_rate, tax, total, deposit,
                customer_po, inv_date, due_date, paid_date,
                paper, paper_source, paper_size, fsize,
                inks, num_up, prepress, bindery, shipping, order_notes,
                datetime.today().strftime('%m/%d/%Y')
            ))

        db.commit()
        flash(f"Invoice #{new_inv_num} updated successfully!", "success")
        return redirect(url_for('invoice_detail', inv_num=new_inv_num))

    clients = db.execute('SELECT "ID#", "Buyer", "Full_Name", "Bill" FROM clients ORDER BY "Buyer" ASC').fetchall()
    return render_template("invoice_form.html", 
                           is_new=False, 
                           invoice=header, 
                           items=items, 
                           clients=clients, 
                           next_inv=inv_num, 
                           today_str=header.get('Invoice_Date', ''),
                           selected_client_id=header.get('ID#', ''))

@app.route("/invoice/<inv_num>/quick-status", methods=["POST"])
def invoice_quick_status(inv_num):
    new_status = request.form.get("status", "").strip()
    db = get_db()
    db.execute('UPDATE invoices SET "Status" = ? WHERE "INV#" = ?', (new_status, inv_num))
    db.commit()
    flash(f"Invoice #{inv_num} status changed to {new_status}", "success")
    return redirect(request.referrer or url_for('invoice_detail', inv_num=inv_num))

@app.route("/invoice/<inv_num>/print")
def invoice_print(inv_num):
    header, items, client = get_invoice_by_num(inv_num, from_archive=False)
    if not header:
        return f"Invoice #{inv_num} not found", 404
    
    subtotal = 0.0
    for it in items:
        try:
            subtotal += float(it["Price"]) if it["Price"] else 0.0
        except ValueError:
            pass
            
    return render_template("invoice_print.html", header=header, items=items, client=client, subtotal=subtotal, is_archive=False)

@app.route("/invoice/<inv_num>/jobticket")
@app.route("/invoice/<inv_num>/job-ticket")
def job_ticket_print(inv_num):
    header, items, client = get_invoice_by_num(inv_num, from_archive=False)
    if not header:
        return f"Invoice #{inv_num} not found", 404
    return render_template("job_ticket_print.html", header=header, items=items, client=client)

# =========================================================================
# ROUTES: Clients
# =========================================================================

@app.route("/clients")
def clients():
    search = request.args.get("q", "").strip()
    try:
        page = int(request.args.get("page", 1))
    except ValueError:
        page = 1
    per_page = 30

    db = get_db()
    where = []
    params = []
    if search:
        s = f"%{search}%"
        where.append("(\"Buyer\" LIKE ? OR \"Full_Name\" LIKE ? OR \"Phone_1\" LIKE ? OR \"Bill\" LIKE ? OR \"ID#\" LIKE ?)")
        params.extend([s, s, s, s, s])

    where_str = f"WHERE {' AND '.join(where)}" if where else ""
    total = db.execute(f"SELECT COUNT(*) FROM clients {where_str}", params).fetchone()[0]

    offset = (page - 1) * per_page
    rows = db.execute(f"""
        SELECT * FROM clients
        {where_str}
        ORDER BY "Buyer" ASC
        LIMIT ? OFFSET ?
    """, params + [per_page, offset]).fetchall()

    total_pages = (total + per_page - 1) // per_page
    return render_template("clients.html", clients=rows, search=search, page=page, total=total, total_pages=total_pages)

@app.route("/client/<client_id>")
def client_detail(client_id):
    db = get_db()
    c_row = db.execute('SELECT * FROM clients WHERE "ID#" = ?', (client_id,)).fetchone()
    if not c_row:
        return f"Client ID #{client_id} not found", 404
    client = dict(c_row)

    invoices = db.execute("""
        SELECT 
            "INV#", MAX("Invoice_Date") as Invoice_Date, MAX("Status") as Status,
            GROUP_CONCAT("Description", ' | ') as Descriptions,
            SUM(CASE WHEN "Price" GLOB '*[0-9]*' THEN CAST("Price" AS REAL) ELSE 0 END) as Sum_Price,
            MAX("TOTAL") as TOTAL
        FROM invoices
        WHERE "ID#" = ? AND "INV#" IS NOT NULL AND "INV#" != ''
        GROUP BY "INV#"
        ORDER BY rowid DESC
    """, (client_id,)).fetchall()

    archives = []
    try:
        archives = db.execute("""
            SELECT 
                "INV#", MAX("Invoice_Date") as Invoice_Date, MAX("Status") as Status,
                GROUP_CONCAT("Description", ' | ') as Descriptions,
                SUM(CASE WHEN "Price" GLOB '*[0-9]*' THEN CAST("Price" AS REAL) ELSE 0 END) as Sum_Price,
                MAX("TOTAL") as TOTAL
            FROM archives
            WHERE "ID#" = ? AND "INV#" IS NOT NULL AND "INV#" != ''
            GROUP BY "INV#"
            ORDER BY rowid DESC
        """, (client_id,)).fetchall()
    except Exception:
        pass

    return render_template("client_detail.html", client=client, invoices=invoices, archives=archives)

@app.route("/client/new", methods=["GET", "POST"])
def client_new():
    db = get_db()
    if request.method == "POST":
        client_id = request.form.get("client_id", "").strip() or get_next_client_id()
        buyer = request.form.get("buyer", "").strip()
        full_name = request.form.get("full_name", "").strip()
        title = request.form.get("title", "").strip()
        phone_1 = request.form.get("phone_1", "").strip()
        phone_2 = request.form.get("phone_2", "").strip()
        fax = request.form.get("fax", "").strip()
        email = request.form.get("email", "").strip()
        web_page = request.form.get("web_page", "").strip()
        tax_id = request.form.get("tax_id", "").strip()
        bill = request.form.get("bill", "").strip()
        ship = request.form.get("ship", "").strip()
        notes = request.form.get("notes", "").strip()

        db.execute("""
            INSERT INTO clients (
                "ID#", "Buyer", "Full_Name", "Title", "Phone_1", "Phone_2",
                "Fax", "Email", "Web_Page", "Tax_ID", "Bill", "Ship", "Notes", "Today"
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            client_id, buyer, full_name, title, phone_1, phone_2,
            fax, email, web_page, tax_id, bill, ship, notes,
            datetime.today().strftime('%m/%d/%Y')
        ))
        db.commit()
        flash(f"Client #{client_id} ({buyer}) created successfully!", "success")
        return redirect(url_for('client_detail', client_id=client_id))

    next_id = get_next_client_id()
    return render_template("client_form.html", is_new=True, client={}, next_id=next_id)

@app.route("/client/<client_id>/edit", methods=["GET", "POST"])
def client_edit(client_id):
    db = get_db()
    c_row = db.execute('SELECT * FROM clients WHERE "ID#" = ?', (client_id,)).fetchone()
    if not c_row:
        return f"Client ID #{client_id} not found", 404
    client = dict(c_row)

    if request.method == "POST":
        buyer = request.form.get("buyer", "").strip()
        full_name = request.form.get("full_name", "").strip()
        title = request.form.get("title", "").strip()
        phone_1 = request.form.get("phone_1", "").strip()
        phone_2 = request.form.get("phone_2", "").strip()
        fax = request.form.get("fax", "").strip()
        email = request.form.get("email", "").strip()
        web_page = request.form.get("web_page", "").strip()
        tax_id = request.form.get("tax_id", "").strip()
        bill = request.form.get("bill", "").strip()
        ship = request.form.get("ship", "").strip()
        notes = request.form.get("notes", "").strip()

        db.execute("""
            UPDATE clients SET
                "Buyer" = ?, "Full_Name" = ?, "Title" = ?, "Phone_1" = ?, "Phone_2" = ?,
                "Fax" = ?, "Email" = ?, "Web_Page" = ?, "Tax_ID" = ?, "Bill" = ?, "Ship" = ?,
                "Notes" = ?, "Mod_Date" = ?
            WHERE "ID#" = ?
        """, (
            buyer, full_name, title, phone_1, phone_2,
            fax, email, web_page, tax_id, bill, ship,
            notes, datetime.today().strftime('%m/%d/%Y'), client_id
        ))
        db.commit()
        flash(f"Client #{client_id} ({buyer}) updated successfully!", "success")
        return redirect(url_for('client_detail', client_id=client_id))

    return render_template("client_form.html", is_new=False, client=client, next_id=client_id)

# =========================================================================
# ROUTES: Archives
# =========================================================================

@app.route("/archives")
def archives():
    search = request.args.get("q", "").strip()
    try:
        page = int(request.args.get("page", 1))
    except ValueError:
        page = 1
    per_page = 30

    db = get_db()
    where = ["a.\"INV#\" IS NOT NULL AND a.\"INV#\" != ''"]
    params = []
    if search:
        s = f"%{search}%"
        where.append("(a.\"INV#\" LIKE ? OR c.\"Buyer\" LIKE ? OR c.\"Full_Name\" LIKE ? OR a.\"Description\" LIKE ?)")
        params.extend([s, s, s, s])

    where_str = " AND ".join(where)
    total = db.execute(f"""
        SELECT COUNT(DISTINCT a."INV#")
        FROM archives a
        LEFT JOIN clients c ON a."ID#" = c."ID#"
        WHERE {where_str}
    """, params).fetchone()[0]

    offset = (page - 1) * per_page
    rows = db.execute(f"""
        SELECT 
            a."INV#",
            a."ID#",
            MAX(a."Invoice_Date") as Invoice_Date,
            MAX(a."Status") as Status,
            GROUP_CONCAT(a."Description", ' | ') as Descriptions,
            SUM(CASE WHEN a."Price" GLOB '*[0-9]*' THEN CAST(a."Price" AS REAL) ELSE 0 END) as Sum_Price,
            MAX(a."TOTAL") as TOTAL,
            c."Buyer",
            c."Full_Name"
        FROM archives a
        LEFT JOIN clients c ON a."ID#" = c."ID#"
        WHERE {where_str}
        GROUP BY a."INV#"
        ORDER BY a.rowid DESC
        LIMIT ? OFFSET ?
    """, params + [per_page, offset]).fetchall()

    total_pages = (total + per_page - 1) // per_page
    return render_template("archives.html", records=rows, search=search, page=page, total=total, total_pages=total_pages)

@app.route("/archive/<inv_num>")
def archive_detail(inv_num):
    header, items, client = get_invoice_by_num(inv_num, from_archive=True)
    if not header:
        return f"Archive Invoice #{inv_num} not found", 404
    return render_template("invoice_detail.html", header=header, items=items, client=client, is_archive=True)

@app.route("/archive/<inv_num>/print")
def archive_print(inv_num):
    header, items, client = get_invoice_by_num(inv_num, from_archive=True)
    if not header:
        return f"Archive Invoice #{inv_num} not found", 404
    
    subtotal = 0.0
    for it in items:
        try:
            subtotal += float(it["Price"]) if it["Price"] else 0.0
        except ValueError:
            pass
            
    return render_template("invoice_print.html", header=header, items=items, client=client, subtotal=subtotal, is_archive=True)

# =========================================================================
# ROUTES: Shop Settings
# =========================================================================

@app.route("/funnel")
def funnel():
    if not load_shop_settings().get("features", {}).get("funnel"):
        return redirect(url_for("index"))
    db = get_db()
    rows = db.execute("""
        SELECT p.*, c.Buyer AS client_name
        FROM crm_pipeline p
        LEFT JOIN clients c ON c."ID#" = p.client_id
        ORDER BY p.updated_at DESC
    """).fetchall()
    return render_template("funnel.html", rows=rows)

@app.route("/scoreboard")
def scoreboard():
    if not load_shop_settings().get("features", {}).get("scoreboard"):
        return redirect(url_for("index"))
    db = get_db()
    cfg = db.execute("SELECT * FROM scoreboard_config WHERE id = 1").fetchone()
    tasks = db.execute("SELECT * FROM work_tasks ORDER BY priority_rank ASC, id DESC").fetchall()
    return render_template("scoreboard.html", config=cfg, tasks=tasks)

@app.route("/settings", methods=["GET", "POST"])
def settings():
    shop = load_shop_settings()
    if request.method == "POST":
        shop["company_name"] = request.form.get("company_name", "").strip() or "Northwind Studio"
        shop["tagline"] = request.form.get("tagline", "").strip()
        shop["address_line1"] = request.form.get("address_line1", "").strip()
        shop["city_state_zip"] = request.form.get("city_state_zip", "").strip()
        shop["phone"] = request.form.get("phone", "").strip()
        shop["email"] = request.form.get("email", "").strip()
        shop["website"] = request.form.get("website", "").strip()
        try:
            shop["tax_rate"] = float(request.form.get("tax_rate", 6.0))
        except ValueError:
            shop["tax_rate"] = 6.0
        shop["payment_terms"] = request.form.get("payment_terms", "").strip()
        shop["remittance_note"] = request.form.get("remittance_note", "").strip()
        preset = request.form.get("label_preset", "generic")
        shop["label_preset"] = preset
        if preset in LABEL_PRESETS:
            shop["labels"] = dict(LABEL_PRESETS[preset])
        else:
            for key in ("spec_materials", "spec_source", "spec_scope", "spec_setup", "spec_finishing", "spec_tags"):
                val = request.form.get(f"lbl_{key}", "").strip()
                if val:
                    shop["labels"][key] = val
        shop["features"] = {
            "funnel": bool(request.form.get("feature_funnel")),
            "scoreboard": bool(request.form.get("feature_scoreboard")),
        }
        save_shop_settings(shop)
        flash("Settings updated successfully!", "success")
        return redirect(url_for("settings"))

    return render_template("settings.html", shop=shop)

if __name__ == "__main__":
    local_ip = get_local_ip()
    print("=================================================================")
    print(" Tov-Invoice Starting...")
    print(" Local access:    http://localhost:5000")
    print(f" Network access:  http://{local_ip}:5000")
    print(" Press Ctrl+C to stop.")
    print("=================================================================")
    app.run(host="0.0.0.0", port=5000, debug=False)
