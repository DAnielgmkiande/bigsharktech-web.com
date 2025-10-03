# app.py
from flask import Flask, render_template, request, redirect, url_for, flash, session, jsonify
from flask_login import LoginManager, login_user, login_required, logout_user, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from model import db, Admin, User, Product, Receipt, Customer

import os
from werkzeug.utils import secure_filename
import sqlite3
from datetime import datetime

app = Flask(__name__)
app.config['SECRET_KEY'] = 'your-secret-key'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///site.db'
app.config['UPLOAD_FOLDER'] = os.path.join(os.getcwd(), 'uploads', 'products')
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif'}

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

import math

# Initialize SQLAlchemy app
db.init_app(app)

# Flask-Login setup
login_manager = LoginManager()
login_manager.login_view = 'admin_login'
login_manager.init_app(app)

# --- Real-time logged-in users tracking ---
from threading import Lock
logged_in_users = set()
logged_in_users_lock = Lock()

def add_logged_in_user(user_id):
    with logged_in_users_lock:
        logged_in_users.add(user_id)

def remove_logged_in_user(user_id):
    with logged_in_users_lock:
        logged_in_users.discard(user_id)

def get_logged_in_users():
    with logged_in_users_lock:
        return set(logged_in_users)

@login_manager.user_loader
def load_user(user_id):
    # Try Admin first, then User (use db.session.get for SQLAlchemy 2.0+)
    try:
        uid = int(user_id)
    except Exception:
        return None
    admin = db.session.get(Admin, uid)
    if admin:
        return admin
    return db.session.get(User, uid)

# In-memory storage for submitted orders (for demo purposes)
submitted_orders = []

# Demo session customer (replace with real session logic as needed)
session_customer = {"name": "Demo Customer", "ward": "Demo Ward", "county": "Demo County", "phone": "0712345678"}

# -----------------------
# Routes (keep original order/logic, added submit order routes)
# -----------------------

@app.route('/')
def home():
    return render_template("home.html")

# Original submit_order (kept)
@app.route('/submit_order', methods=['POST'])
def submit_order():
    data = request.json
    customer = session_customer.get("name", "Unknown Customer")
    ward = session_customer.get("ward", "")
    county = session_customer.get("county", "")
    phone = session_customer.get("phone", "")

    if not data or "items" not in data:
        return jsonify({"success": False, "message": "No items submitted"})

    # Expect items as list of dicts with name and price (per your frontend)
    total_items = len(data["items"])
    try:
        total_amount = sum([float(item.get("price", 0)) for item in data["items"]])
    except Exception:
        total_amount = 0.0

    order = {
        "id": len(submitted_orders) + 1,
        "customer": customer,
        "county": county,
        "ward": ward,
        "phone": phone,
        "items": data["items"],
        "total_items": total_items,
        "total_amount": total_amount,
        "date": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    }

    submitted_orders.append(order)

    return jsonify({"success": True, "message": "Order submitted successfully!", "order_id": order["id"]})

# Customer-facing submit order route (keeps behavior consistent)
@app.route("/customer/submit_order", methods=["POST"])
def customer_submit_order():
    data = request.get_json() or {}
    items = data.get("items", [])

    # Collect customer info from demo session_customer or real session if available
    customer = session_customer.get("name", "Demo Customer")
    ward = session_customer.get("ward", "")
    county = session_customer.get("county", "")
    phone = session_customer.get("phone", "")

    if not items:
        return jsonify(status="error", message="No items provided")

    # Calculate totals
    try:
        total_amount = sum([float(item.get("price", 0)) for item in items])
    except Exception:
        total_amount = 0.0

    order = {
        "id": len(submitted_orders) + 1,
        "customer": customer,
        "county": county,
        "ward": ward,
        "phone": phone,
        "items": items,
        "total_items": len(items),
        "total_amount": total_amount,
        "date": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    }

    submitted_orders.append(order)
    return jsonify(status="success", message="Order recorded", order_id=order["id"])

@app.route('/submitted_orders')
def submitted_orders_page():
    # Use the global in-memory submitted_orders list
    return render_template("admin/submitted_orders.html", orders=submitted_orders)

