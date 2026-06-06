#!/usr/bin/env python3
"""
Bheeshma Organic - Production Backend
Works with PostgreSQL (Neon/Supabase) OR SQLite (local dev)
Deploy to Railway. Set DATABASE_URL env var for PostgreSQL.
Admin Password: Bunnyvarma@99
"""
import os, json, time
from datetime import datetime
from flask import Flask, request, jsonify
from flask_cors import CORS

DATABASE_URL = os.environ.get("DATABASE_URL", "")
USE_PG = bool(DATABASE_URL)
ADMIN_PASS = os.environ.get("ADMIN_PASSWORD", "Bunnyvarma@99")
PORT = int(os.environ.get("PORT", 5000))

if USE_PG:
    import psycopg2, psycopg2.extras
    print("Using PostgreSQL")
else:
    import sqlite3
    SQLITE_DB = os.path.join(os.path.dirname(__file__), 'bheeshma.db')
    print("Using SQLite (local)")

app = Flask(__name__)
CORS(app, origins="*")

def get_conn():
    if USE_PG:
        return psycopg2.connect(DATABASE_URL, cursor_factory=psycopg2.extras.RealDictCursor)
    c = sqlite3.connect(SQLITE_DB)
    c.row_factory = sqlite3.Row
    return c

def ph():
    return "%s" if USE_PG else "?"

def is_admin():
    p = request.headers.get('X-Admin-Password','') or (request.get_json(silent=True) or {}).get('admin_password','')
    return p == ADMIN_PASS

def fmt_inr(n):
    try: return f"Rs.{int(float(n)):,}"
    except: return str(n)

