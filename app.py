
import os
import secrets
from datetime import datetime
from decimal import Decimal, InvalidOperation
from functools import wraps

import click
from flask import Flask, render_template, request, redirect, url_for, flash, abort
from flask_sqlalchemy import SQLAlchemy
from flask_login import (
    LoginManager,
    UserMixin,
    login_user,
    logout_user,
    login_required,
    current_user
)
from flask_wtf.csrf import CSRFProtect
from werkzeug.security import generate_password_hash, check_password_hash


# --------------------------------------------------
# Application Configuration
# --------------------------------------------------

app = Flask(__name__)

app.config["SECRET_KEY"] = os.getenv("SECRET_KEY") or secrets.token_hex(32)

database_url = os.getenv(
    "DATABASE_URL",
    "sqlite:///" + os.path.join(app.instance_path, "online_tether.db")
)

if database_url.startswith("postgres://"):
    database_url = database_url.replace("postgres://", "postgresql://", 1)

app.config["SQLALCHEMY_DATABASE_URI"] = database_url
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = os.getenv("COOKIE_SECURE", "0") == "1"
app.config["WTF_CSRF_TIME_LIMIT"] = 3600

os.makedirs(app.instance_path, exist_ok=True)

db = SQLAlchemy(app)
csrf = CSRFProtect(app)

login_manager = LoginManager(app)
login_manager.login_view = "admin_login"
login_manager.login_message = "برای ادامه، ابتدا وارد پنل مدیریت شوید."


# --------------------------------------------------
# Order Statuses
# --------------------------------------------------

STATUSES = {
    "pending": "در انتظار بررسی",
    "approved": "تأیید شده",
    "processing": "در حال اجرا",
    "completed": "تکمیل شده",
    "rejected": "رد شده",
}


# --------------------------------------------------
# Database Models
# --------------------------------------------------

class Admin(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)


