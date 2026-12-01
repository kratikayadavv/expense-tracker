import calendar
import os
import re
import secrets
import sqlite3
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from functools import wraps
from pathlib import Path

from flask import (
    Flask,
    abort,
    flash,
    g,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash

try:
    import psycopg
    import psycopg.errors
    from psycopg.rows import dict_row
except ImportError:
    psycopg = None
    dict_row = None


BASE_DIR = Path(__file__).resolve().parent
CATEGORIES = (
    "Food",
    "Transportation",
    "Shopping",
    "Entertainment",
    "Education",
    "Healthcare",
    "Bills & Utilities",
    "Other",
)


def create_app(test_config=None):
    app = Flask(__name__, instance_relative_config=True)
    os.makedirs(app.instance_path, exist_ok=True)

    app.config.from_mapping(
        DATABASE=os.path.join(app.instance_path, "database.db"),
        DB_TYPE="sqlite",
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=False,
    )
    if test_config:
        app.config.update(test_config)

    if not test_config or "DATABASE" not in test_config:
        database_url = os.environ.get("DATABASE_URL", "").strip()
        if database_url:
            if database_url.startswith("postgres://"):
                database_url = database_url.replace("postgres://", "postgresql://", 1)
            app.config["DATABASE"] = database_url
            app.config["DB_TYPE"] = "postgres"

    if not app.config.get("SECRET_KEY"):
        app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY")
    if not app.config.get("SECRET_KEY"):
        if os.environ.get("RENDER"):
            raise RuntimeError("SECRET_KEY environment variable is required on Render.")
        secret_path = Path(app.instance_path) / "secret_key"
        if secret_path.exists():
            app.config["SECRET_KEY"] = secret_path.read_text(encoding="utf-8").strip()
        else:
            app.config["SECRET_KEY"] = secrets.token_hex(32)
            secret_path.write_text(app.config["SECRET_KEY"], encoding="utf-8")

    app.config["SESSION_COOKIE_SECURE"] = (
        bool(os.environ.get("RENDER")) or os.environ.get("SESSION_COOKIE_SECURE") == "1"
    )

    app.jinja_env.filters["currency"] = lambda value: "{:,.2f}".format(value or 0)
    initialize_database(app)

    @app.before_request
    def protect_post_requests():
        if request.method == "POST":
            submitted_token = request.form.get("csrf_token", "")
            session_token = session.get("csrf_token", "")
            if not session_token or not secrets.compare_digest(
                submitted_token, session_token
            ):
                abort(400, description="Your form session expired. Please try again.")

    @app.context_processor
    def inject_template_values():
        def csrf_token():
            if "csrf_token" not in session:
                session["csrf_token"] = secrets.token_urlsafe(32)
            return session["csrf_token"]

        return {"csrf_token": csrf_token, "categories": CATEGORIES}

    @app.teardown_appcontext
    def close_database(exception=None):
        database = g.pop("database", None)
        if database is not None:
            if exception is not None:
                database.rollback()
            database.close()

    def login_required(view):
        @wraps(view)
        def wrapped_view(**kwargs):
            if g.user is None:
                flash("Please log in to continue.", "info")
                return redirect(url_for("login"))
            return view(**kwargs)

        return wrapped_view

    @app.before_request
    def load_logged_in_user():
        user_id = session.get("user_id")
        g.user = (
            get_db().execute(
                "SELECT id, name, email FROM users WHERE id = ?", (user_id,)
            ).fetchone()
            if user_id is not None
            else None
        )

    def validate_expense_form():
        expense_date = request.form.get("date", "").strip()
        category = request.form.get("category", "").strip()
        description = request.form.get("description", "").strip()
        amount_text = request.form.get("amount", "").strip()

        try:
            datetime.strptime(expense_date, "%Y-%m-%d")
        except ValueError:
            return None, "Enter a valid expense date."
        if category not in CATEGORIES:
            return None, "Choose a category from the list."
        if not description or len(description) > 250:
            return None, "Description must be between 1 and 250 characters."
        try:
            amount = Decimal(amount_text)
            if not amount.is_finite() or amount <= 0 or amount > Decimal("999999999.99"):
                raise InvalidOperation
            amount = amount.quantize(Decimal("0.01"))
        except (InvalidOperation, ValueError):
            return None, "Enter an amount greater than ₹0 and no more than ₹999,999,999.99."
        return {
            "date": expense_date,
            "category": category,
            "description": description,
            "amount": float(amount),
        }, None

    @app.route("/")
    def index():
        return redirect(url_for("dashboard") if g.user else url_for("login"))

    @app.route("/health")
    def health():
        get_db().execute("SELECT 1").fetchone()
        return {"status": "ok"}, 200

    @app.route("/register", methods=("GET", "POST"))
    def register():
        if g.user:
            return redirect(url_for("dashboard"))
        if request.method == "POST":
            name = request.form.get("name", "").strip()
            email = request.form.get("email", "").strip().lower()
            password = request.form.get("password", "")
            confirmation = request.form.get("password_confirmation", "")

            error = None
            if not name or len(name) > 80:
                error = "Name is required and must be 80 characters or fewer."
            elif not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
                error = "Enter a valid email address."
            elif len(email) > 254:
                error = "Email address is too long."
            elif len(password) < 8:
                error = "Password must be at least 8 characters."
            elif password != confirmation:
                error = "The password confirmation does not match."

            if error is None:
                try:
                    get_db().execute(
                        "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
                        (name, email, generate_password_hash(password)),
                    )
                    get_db().commit()
                except sqlite3.IntegrityError:
                    error = "An account with that email already exists."
                except Exception as error_value:
                    if app.config["DB_TYPE"] == "postgres" and psycopg and isinstance(
                        error_value, psycopg.errors.UniqueViolation
                    ):
                        get_db().rollback()
                        error = "An account with that email already exists."
                    else:
                        raise

            if error:
                flash(error, "error")
            else:
                flash("Your account is ready. Please log in.", "success")
                return redirect(url_for("login"))
        return render_template("register.html")

    @app.route("/login", methods=("GET", "POST"))
    def login():
        if g.user:
            return redirect(url_for("dashboard"))
        if request.method == "POST":
            email = request.form.get("email", "").strip().lower()
            password = request.form.get("password", "")
            user = get_db().execute(
                "SELECT * FROM users WHERE email = ?", (email,)
            ).fetchone()
            if user is None or not check_password_hash(user["password_hash"], password):
                flash("Email or password is incorrect.", "error")
            else:
                session.clear()
                session["user_id"] = user["id"]
                flash("Welcome back!", "success")
                return redirect(url_for("dashboard"))
        return render_template("login.html")

    @app.post("/logout")
    @login_required
    def logout():
        session.clear()
        flash("You have been logged out.", "info")
        return redirect(url_for("login"))

    @app.route("/dashboard")
    @login_required
    def dashboard():
        db = get_db()
        user_id = g.user["id"]
        totals = db.execute(
            """
            SELECT COALESCE(SUM(amount), 0) AS total,
                   COUNT(*) AS transactions,
                   COALESCE(MAX(amount), 0) AS highest
            FROM expenses WHERE user_id = ?
            """,
            (user_id,),
        ).fetchone()
        if app.config["DB_TYPE"] == "postgres":
            month_total = db.execute(
                """
                    SELECT COALESCE(SUM(amount), 0) AS total
                FROM expenses
                WHERE user_id = %s
                  AND substr(date, 1, 7) = %s
                """,
                (user_id, date.today().strftime("%Y-%m")),
                ).fetchone()["total"]
        else:
            month_total = db.execute(
                """
                    SELECT COALESCE(SUM(amount), 0) AS total
                FROM expenses
                WHERE user_id = ? AND strftime('%Y-%m', date) = ?
                """,
                (user_id, date.today().strftime("%Y-%m")),
                ).fetchone()["total"]
        recent = db.execute(
            "SELECT * FROM expenses WHERE user_id = ? ORDER BY date DESC, id DESC LIMIT 5",
            (user_id,),
        ).fetchall()
        category_rows = db.execute(
            """
            SELECT category, SUM(amount) AS total
            FROM expenses WHERE user_id = ?
            GROUP BY category ORDER BY total DESC
            """,
            (user_id,),
        ).fetchall()
        today = date.today()
        oldest_month_index = today.year * 12 + today.month - 1 - 5
        oldest_year, oldest_month_index = divmod(oldest_month_index, 12)
        first_month_date = date(oldest_year, oldest_month_index + 1, 1).isoformat()
        if app.config["DB_TYPE"] == "postgres":
            monthly_rows = db.execute(
                """
                SELECT substr(date, 1, 7) AS month, SUM(amount) AS total
                FROM expenses
                WHERE user_id = %s AND date >= %s
                GROUP BY substr(date, 1, 7)
                """,
                (user_id, first_month_date),
            ).fetchall()
        else:
            monthly_rows = db.execute(
                """
                SELECT strftime('%Y-%m', date) AS month, SUM(amount) AS total
                FROM expenses
                WHERE user_id = ? AND date >= ?
                GROUP BY month
                """,
                (user_id, first_month_date),
            ).fetchall()
        monthly_totals = {row["month"]: row["total"] for row in monthly_rows}
        month_labels = []
        month_values = []
        for offset in range(5, -1, -1):
            month_index = today.year * 12 + today.month - 1 - offset
            year, month_index = divmod(month_index, 12)
            month_number = month_index + 1
            month_key = "{:04d}-{:02d}".format(year, month_number)
            month_labels.append(calendar.month_abbr[month_number])
            month_values.append(monthly_totals.get(month_key, 0))

        return render_template(
            "dashboard.html",
            totals=totals,
            month_total=month_total,
            recent=recent,
            category_labels=[row["category"] for row in category_rows],
            category_values=[row["total"] for row in category_rows],
            month_labels=month_labels,
            month_values=month_values,
        )

    @app.route("/expenses")
    @login_required
    def expenses():
        db = get_db()
        conditions = ["user_id = ?"]
        parameters = [g.user["id"]]
        search = request.args.get("q", "").strip()[:100]
        category = request.args.get("category", "").strip()
        sort = request.args.get("sort", "newest")
        if search:
            conditions.append("(description LIKE ? OR category LIKE ? OR date LIKE ?)")
            search_term = "%{}%".format(search)
            parameters.extend((search_term, search_term, search_term))
        if category in CATEGORIES:
            conditions.append("category = ?")
            parameters.append(category)
        order_clause = "date ASC, id ASC" if sort == "oldest" else "date DESC, id DESC"
        where_clause = " AND ".join(conditions)
        rows = db.execute(
            "SELECT * FROM expenses WHERE {} ORDER BY {}".format(
                where_clause, order_clause
            ),
            parameters,
        ).fetchall()
        filtered_total = db.execute(
            "SELECT COALESCE(SUM(amount), 0) AS total FROM expenses WHERE {}".format(
                where_clause
            ),
            parameters,
        ).fetchone()["total"]
        return render_template(
            "expenses.html",
            expenses=rows,
            filtered_total=filtered_total,
            search=search,
            selected_category=category,
            selected_sort=sort,
        )

    @app.route("/expenses/new", methods=("GET", "POST"))
    @login_required
    def add_expense():
        if request.method == "POST":
            expense, error = validate_expense_form()
            if error:
                flash(error, "error")
            else:
                get_db().execute(
                    """
                    INSERT INTO expenses (user_id, date, category, description, amount)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        g.user["id"],
                        expense["date"],
                        expense["category"],
                        expense["description"],
                        expense["amount"],
                    ),
                )
                get_db().commit()
                flash("Expense added successfully.", "success")
                return redirect(url_for("expenses"))
        return render_template("expense_form.html", expense=None)

    @app.route("/expenses/<int:expense_id>/edit", methods=("GET", "POST"))
    @login_required
    def edit_expense(expense_id):
        db = get_db()
        expense_record = db.execute(
            "SELECT * FROM expenses WHERE id = ? AND user_id = ?",
            (expense_id, g.user["id"]),
        ).fetchone()
        if expense_record is None:
            abort(404)
        if request.method == "POST":
            values, error = validate_expense_form()
            if error:
                flash(error, "error")
            else:
                db.execute(
                    """
                    UPDATE expenses
                    SET date = ?, category = ?, description = ?, amount = ?
                    WHERE id = ? AND user_id = ?
                    """,
                    (
                        values["date"],
                        values["category"],
                        values["description"],
                        values["amount"],
                        expense_id,
                        g.user["id"],
                    ),
                )
                db.commit()
                flash("Expense updated successfully.", "success")
                return redirect(url_for("expenses"))
        return render_template("expense_form.html", expense=expense_record)

    @app.post("/expenses/<int:expense_id>/delete")
    @login_required
    def delete_expense(expense_id):
        cursor = get_db().execute(
            "DELETE FROM expenses WHERE id = ? AND user_id = ?",
            (expense_id, g.user["id"]),
        )
        get_db().commit()
        if cursor.rowcount:
            flash("Expense deleted.", "success")
        else:
            abort(404)
        return redirect(url_for("expenses"))

    @app.route("/profile", methods=("GET", "POST"))
    @login_required
    def profile():
        if request.method == "POST":
            name = request.form.get("name", "").strip()
            email = request.form.get("email", "").strip().lower()
            error = None
            if not name or len(name) > 80:
                error = "Name is required and must be 80 characters or fewer."
            elif len(email) > 254 or not re.fullmatch(
                r"[^@\s]+@[^@\s]+\.[^@\s]+", email
            ):
                error = "Enter a valid email address."
            else:
                existing = get_db().execute(
                    "SELECT id FROM users WHERE email = ? AND id != ?",
                    (email, g.user["id"]),
                ).fetchone()
                if existing:
                    error = "That email address is already in use."
            if error:
                flash(error, "error")
            else:
                get_db().execute(
                    "UPDATE users SET name = ?, email = ? WHERE id = ?",
                    (name, email, g.user["id"]),
                )
                get_db().commit()
                flash("Profile updated.", "success")
                return redirect(url_for("profile"))
        return render_template("profile.html")

    return app


def get_db():
    if "database" not in g:
        config_database = current_app_config_database()
        if current_app_database_type() == "postgres":
            if psycopg is None:
                raise RuntimeError("Install psycopg[binary] to use PostgreSQL.")
            g.database = DatabaseWrapper(
                psycopg.connect(config_database, row_factory=dict_row)
            )
        else:
            database = sqlite3.connect(config_database)
            database.row_factory = sqlite3.Row
            database.execute("PRAGMA foreign_keys = ON")
            g.database = DatabaseWrapper(database)
    return g.database


def current_app_config_database():
    from flask import current_app

    return current_app.config["DATABASE"]


def current_app_database_type():
    from flask import current_app

    return current_app.config["DB_TYPE"]


class DatabaseWrapper:
    def __init__(self, connection):
        self.connection = connection
        self.database_type = (
            "postgres"
            if psycopg is not None
            and isinstance(connection, psycopg.Connection)
            else "sqlite"
        )

    def execute(self, sql, parameters=()):
        if self.database_type == "postgres":
            sql = sql.replace("?", "%s")
        return self.connection.cursor().execute(sql, parameters)

    def commit(self):
        self.connection.commit()

    def rollback(self):
        self.connection.rollback()

    def close(self):
        self.connection.close()


def initialize_database(app):
    if app.config["DB_TYPE"] == "postgres":
        if psycopg is None:
            raise RuntimeError("Install psycopg[binary] to use PostgreSQL.")
        database = psycopg.connect(app.config["DATABASE"], row_factory=dict_row)
        try:
            with database:
                database.execute(
                    """
                    CREATE TABLE IF NOT EXISTS users (
                        id SERIAL PRIMARY KEY,
                        name TEXT NOT NULL,
                        email TEXT NOT NULL UNIQUE,
                        password_hash TEXT NOT NULL
                    )
                    """
                )
                database.execute(
                    """
                    CREATE TABLE IF NOT EXISTS expenses (
                        id SERIAL PRIMARY KEY,
                        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                        date TEXT NOT NULL,
                        category TEXT NOT NULL,
                        description TEXT NOT NULL,
                        amount DOUBLE PRECISION NOT NULL CHECK (amount > 0)
                    )
                    """
                )
                database.execute(
                    """
                    CREATE INDEX IF NOT EXISTS expenses_user_date
                        ON expenses (user_id, date)
                    """
                )
        finally:
            database.close()
    else:
        os.makedirs(os.path.dirname(os.path.abspath(app.config["DATABASE"])), exist_ok=True)
        database = sqlite3.connect(app.config["DATABASE"])
        try:
            database.execute("PRAGMA foreign_keys = ON")
            with database:
                database.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS users (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        name TEXT NOT NULL,
                        email TEXT NOT NULL UNIQUE,
                        password_hash TEXT NOT NULL
                    );
                    CREATE TABLE IF NOT EXISTS expenses (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        user_id INTEGER NOT NULL,
                        date TEXT NOT NULL,
                        category TEXT NOT NULL,
                        description TEXT NOT NULL,
                        amount REAL NOT NULL CHECK (amount > 0),
                        FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
                    );
                    CREATE INDEX IF NOT EXISTS expenses_user_date
                        ON expenses (user_id, date);
                    """
                )
        finally:
            database.close()


app = create_app()


if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", "5000")),
        debug=os.environ.get("FLASK_DEBUG") == "1",
    )