def init_db():
    conn = get_conn()
    cur = conn.cursor()
    stmts = []
    if USE_PG:
        stmts = [
            """CREATE TABLE IF NOT EXISTS products(id SERIAL PRIMARY KEY,name TEXT NOT NULL,category TEXT DEFAULT '',ingredients TEXT DEFAULT '',img TEXT DEFAULT '',prices TEXT DEFAULT '{}',rating REAL DEFAULT 4.5,sold INTEGER DEFAULT 0,bestseller INTEGER DEFAULT 0,active INTEGER DEFAULT 1,created_at TIMESTAMP DEFAULT NOW())""",
            """CREATE TABLE IF NOT EXISTS orders(id TEXT PRIMARY KEY,customer_name TEXT DEFAULT '',customer_email TEXT DEFAULT '',customer_phone TEXT DEFAULT '',customer_address TEXT DEFAULT '',delivery_date TEXT DEFAULT '',items TEXT DEFAULT '[]',total_amount REAL DEFAULT 0,total_display TEXT DEFAULT '',payment_method TEXT DEFAULT '',payment_status TEXT DEFAULT 'pending',order_status TEXT DEFAULT 'confirmed',delivery_partner TEXT DEFAULT 'shiprocket',awb TEXT DEFAULT '',admin_notes TEXT DEFAULT '',created_at TIMESTAMP DEFAULT NOW(),updated_at TIMESTAMP DEFAULT NOW())""",
            """CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT DEFAULT '',updated_at TIMESTAMP DEFAULT NOW())""",
            """CREATE TABLE IF NOT EXISTS delivery_partners(id SERIAL PRIMARY KEY,name TEXT DEFAULT '',key TEXT UNIQUE,enabled INTEGER DEFAULT 1,api_key TEXT DEFAULT '',api_secret TEXT DEFAULT '',notes TEXT DEFAULT '')""",
            """CREATE TABLE IF NOT EXISTS notifications(id SERIAL PRIMARY KEY,order_id TEXT DEFAULT '',subject TEXT DEFAULT '',body TEXT DEFAULT '',is_read INTEGER DEFAULT 0,created_at TIMESTAMP DEFAULT NOW())""",
            """CREATE TABLE IF NOT EXISTS reviews(id SERIAL PRIMARY KEY,product_id INTEGER DEFAULT 0,user_name TEXT DEFAULT '',user_email TEXT DEFAULT '',rating INTEGER DEFAULT 5,comment TEXT DEFAULT '',created_at TIMESTAMP DEFAULT NOW())""",
        ]
    else:
        stmts = [
            "CREATE TABLE IF NOT EXISTS products(id INTEGER PRIMARY KEY AUTOINCREMENT,name TEXT NOT NULL,category TEXT DEFAULT '',ingredients TEXT DEFAULT '',img TEXT DEFAULT '',prices TEXT DEFAULT '{}',rating REAL DEFAULT 4.5,sold INTEGER DEFAULT 0,bestseller INTEGER DEFAULT 0,active INTEGER DEFAULT 1,created_at TEXT DEFAULT (datetime('now')))",
            "CREATE TABLE IF NOT EXISTS orders(id TEXT PRIMARY KEY,customer_name TEXT DEFAULT '',customer_email TEXT DEFAULT '',customer_phone TEXT DEFAULT '',customer_address TEXT DEFAULT '',delivery_date TEXT DEFAULT '',items TEXT DEFAULT '[]',total_amount REAL DEFAULT 0,total_display TEXT DEFAULT '',payment_method TEXT DEFAULT '',payment_status TEXT DEFAULT 'pending',order_status TEXT DEFAULT 'confirmed',delivery_partner TEXT DEFAULT 'shiprocket',awb TEXT DEFAULT '',admin_notes TEXT DEFAULT '',created_at TEXT DEFAULT (datetime('now')),updated_at TEXT DEFAULT (datetime('now')))",
            "CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT DEFAULT '',updated_at TEXT DEFAULT (datetime('now')))",
            "CREATE TABLE IF NOT EXISTS delivery_partners(id INTEGER PRIMARY KEY AUTOINCREMENT,name TEXT DEFAULT '',key TEXT UNIQUE,enabled INTEGER DEFAULT 1,api_key TEXT DEFAULT '',api_secret TEXT DEFAULT '',notes TEXT DEFAULT '')",
            "CREATE TABLE IF NOT EXISTS notifications(id INTEGER PRIMARY KEY AUTOINCREMENT,order_id TEXT DEFAULT '',subject TEXT DEFAULT '',body TEXT DEFAULT '',is_read INTEGER DEFAULT 0,created_at TEXT DEFAULT (datetime('now')))",
            "CREATE TABLE IF NOT EXISTS reviews(id INTEGER PRIMARY KEY AUTOINCREMENT,product_id INTEGER DEFAULT 0,user_name TEXT DEFAULT '',user_email TEXT DEFAULT '',rating INTEGER DEFAULT 5,comment TEXT DEFAULT '',created_at TEXT DEFAULT (datetime('now')))",
        ]
    for s in stmts:
        cur.execute(s)

    defaults = [('upi_id','8519876903@ybl'),('upi_name','Bheeshma Organic'),('upi_enabled','true'),('razorpay_key',''),('razorpay_enabled','false'),('card_enabled','true'),('cod_enabled','true'),('whatsapp_number','918519876903'),('admin_email','praveenvarmasunkari@gmail.com')]
    for k,v in defaults:
        if USE_PG: cur.execute("INSERT INTO settings(key,value) VALUES(%s,%s) ON CONFLICT(key) DO NOTHING",(k,v))
        else: cur.execute("INSERT OR IGNORE INTO settings(key,value) VALUES(?,?)",(k,v))

    cur.execute("SELECT COUNT(*) as c FROM delivery_partners")
    row = cur.fetchone()
    count = row['c'] if isinstance(row, dict) else row[0]
    if not count:
        partners=[('Shiprocket','shiprocket',1,'','','Fastest, pan-India coverage'),('DTDC','dtdc',1,'','','COD support, wide network'),('Blue Dart','bluedart',1,'','','Premium express'),('India Post','indianpost',1,'','','Government postal, all PINs')]
        for p in partners:
            if USE_PG: cur.execute("INSERT INTO delivery_partners(name,key,enabled,api_key,api_secret,notes) VALUES(%s,%s,%s,%s,%s,%s) ON CONFLICT(key) DO NOTHING",p)
            else: cur.execute("INSERT OR IGNORE INTO delivery_partners(name,key,enabled,api_key,api_secret,notes) VALUES(?,?,?,?,?,?)",p)
    conn.commit()
    conn.close()
    print("Database ready")

# HEALTH
@app.route('/api/health')
def health():
    return jsonify({"ok":True,"db":"postgresql" if USE_PG else "sqlite"})

