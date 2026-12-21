import os
from datetime import date, datetime
from functools import wraps

import mysql.connector
from flask import Flask, flash, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "change-this-secret-before-deployment")

CATEGORIES = ("Food", "Family", "Earning", "Others")


def get_db():
    return mysql.connector.connect(
        host=os.environ["DB_HOST"],
        user=os.environ["DB_USER"],
        password=os.environ["DB_PASSWORD"],
        database=os.environ["DB_NAME"],
        port=int(os.environ.get("DB_PORT", "3306")),
        connection_timeout=10,
    )


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped


@app.route("/")
def home():
    return redirect(url_for("dashboard" if "user_id" in session else "login"))


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        if not username or not email or len(password) < 8:
            flash("Enter all details. Password must contain at least 8 characters.", "error")
            return render_template("register.html")
        conn = get_db()
        cur = conn.cursor()
        try:
            cur.execute(
                "INSERT INTO users (username, email, password_hash) VALUES (%s, %s, %s)",
                (username, email, generate_password_hash(password)),
            )
            conn.commit()
            flash("Account created. Please sign in.", "success")
            return redirect(url_for("login"))
        except mysql.connector.IntegrityError:
            flash("That username or email is already registered.", "error")
        finally:
            cur.close()
            conn.close()
    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        identity = request.form.get("identity", "").strip()
        password = request.form.get("password", "")
        conn = get_db()
        cur = conn.cursor(dictionary=True)
        cur.execute(
            "SELECT user_id, username, password_hash FROM users "
            "WHERE username = %s OR email = %s LIMIT 1",
            (identity, identity.lower()),
        )
        user = cur.fetchone()
        cur.close()
        conn.close()
        if user and check_password_hash(user["password_hash"], password):
            session.clear()
            session["user_id"] = user["user_id"]
            session["username"] = user["username"]
            return redirect(url_for("dashboard"))
        flash("Incorrect username/email or password.", "error")
    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("login"))


@app.route("/dashboard")
@login_required
def dashboard():
    date_from = request.args.get("from", "").strip()
    date_to = request.args.get("to", "").strip()
    month = request.args.get("month", "").strip()
    year = request.args.get("year", "").strip()

    conditions = ["user_id = %s"]
    params = [session["user_id"]]
    if date_from and date_to:
        conditions.append("transaction_date BETWEEN %s AND %s")
        params.extend([date_from, date_to])
    elif month and year:
        conditions.append("MONTH(transaction_date) = %s AND YEAR(transaction_date) = %s")
        params.extend([int(month), int(year)])
    elif year:
        conditions.append("YEAR(transaction_date) = %s")
        params.append(int(year))

    where_sql = " AND ".join(conditions)
    conn = get_db()
    cur = conn.cursor(dictionary=True)

    cur.execute(
        f"SELECT transaction_type, COALESCE(SUM(amount), 0) AS total "
        f"FROM transactions WHERE {where_sql} GROUP BY transaction_type",
        params,
    )
    totals = {row["transaction_type"]: float(row["total"]) for row in cur.fetchall()}
    savings_total = totals.get("Savings", 0.0) - totals.get("Expense", 0.0)

    cur.execute(
        f"SELECT transaction_id, amount, transaction_type, category, description, "
        f"transaction_date FROM transactions WHERE {where_sql} "
        f"ORDER BY transaction_date DESC, transaction_id DESC LIMIT 100",
        params,
    )
    transactions = cur.fetchall()

    expense_conditions = conditions + ["transaction_type = 'Expense'"]
    cur.execute(
        f"SELECT transaction_date, SUM(amount) AS total FROM transactions "
        f"WHERE {' AND '.join(expense_conditions)} "
        f"GROUP BY transaction_date ORDER BY transaction_date",
        params,
    )
    expense_rows = cur.fetchall()
    cur.close()
    conn.close()

    chart_labels = [row["transaction_date"].strftime("%d %b") for row in expense_rows]
    chart_values = [float(row["total"]) for row in expense_rows]

    return render_template(
        "dashboard.html",
        username=session.get("username", "User"),
        transactions=transactions,
        income_total=totals.get("Savings", 0.0),
        expense_total=totals.get("Expense", 0.0),
        savings_total=savings_total,
        chart_labels=chart_labels,
        chart_values=chart_values,
        date_from=date_from,
        date_to=date_to,
        month=month,
        year=year,
        current_year=date.today().year,
        today=date.today().isoformat(),
        categories=CATEGORIES,
    )


@app.route("/transactions/add", methods=["POST"])
@login_required
def add_transaction():
    transaction_type = request.form.get("transaction_type", "")
    category = request.form.get("category", "").strip() or None
    description = request.form.get("description", "").strip() or None
    transaction_date = request.form.get("transaction_date", "")
    try:
        amount = round(float(request.form.get("amount", "0")), 2)
        parsed_date = datetime.strptime(transaction_date, "%Y-%m-%d").date()
    except (ValueError, TypeError):
        flash("Enter a valid amount and date.", "error")
        return redirect(url_for("dashboard"))

    if amount <= 0 or transaction_type not in ("Expense", "Savings"):
        flash("Enter a valid amount and transaction type.", "error")
        return redirect(url_for("dashboard"))
    if transaction_type == "Savings":
        if category not in CATEGORIES:
            flash("Choose a category for your savings entry.", "error")
            return redirect(url_for("dashboard"))
    elif not description:
        flash("Please enter a description for the expense.", "error")
        return redirect(url_for("dashboard"))
    else:
        category = None

    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO transactions "
        "(user_id, amount, transaction_type, category, description, transaction_date) "
        "VALUES (%s, %s, %s, %s, %s, %s)",
        (session["user_id"], amount, transaction_type, category, description, parsed_date),
    )
    conn.commit()
    cur.close()
    conn.close()
    flash("Transaction added successfully.", "success")
    return redirect(url_for("dashboard"))


@app.route("/transactions/<int:transaction_id>/delete", methods=["POST"])
@login_required
def delete_transaction(transaction_id):
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        "DELETE FROM transactions WHERE transaction_id = %s AND user_id = %s",
        (transaction_id, session["user_id"]),
    )
    conn.commit()
    cur.close()
    conn.close()
    flash("Transaction deleted.", "success")
    return redirect(url_for("dashboard"))


@app.errorhandler( mysql.connector.Error )
def database_error(error):
    app.logger.exception("Database operation failed: %s", error)
    return render_template(
        "error.html",
        message="We could not connect to the database. Check the database environment variables and table structure."
    ), 503


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 8080)), debug=False)
