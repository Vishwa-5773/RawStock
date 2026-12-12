# RawStock

An open-source Flask web application for sharing blogs, images, video, and audio — **browse for free, sign in to upload or download** — using server-rendered Jinja2 templates with no separate JS build step.

## Features

- **Public browsing & search:** Browse and search recent uploads without signing in (`/`, `/explore`, `/content/<id>`).
- **Route-level authentication:** Upload (`/upload`) and download (`/download/<id>`) routes are protected with Flask-Login's `@login_required` decorator.
- **Credit ledger:** Append-only `CreditLedger` tracking signup, upload, and download balances.
- **Collections & activity-based ranking:** Save items into custom collections and personalize the home feed based on recent activity.
- **Zero-config local DB + optional S3:** Uses SQLite (`rawstock.db`) out of the box and supports PostgreSQL and Amazon S3 for media storage.

---

## Quick Start

### 1. Clone and install dependencies

```bash
git clone https://github.com/Vishwa-5773/RawStock.git
cd RawStock
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Configure `.env`

Copy `.env.example` to `.env` and set `SECRET_KEY` (you can generate one with `python -c "import secrets; print(secrets.token_hex(32))"`).

Leave `DATABASE_URL` unset for local development—RawStock defaults to a local SQLite file (`rawstock.db`).

### 3. Run locally

```bash
python app.py
```

Open **http://127.0.0.1:5000** in your browser. Blog posts work immediately with SQLite; image, video, and audio uploads require Amazon S3 configuration (see below).

### 4. Run tests

```bash
pip install pytest
pytest -q
```

---

## S3 Setup (for image, video, and audio uploads)

1. Create a private S3 bucket (e.g. `rawstock-uploads`) — no CORS setup is needed since uploads go through the Flask server.
2. Create an IAM user with `s3:PutObject` and `s3:GetObject` permissions on that bucket and generate an access key.
3. Add `AWS_REGION`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, and `S3_BUCKET_NAME` to `.env` and restart `python app.py`.

---

## Deployment (Render)

1. Create a PostgreSQL database on [Render](https://render.com) and copy its **Internal Database URL**.
2. Create a **Web Service** connected to your repository:
   - **Build command:** `pip install -r requirements.txt`
   - **Start command:** `gunicorn app:app`
3. Set `SECRET_KEY`, `DATABASE_URL`, and your `AWS_*` / `S3_BUCKET_NAME` environment variables.

---

## Known Gaps

- No email verification or password-reset flow
- No rate limiting on `/login` or `/signup`
- No virus/content scanning on uploads
- No pagination on the browse page (caps at the 60 most recent items)
- Presigned preview URLs expire after 10 minutes

## Contributing

Contributions are welcome! See [CONTRIBUTING.md](CONTRIBUTING.md) for setup and pull request guidelines.

## License

Released under the [MIT License](LICENSE).