# PRODUCTS
@app.route('/api/products',methods=['GET'])
def get_products():
    cat=request.args.get('category',''); search=request.args.get('search','')
    where="WHERE active=1"; args=[]
    if cat and cat!='all':
        where+=f" AND category={ph()}"; args.append(cat)
    if search:
        like="ILIKE" if USE_PG else "LIKE"
        where+=f" AND (name {like} {ph()} OR ingredients {like} {ph()})"; args+=[f'%{search}%',f'%{search}%']
    conn=get_conn(); cur=conn.cursor()
    cur.execute(f"SELECT * FROM products {where} ORDER BY bestseller DESC,sold DESC",args)
    result=[]
    for r in cur.fetchall():
        p=dict(r); p['prices']=json.loads(p['prices']) if isinstance(p['prices'],str) else p['prices']; result.append(p)
    conn.close(); return jsonify({"success":True,"products":result})

@app.route('/api/products',methods=['POST'])
def add_product():
    if not is_admin(): return jsonify({"error":"Unauthorized"}),401
    d=request.json; conn=get_conn(); cur=conn.cursor()
    if USE_PG:
        cur.execute("INSERT INTO products(name,category,ingredients,img,prices,rating,bestseller) VALUES(%s,%s,%s,%s,%s,%s,%s) RETURNING id",(d['name'],d['category'],d.get('ingredients',''),d.get('img',''),json.dumps(d['prices']),d.get('rating',4.5),int(d.get('bestseller',0))))
        pid=cur.fetchone()['id']
    else:
        cur.execute("INSERT INTO products(name,category,ingredients,img,prices,rating,bestseller) VALUES(?,?,?,?,?,?,?)",(d['name'],d['category'],d.get('ingredients',''),d.get('img',''),json.dumps(d['prices']),d.get('rating',4.5),int(d.get('bestseller',0))))
        pid=cur.lastrowid
    conn.commit(); conn.close(); return jsonify({"success":True,"id":pid})

@app.route('/api/products/<int:pid>',methods=['PUT'])
def update_product(pid):
    if not is_admin(): return jsonify({"error":"Unauthorized"}),401
    d=request.json; p=ph(); conn=get_conn(); cur=conn.cursor()
    cur.execute(f"UPDATE products SET name={p},category={p},ingredients={p},img={p},prices={p},bestseller={p},active={p} WHERE id={p}",(d['name'],d['category'],d.get('ingredients',''),d.get('img',''),json.dumps(d['prices']),int(d.get('bestseller',0)),int(d.get('active',1)),pid))
    conn.commit(); conn.close(); return jsonify({"success":True})

@app.route('/api/products/<int:pid>',methods=['DELETE'])
def delete_product(pid):
    if not is_admin(): return jsonify({"error":"Unauthorized"}),401
    conn=get_conn(); conn.cursor().execute(f"UPDATE products SET active=0 WHERE id={ph()}",(pid,)); conn.commit(); conn.close(); return jsonify({"success":True})

# ORDERS
@app.route('/api/orders',methods=['POST'])
def create_order():
    d=request.json; oid='BO'+str(int(time.time()*1000))[-7:]; total=float(d.get('total_amount',0)); items=d.get('items',[])
    items_text='\n'.join([f"* {i.get('name','?')} ({i.get('selectedWeight','')}) x{i.get('qty',1)} = {fmt_inr(float(i.get('currentPrice',0))*int(i.get('qty',1)))}" for i in items])
    body=f"ORDER: {oid}\nDate: {datetime.now().strftime('%d/%m/%Y %H:%M')}\nPayment: {d.get('payment_method','')}\n\nCUSTOMER:\n Name: {d.get('customer_name','')}\n Phone: {d.get('customer_phone','')}\n Email: {d.get('customer_email','')}\n Address: {d.get('customer_address','')}\n Delivery: {d.get('delivery_date','')}\n\nITEMS:\n{items_text}\n\nTOTAL: {fmt_inr(total)}"
    p=ph(); conn=get_conn(); cur=conn.cursor()
    cur.execute(f"INSERT INTO orders(id,customer_name,customer_email,customer_phone,customer_address,delivery_date,items,total_amount,total_display,payment_method,payment_status,order_status) VALUES({p},{p},{p},{p},{p},{p},{p},{p},{p},{p},{p},{p})",(oid,d.get('customer_name',''),d.get('customer_email',''),d.get('customer_phone',''),d.get('customer_address',''),d.get('delivery_date',''),json.dumps(items),total,fmt_inr(total),d.get('payment_method',''),'pending','confirmed'))
    cur.execute(f"INSERT INTO notifications(order_id,subject,body) VALUES({p},{p},{p})",(oid,f"New Order {oid} - Bheeshma Organic",body))
    conn.commit(); conn.close(); return jsonify({"success":True,"order_id":oid})