# Admin registration
@app.route('/admin/register', methods=['GET', 'POST'])
def admin_register():
    if request.method == 'POST':
        username = request.form.get('username')
        first_name = request.form.get('first_name')
        second_name = request.form.get('second_name')
        email = request.form.get('email')
        password = request.form.get('password')
        # Check if admin exists
        if Admin.query.filter_by(username=username).first():
            flash('Username already exists.', 'danger')
            return redirect(url_for('admin_register'))
        if Admin.query.filter_by(email=email).first():
            flash('Email already exists.', 'danger')
            return redirect(url_for('admin_register'))
        hashed_password = generate_password_hash(password)
        new_admin = Admin(username=username, first_name=first_name, second_name=second_name, email=email, password=hashed_password)
        db.session.add(new_admin)
        db.session.commit()
        flash('Admin registered successfully!', 'success')
        return redirect(url_for('admin_login'))
    return render_template('admin/admin_register.html')

# Admin login
@app.route('/admin/login', methods=['GET', 'POST'])
def admin_login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        admin = Admin.query.filter_by(username=username).first()
        if admin and check_password_hash(admin.password, password):
            login_user(admin)
            add_logged_in_user(admin.id)
            flash('Login successful!', 'success')
            return redirect(url_for('admin_dashboard'))
        else:
            flash('Invalid username or password.', 'danger')
    return render_template('admin/admin_login.html')

# Admin reset password
@app.route('/admin/reset-password', methods=['GET', 'POST'])
def admin_reset_password():
    if request.method == 'POST':
        username = request.form['username']
        email = request.form['email']
        new_password = request.form['new_password']
        confirm = request.form['confirm_password']

        admin = Admin.query.filter_by(username=username, email=email).first()
        if not admin:
            flash('Admin not found.', 'danger')
        elif new_password != confirm:
            flash('Passwords do not match.', 'danger')
        else:
            admin.password = generate_password_hash(new_password)
            db.session.commit()
            flash('Password reset successful.', 'success')
            return redirect(url_for('admin_login'))

    return render_template('admin/admin_reset_password.html')

# Dashboard
@app.route('/admin/dashboard')
@login_required
def admin_dashboard():
    return render_template('admin/admin_dashboard.html')

# User management
@app.route('/admin/users')
@login_required
def user_management():
    users = User.query.all()
    # Mark status for each user
    logged_in_ids = get_logged_in_users()
    user_list = []
    for user in users:
        status = 'logged in' if user.id in logged_in_ids else 'registered'
        user_list.append({
            'username': user.username,
            'status': status,
            'orders_placed': getattr(user, 'orders_placed', ''),
            'cancelled_orders': getattr(user, 'cancelled_orders', ''),
            'login_time': '',
            'logout_time': ''
        })
    return render_template('admin/user_management.html', users=user_list)

# Calculator (user and admin route)
@app.route('/admin/calculator', methods=['GET', 'POST'], endpoint='calculator')
@login_required
def calculator():
    result = None
    error = None
    if request.method == 'POST':
        try:
            expr = request.form['expression']
            import math
            # safe-ish eval for math expressions
            result = eval(expr, {"__builtins__": None}, math.__dict__)
        except Exception as e:
            error = str(e)
    return render_template('admin/scientific_calculator.html', result=result, error=error)

@app.route('/admin/products', methods=['GET', 'POST'])
@login_required
def view_products():
    if request.method == 'POST':
        name = request.form.get('name')
        description = request.form.get('description')
        file = request.files.get('image')
        if not name or not description or not file or not file.filename or not allowed_file(file.filename):
            flash('All fields are required and image must be valid!', 'danger')
        else:
            filename = secure_filename(file.filename)
            filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            file.save(filepath)
            product = Product(name=name, description=description, image_filename=filename)
            db.session.add(product)
            db.session.commit()
            flash('Product added successfully!', 'success')
            return redirect(url_for('view_products'))
    products = Product.query.all()
    return render_template('admin/products.html', products=products)

# Add route for deleting a product
@app.route('/admin/products/delete/<int:product_id>', methods=['POST'])
@login_required
def delete_product(product_id):
    product = Product.query.get_or_404(product_id)
    db.session.delete(product)
    db.session.commit()
    flash('Product deleted successfully!', 'success')
    return redirect(url_for('view_products'))