class Setting(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    key = db.Column(db.String(50), unique=True, nullable=False)
    value = db.Column(db.String(100), nullable=False)


class Order(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    reference = db.Column(db.String(20), unique=True, nullable=False, index=True)
    order_type = db.Column(db.String(10), nullable=False)
    amount_usdt = db.Column(db.Numeric(18, 6), nullable=False)
    rate_afn = db.Column(db.Numeric(18, 4), nullable=False)
    total_afn = db.Column(db.Numeric(18, 2), nullable=False)
    customer_name = db.Column(db.String(120), nullable=False)
    phone = db.Column(db.String(40), nullable=False)
    payment_method = db.Column(db.String(50), nullable=False)
    wallet_address = db.Column(db.String(150))
    note = db.Column(db.String(500))
    status = db.Column(db.String(20), default="pending", nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)


# --------------------------------------------------
# User Loader
# --------------------------------------------------

@login_manager.user_loader
def load_user(user_id):
    return db.session.get(Admin, int(user_id))


# --------------------------------------------------
# Exchange Rates
# --------------------------------------------------

def get_rate(key, default):
    item = Setting.query.filter_by(key=key).first()
    return Decimal(item.value) if item else Decimal(default)


def set_rate(key, value):
    item = Setting.query.filter_by(key=key).first()

    if item is None:
        item = Setting(key=key, value=str(value))
        db.session.add(item)
    else:
        item.value = str(value)


# --------------------------------------------------
# Automatic Database Initialization
# --------------------------------------------------

with app.app_context():
    db.create_all()

    if not Setting.query.filter_by(key="buy_rate").first():
        set_rate("buy_rate", "70")

    if not Setting.query.filter_by(key="sell_rate").first():
        set_rate("sell_rate", "69")

    db.session.commit()


# --------------------------------------------------
# Global Template Variables
# --------------------------------------------------

@app.context_processor
def inject_globals():
    return {
        "site_name": "Online Tether",
        "statuses": STATUSES
    }


# --------------------------------------------------
# Initialize Database Command
# --------------------------------------------------

@app.cli.command("init-db")
def init_db():
    db.create_all()

    if not Setting.query.filter_by(key="buy_rate").first():
        set_rate("buy_rate", "70")

    if not Setting.query.filter_by(key="sell_rate").first():
        set_rate("sell_rate", "69")

    db.session.commit()

    click.echo("Database initialized successfully.")


# --------------------------------------------------
# Create Administrator Command
# --------------------------------------------------

@app.cli.command("create-admin")
@click.option("--username", prompt=True)
@click.password_option()
def create_admin(username, password):
    db.create_all()

    admin = Admin.query.filter_by(username=username).first()

    if admin is None:
        admin = Admin(username=username)
        db.session.add(admin)

    admin.set_password(password)
    db.session.commit()

    click.echo("Administrator account saved.")


# --------------------------------------------------
# Home Page
# --------------------------------------------------

@app.route("/")
def index():
    buy_rate = get_rate("buy_rate", "70")
    sell_rate = get_rate("sell_rate", "69")

    return render_template(
        "index.html",
        buy_rate=buy_rate,
        sell_rate=sell_rate
    )


# --------------------------------------------------
# Customer Order
# --------------------------------------------------

@app.route("/order", methods=["POST"])
def create_order():

    order_type = request.form.get("order_type", "").lower()

    if order_type not in ("buy", "sell"):
        abort(400)

    try:
        amount = Decimal(
            request.form.get("amount_usdt", "").strip()
        )

        if (
            not amount.is_finite()
            or amount <= 0
            or amount > Decimal("1000000")
        ):
            raise InvalidOperation

    except (InvalidOperation, AttributeError):
        flash("مقدار تتر معتبر نیست.", "error")
        return redirect(url_for("index"))

    name = request.form.get("customer_name", "").strip()
    phone = request.form.get("phone", "").strip()
    method = request.form.get("payment_method", "").strip()
    wallet = request.form.get("wallet_address", "").strip()
    note = request.form.get("note", "").strip()

    if (
        not name
        or len(name) > 120
        or not phone
        or len(phone) > 40
        or not method
    ):
        flash(
            "لطفاً نام، شماره تماس و روش پرداخت را درست وارد کنید.",
            "error"
        )
        return redirect(url_for("index"))

    if len(wallet) > 150 or len(note) > 500:
        flash("طول یکی از فیلدها بیش از حد مجاز است.", "error")
        return redirect(url_for("index"))

    rate = get_rate(
        "buy_rate" if order_type == "buy" else "sell_rate",
        "70" if order_type == "buy" else "69"
    )

    total = (amount * rate).quantize(Decimal("0.01"))

    reference = "OT" + secrets.token_hex(4).upper()

    order = Order(
        reference=reference,
        order_type=order_type,
        amount_usdt=amount,
        rate_afn=rate,
        total_afn=total,
        customer_name=name,
        phone=phone,
        payment_method=method,
        wallet_address=wallet or None,
        note=note or None,
    )

    db.session.add(order)
    db.session.commit()

    return render_template("order_success.html", order=order)


# --------------------------------------------------
# Administrator Login
# --------------------------------------------------

@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():

    if current_user.is_authenticated:
        return redirect(url_for("admin_dashboard"))

    if request.method == "POST":

        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        admin = Admin.query.filter_by(username=username).first()

        if admin and admin.check_password(password):
            login_user(admin)
            return redirect(url_for("admin_dashboard"))

        flash("نام کاربری یا رمز عبور نادرست است.", "error")

    return render_template("admin_login.html")


# --------------------------------------------------
# Administrator Logout
# --------------------------------------------------

@app.route("/admin/logout", methods=["POST"])
@login_required
def admin_logout():

    logout_user()

    return redirect(url_for("index"))


# --------------------------------------------------
# Administrator Dashboard
# --------------------------------------------------

@app.route("/admin")
@login_required
def admin_dashboard():

    orders = Order.query.order_by(
        Order.created_at.desc()
    ).limit(250).all()

    return render_template(
        "admin_dashboard.html",
        orders=orders,
        buy_rate=get_rate("buy_rate", "70"),
        sell_rate=get_rate("sell_rate", "69"),
    )


# --------------------------------------------------
# Update Exchange Rates
# --------------------------------------------------

@app.route("/admin/rates", methods=["POST"])
@login_required
def update_rates():

    try:
        buy = Decimal(request.form.get("buy_rate", ""))
        sell = Decimal(request.form.get("sell_rate", ""))

        if (
            not buy.is_finite()
            or not sell.is_finite()
            or buy <= 0
            or sell <= 0
        ):
            raise InvalidOperation

    except (InvalidOperation, AttributeError):
        flash("نرخ‌ها باید عدد معتبر و بزرگ‌تر از صفر باشند.", "error")
        return redirect(url_for("admin_dashboard"))

    set_rate("buy_rate", buy)
    set_rate("sell_rate", sell)

    db.session.commit()

    flash("نرخ‌ها به‌روزرسانی شد.", "success")

    return redirect(url_for("admin_dashboard"))


# --------------------------------------------------
# Update Order Status
# --------------------------------------------------

@app.route("/admin/order/<int:order_id>/status", methods=["POST"])
@login_required
def update_order_status(order_id):

    order = db.get_or_404(Order, order_id)

    status = request.form.get("status")

    if status not in STATUSES:
        abort(400)

    order.status = status
    db.session.commit()

    flash(
        f"وضعیت سفارش {order.reference} تغییر کرد.",
        "success"
    )

    return redirect(url_for("admin_dashboard"))


# --------------------------------------------------
# Error Handler
# --------------------------------------------------

@app.errorhandler(400)
def bad_request(_error):

    return render_template(
        "error.html",
        message="درخواست نامعتبر است."
    ), 400


# --------------------------------------------------
# Run Application
# --------------------------------------------------

if __name__ == "__main__":
    app.run(
        debug=os.getenv("FLASK_DEBUG", "0") == "1"
    )