@app.route('/api/orders',methods=['GET'])
def get_orders():
    if not is_admin(): return jsonify({"error":"Unauthorized"}),401
    conn=get_conn(); cur=conn.cursor(); cur.execute("SELECT * FROM orders ORDER BY created_at DESC")
    result=[]
    for r in cur.fetchall():
        o=dict(r); o['items']=json.loads(o.get('items','[]')) if isinstance(o.get('items'),str) else o.get('items',[]); result.append(o)
    conn.close(); return jsonify({"success":True,"orders":result})

@app.route('/api/orders/user/<email>')
def get_user_orders(email):
    conn=get_conn(); cur=conn.cursor(); cur.execute(f"SELECT * FROM orders WHERE customer_email={ph()} ORDER BY created_at DESC",(email,))
    result=[]
    for r in cur.fetchall():
        o=dict(r); o['items']=json.loads(o.get('items','[]')) if isinstance(o.get('items'),str) else o.get('items',[]); result.append(o)
    conn.close(); return jsonify({"success":True,"orders":result})

@app.route('/api/orders/<oid>/status',methods=['PUT'])
def update_order_status(oid):
    if not is_admin(): return jsonify({"error":"Unauthorized"}),401
    status=request.json.get('status') or request.json.get('order_status') or 'confirmed'; now_fn="NOW()" if USE_PG else "datetime('now')"
    conn=get_conn(); conn.cursor().execute(f"UPDATE orders SET order_status={ph()},updated_at={now_fn} WHERE id={ph()}",(status,oid)); conn.commit(); conn.close(); return jsonify({"success":True})

@app.route('/api/orders/<oid>/tracking',methods=['PUT'])
def update_tracking(oid):
    if not is_admin(): return jsonify({"error":"Unauthorized"}),401
    d=request.json; now_fn="NOW()" if USE_PG else "datetime('now')"
    conn=get_conn(); conn.cursor().execute(f"UPDATE orders SET delivery_partner={ph()},awb={ph()},updated_at={now_fn} WHERE id={ph()}",(d.get('delivery_partner','shiprocket'),d.get('awb',''),oid)); conn.commit(); conn.close(); return jsonify({"success":True})

# PAYMENT VERIFY
@app.route('/api/payment/verify',methods=['POST'])
def verify_payment():
    d=request.json; oid=d.get('order_id',''); ref=(d.get('upi_ref','') or '').strip()
    conn=get_conn(); cur=conn.cursor(); cur.execute(f"SELECT * FROM orders WHERE id={ph()}",(oid,)); order=cur.fetchone()
    if not order: conn.close(); return jsonify({"verified":False,"message":"Order not found"})
    order=dict(order); method=(order.get('payment_method') or '').lower()
    if 'cash' in method or 'cod' in method:
        cur.execute(f"UPDATE orders SET payment_status='cod' WHERE id={ph()}",(oid,)); conn.commit(); conn.close(); return jsonify({"verified":True,"message":"Cash on Delivery confirmed"})
    if 'card' in method:
        cur.execute(f"UPDATE orders SET payment_status='paid' WHERE id={ph()}",(oid,)); conn.commit(); conn.close(); return jsonify({"verified":True,"message":"Card payment confirmed"})
    if ref and len(ref)>=6:
        cur.execute(f"UPDATE orders SET payment_status='paid' WHERE id={ph()}",(oid,)); conn.commit(); conn.close(); return jsonify({"verified":True,"message":f"Payment verified! Ref: {ref}"})
    conn.close(); return jsonify({"verified":False,"message":"Enter your UPI transaction ID"})

# SETTINGS
@app.route('/api/settings',methods=['GET'])
def get_settings():
    conn=get_conn(); cur=conn.cursor(); cur.execute("SELECT key,value FROM settings")
    result={r['key']:r['value'] for r in cur.fetchall()}; conn.close(); return jsonify({"success":True,"settings":result})