# View Stock
@app.route('/admin/stock')
@login_required
def view_stock():
    # Example: You may want to pass stock data here in the future
    return render_template('admin/view_stock.html')

# Stock Entry
@app.route('/admin/stock/entry', methods=['GET', 'POST'])
@login_required
def stock_entry():
    from model import Product
    products = Product.query.all()
    if request.method == 'POST':
        product_id = request.form.get('product_id')
        quantity = request.form.get('quantity')
        is_edit = request.form.get('edit')
        product = Product.query.get(product_id)
        if not product:
            flash('Product not found.', 'danger')
            return redirect(url_for('stock_entry'))
        try:
            quantity = int(quantity)
        except (TypeError, ValueError):
            flash('Invalid quantity.', 'danger')
            return redirect(url_for('stock_entry'))
        if is_edit:
            # Save changes to quantity
            product.quantity = quantity
            db.session.commit()
            flash('Stock changes saved successfully!', 'success')
        else:
            # Add to existing quantity
            if hasattr(product, 'quantity') and product.quantity is not None:
                product.quantity += quantity
            else:
                product.quantity = quantity
            db.session.commit()
            flash('Stock entry successful!', 'success')
        return redirect(url_for('stock_entry'))
    return render_template('admin/stock_entry.html', products=products)

# Stock Removal
@app.route('/admin/stock/removal', methods=['GET', 'POST'])
@login_required
def stock_removal():
    from model import Receipt
    products = Product.query.all()
    receipts = Receipt.query.order_by(Receipt.date.desc()).all()
    if request.method == 'POST':
        # Existing stock removal logic...
        flash('Stock removal successful!', 'success')
        return redirect(url_for('view_stock'))
    return render_template('admin/stock_removal.html', products=products, receipts=receipts)

@app.route('/admin/submitted_orders')
@login_required
def view_submitted_orders():
    return render_template("admin/submitted_orders.html", orders=submitted_orders)

# Logout
@app.route('/logout')
@login_required
def logout():
    # Remove from logged-in users set
    if hasattr(current_user, 'id'):
        remove_logged_in_user(current_user.id)
    logout_user()
    flash('Logged out successfully.', 'success')
    return redirect(url_for('home'))

@app.route('/register', methods=['GET', 'POST'])
def user_register():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        email = request.form.get('email')
        # Check if user exists
        if User.query.filter_by(username=username).first():
            flash('Username already exists.', 'danger')
            return redirect(url_for('user_register'))
        if User.query.filter_by(email=email).first():
            flash('Email already exists.', 'danger')
            return redirect(url_for('user_register'))
        hashed_password = generate_password_hash(password)
        new_user = User(username=username, email=email, password=hashed_password)
        db.session.add(new_user)
        db.session.commit()
        flash('Registration successful!', 'success')
        return redirect(url_for('user_login'))
    return render_template('user/user_register.html')

@app.route('/login', methods=['GET', 'POST'])
def user_login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        user = User.query.filter_by(username=username).first()
        if user and check_password_hash(user.password, password):
            login_user(user)
            add_logged_in_user(user.id)
            flash('Login successful!', 'success')
            return redirect(url_for('user_dashboard'))
        else:
            flash('Invalid username or password.', 'danger')
    return render_template('user/user_login.html')

# Password Reset Route (user)
@app.route('/reset-password', methods=['GET', 'POST'])
def user_reset_password():
    from flask_login import current_user
    # Only allow access if current_user is authenticated and is an Admin
    if not current_user.is_authenticated or not hasattr(current_user, 'id'):
        return '''<script>alert('Contact the admin to fix the bug.'); window.location.href = '/login';</script>'''
    # Check if current_user is an Admin
    admin = Admin.query.filter_by(id=current_user.id).first()
    if not admin:
        return '''<script>alert('Contact the admin to fix the bug.'); window.location.href = '/login';</script>'''
    if request.method == 'POST':
        email = request.form.get('email')
        user = User.query.filter_by(email=email).first()
        if not user:
            flash('No user found with that email.', 'danger')
        else:
            # Here you would send a reset email or set a new password
            flash('Password reset instructions sent to your email.', 'success')
            # For demo, just redirect
            return redirect(url_for('user_login'))
    return render_template('user/user_reset_password.html')

