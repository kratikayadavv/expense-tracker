# Petal Finance — Expense Tracker

Petal Finance is a Flask and SQLite website built from the original command-line expense tracker. It keeps the original date, category, description, and amount fields, and adds private user accounts, expense management, search, filters, and charts.

## Requirements

- Python 3.9 or newer
- Internet access for the Google Fonts and Chart.js CDN assets (the app itself runs locally)

## Run in VS Code

1. Open this project folder in VS Code.
2. Open **Terminal → New Terminal**.
3. (Recommended) Create and activate a virtual environment:

   ```powershell
   py -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

   If PowerShell blocks activation, use the VS Code Command Palette → **Python: Select Interpreter** and choose `.venv\Scripts\python.exe`, then open a new terminal.
4. Install the dependencies:

   ```powershell
   python -m pip install -r requirements.txt
   ```
5. Start the website:

   ```powershell
   python app.py
   ```
6. Open **http://127.0.0.1:5000** in your browser and choose **Create an account**.
7. Press **Ctrl+C** in the terminal to stop the server.

The SQLite database and a generated session secret are created automatically in the `instance` folder on first run. Keep that folder private and do not commit it. The original `main.py` command-line program is kept unchanged.

## Features

- Private registration and sign-in with Werkzeug password hashing and session-based authentication.
- Each expense read, edit, and delete is scoped to the signed-in user's ID.
- Dashboard totals, recent expenses, category distribution, and six-month chart come from SQLite.
- Add, edit, delete, search, filter by category, and sort transactions by date.
- Update the name and email from **My profile**.
- Form validation, CSRF tokens, and success/error messages.

For deployment beyond your own computer, set a strong `SECRET_KEY`, serve behind HTTPS, and set `SESSION_COOKIE_SECURE=True` in the deployment configuration. Do not use Flask's development server for a public production deployment.

## Render deployment

SQLite is ephemeral on Render and is not safe for deployed expense data. This application therefore uses PostgreSQL when `DATABASE_URL` is set and SQLite only for local development and tests.

### Render settings

1. Push this project to GitHub or GitLab.
2. In Render, create a **PostgreSQL** database.
3. Create a **Web Service** and connect the repository.
4. Use these exact settings:

   | Setting | Value |
   | --- | --- |
   | Environment | `Python 3` |
   | Build Command | `pip install -r requirements.txt` |
   | Start Command | `gunicorn app:app` |
   | Health Check Path | `/health` |
   | Instance Type | Any plan that supports your data needs |

5. Add these environment variables:

   | Key | Value |
   | --- | --- |
   | `DATABASE_URL` | The **Internal Database URL** copied from the Render PostgreSQL database |
   | `SECRET_KEY` | A long random value, for example generated with `python -c "import secrets; print(secrets.token_hex(32))"` |

On Render, `SESSION_COOKIE_SECURE` is enabled automatically. Do not set `FLASK_DEBUG=1` in production.

Database tables are created automatically during application startup. User accounts and expenses remain in the managed PostgreSQL database across deploys and restarts. Back up the database according to the backup features of the Render PostgreSQL plan.

## Tests

Run the application checks with:

```powershell
python -m unittest discover -s tests -v
```