@app.route('/api/settings',methods=['PUT'])
def update_settings():
    if not is_admin(): return jsonify({"error":"Unauthorized"}),401
    conn=get_conn(); cur=conn.cursor()
    for k,v in request.json.items():
        if USE_PG: cur.execute("INSERT INTO settings(key,value,updated_at) VALUES(%s,%s,NOW()) ON CONFLICT(key) DO UPDATE SET value=EXCLUDED.value",(k,str(v)))
        else: cur.execute("INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)",(k,str(v)))
    conn.commit(); conn.close(); return jsonify({"success":True})

# DELIVERY PARTNERS
@app.route('/api/delivery-partners',methods=['GET'])
def get_partners():
    conn=get_conn(); cur=conn.cursor(); cur.execute("SELECT * FROM delivery_partners ORDER BY id")
    result=[dict(r) for r in cur.fetchall()]; conn.close(); return jsonify({"success":True,"partners":result})

@app.route('/api/delivery-partners/<int:pid>',methods=['PUT'])
def update_partner(pid):
    if not is_admin(): return jsonify({"error":"Unauthorized"}),401
    d=request.json; conn=get_conn(); cur=conn.cursor()
    cur.execute(f"UPDATE delivery_partners SET enabled={ph()},api_key={ph()},api_secret={ph()},notes={ph()} WHERE id={ph()}",(int(d.get('enabled',1)),d.get('api_key',''),d.get('api_secret',''),d.get('notes',''),pid))
    conn.commit(); conn.close(); return jsonify({"success":True})

# NOTIFICATIONS
@app.route('/api/notifications',methods=['GET'])
def get_notifications():
    if not is_admin(): return jsonify({"error":"Unauthorized"}),401
    conn=get_conn(); cur=conn.cursor()
    cur.execute("SELECT * FROM notifications ORDER BY created_at DESC LIMIT 100")
    notifs=[dict(r) for r in cur.fetchall()]
    cur.execute("SELECT COUNT(*) as c FROM notifications WHERE is_read=0")
    unread=cur.fetchone()['c']; conn.close(); return jsonify({"success":True,"notifications":notifs,"unread":unread})

@app.route('/api/notifications/<int:nid>/read',methods=['PUT'])
def mark_read(nid):
    if not is_admin(): return jsonify({"error":"Unauthorized"}),401
    conn=get_conn(); conn.cursor().execute(f"UPDATE notifications SET is_read=1 WHERE id={ph()}",(nid,)); conn.commit(); conn.close(); return jsonify({"success":True})

# REVIEWS
@app.route('/api/reviews/<int:pid>',methods=['GET'])
def get_reviews(pid):
    conn=get_conn(); cur=conn.cursor(); cur.execute(f"SELECT * FROM reviews WHERE product_id={ph()} ORDER BY created_at DESC",(pid,))
    result=[dict(r) for r in cur.fetchall()]; conn.close(); return jsonify({"success":True,"reviews":result})

@app.route('/api/reviews',methods=['POST'])
def add_review():
    d=request.json; conn=get_conn(); cur=conn.cursor()
    cur.execute(f"INSERT INTO reviews(product_id,user_name,user_email,rating,comment) VALUES({ph()},{ph()},{ph()},{ph()},{ph()})",(d['product_id'],d.get('user_name',''),d.get('user_email',''),d['rating'],d.get('comment','')))
    cur.execute(f"SELECT AVG(rating) as a FROM reviews WHERE product_id={ph()}",(d['product_id'],))
    row=cur.fetchone(); avg=row['a'] if row else None
    if avg: cur.execute(f"UPDATE products SET rating={ph()} WHERE id={ph()}",(round(float(avg),1),d['product_id']))
    conn.commit(); conn.close(); return jsonify({"success":True})

@app.route('/api/admin/login',methods=['POST'])
def admin_login():
    if (request.json or {}).get('password')==ADMIN_PASS: return jsonify({"success":True})
    return jsonify({"success":False}),401

# Initialise the database on import so it works under gunicorn/Railway/Render
# (where the module is imported, not run as __main__) AND when run directly.
init_db()

if __name__=='__main__':
    print(f"\n{'='*50}\n  Bheeshma Organic API v2.0\n  http://localhost:{PORT}\n  DB: {'PostgreSQL' if USE_PG else 'SQLite'}\n{'='*50}\n")
    app.run(host='0.0.0.0',port=PORT,debug=True)