@app.route('/user/dashboard')
@login_required
def user_dashboard():
    return render_template('user/receipt.html', username=current_user.username)

@app.route('/user/receipt', methods=['GET', 'POST'])
@login_required
def receipt():
    if request.method == 'POST':
        items = request.form.get('items')  # Expect items as JSON string or form data
        items_count = request.form.get('items_count', 0)
        receipt = Receipt(
            items_count=int(items_count),
            submitted_by=current_user.username,
            items=items
        )
        db.session.add(receipt)
        db.session.commit()
        flash('Receipt submitted successfully!', 'success')
        return redirect(url_for('receipt'))
    return render_template('user/receipt.html', username=current_user.username)

# ----------------------
# CUSTOMER LOGIN ROUTES
# ----------------------

@app.route("/customer/login", methods=["GET", "POST"])
def customer_login():
    if request.method == "POST":
        username = request.form["username"]
        password = request.form["password"]

        conn = get_db_connection()
        user = conn.execute(
            "SELECT * FROM customers WHERE username = ? AND password = ?",
            (username, password)
        ).fetchone()
        conn.close()

        if user:
            # Login successful → redirect to dashboard
            # In a real app you would set session info here
            session_customer['name'] = user['username']
            # If your customers table has ward/county/phone, set them too:
            # session_customer['ward'] = user['ward']
            # session_customer['county'] = user['county']
            # session_customer['phone'] = user['phone']
            return redirect(url_for("dashboard"))
        else:
            # Reload login page with error
            return render_template("customer/login.html", show_error=True)

    return render_template("customer/login.html", show_error=False)

# -------------------- Dashboard --------------------
@app.route("/customer/dashboard")
def dashboard():
    return render_template("customer/dashboard.html")

# -------------------- Reset Password --------------------
@app.route("/customer/resetpassword", methods=["GET", "POST"])
def reset_password():
    if request.method == "POST":
        username = request.form["username"]
        email = request.form["email"]
        new_password = request.form["new_password"]
        confirm_password = request.form["confirm_password"]

        # If passwords do not match
        if new_password != confirm_password:
            return redirect(url_for("reset_password", status="mismatch"))

        conn = get_db_connection()
        # Check if user exists
        user = conn.execute(
            "SELECT * FROM customers WHERE username = ? AND email = ?",
            (username, email)
        ).fetchone()

        if user:
            # Update password in database
            conn.execute(
                "UPDATE customers SET password = ? WHERE username = ? AND email = ?",
                (new_password, username, email)
            )
            conn.commit()
            conn.close()
            # Redirect to login after success
            return redirect(url_for("customer_login", status="reset_success"))
        else:
            conn.close()
            return redirect(url_for("reset_password", status="failed"))

    return render_template("customer/resetpassword.html")

# ----------------------
# CUSTOMER REGISTRATION
# ----------------------

@app.route("/customer/registration", methods=["GET", "POST"])
def customer_registration():
    if request.method == "POST":
        username = request.form["username"]
        email = request.form["email"]
        password = request.form["password"]
        confirm_password = request.form["confirmPassword"]

        # Basic validation
        if password != confirm_password:
            return render_template("customer/registration.html", error="Passwords do not match.")

        conn = get_db_connection()
        try:
            conn.execute(
                "INSERT INTO customers (username, email, password) VALUES (?, ?, ?)",
                (username, email, password)
            )
            conn.commit()
        except sqlite3.IntegrityError:
            conn.close()
            return render_template("customer/registration.html", error="Username already exists.")
        conn.close()
        return redirect(url_for("customer_login"))
    return render_template("customer/registration.html")

# ----------------------
# DEFAULT REDIRECT
# ----------------------

@app.route("/customer/")
def customer_home():
    # Default redirect to login page
    return redirect(url_for("customer_login"))

def get_db_connection():
    conn = sqlite3.connect("customer.db")
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = sqlite3.connect("customer.db")
    cursor = conn.cursor()

    # Create the customers table if it doesn't exist
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS customers (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        email TEXT NOT NULL,
        password TEXT NOT NULL
    )
    """)
    conn.commit()
    conn.close()

# Call the database initializer once when the application starts
with app.app_context():
    init_db()

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
    app.run(debug=True)
