# Online Tether

A responsive Dari-first USDT/AFN order-management starter built with Flask. It accepts buy/sell requests, calculates an indicative AFN amount, and provides an admin dashboard to manage rates and order statuses.

## Included
- Responsive homepage for phones and desktop
- Buy/sell order submission and unique reference number
- Indicative AFN calculator
- Admin login with hashed passwords
- Admin rate management and order status updates
- SQLite by default; MySQL supported through `DATABASE_URL`
- CSRF protection on forms

## Important before real-money launch
This starter is **not a live exchange or payment processor**. It does not custody funds, connect to a blockchain, verify deposits, or send USDT. Orders are requests for manual review. Before handling customer funds, obtain local legal/compliance advice, define KYC/AML and dispute procedures, arrange secure payment and custody infrastructure, and commission an independent security review. Never ask customers for seed phrases or private keys.

## Local setup (Windows)
1. Install Python 3.10 or newer.
2. Extract this ZIP and open a terminal in the project folder.
3. Create a virtual environment:
   ```powershell
   py -m venv .venv
   .venv\Scripts\activate
   ```
4. Install dependencies:
   ```powershell
   pip install -r requirements.txt
   ```
5. Copy `.env.example` to `.env` and set a strong `SECRET_KEY`.
6. Initialize the database:
   ```powershell
   flask --app app init-db
   ```
7. Create the administrator:
   ```powershell
   flask --app app create-admin
   ```
8. Run:
   ```powershell
   flask --app app run
   ```
9. Open `http://127.0.0.1:5000`

Admin panel: `http://127.0.0.1:5000/admin`

## MySQL setup
Create a database with UTF-8 support, then set for example:
```env
DATABASE_URL=mysql+pymysql://dbuser:strongpassword@127.0.0.1/online_tether?charset=utf8mb4
```
Then run `flask --app app init-db` and `flask --app app create-admin`.

## Production checklist
- Set `SECRET_KEY` to a cryptographically random secret and never commit `.env`.
- Set `COOKIE_SECURE=1` behind HTTPS.
- Use a production WSGI server such as Gunicorn (Linux deployment).
- Configure backups, monitoring, rate limiting, audit logs, and admin MFA.
- Add verified payment-provider and blockchain integrations only after security and compliance review.
- Replace the generic WhatsApp contact link with the official business number.
- Set actual exchange rates in the admin panel; the included rates are placeholders.
