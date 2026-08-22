# RawStock (Flask edition)

Same idea as before — blogs, video, and images, **browse for free, sign in to
upload or download** — rebuilt in plain Python/Flask instead of Next.js.
Server-rendered pages (Jinja2 templates), no separate JS build step.

## How the gating works

Both `/upload` and `/download/<id>` have Python's `@login_required` decorator
on them (from Flask-Login). If you're not signed in, Flask-Login itself
redirects you to `/login?next=...` and only lets the request through once
you're actually authenticated — it's not just a hidden button in the UI, the
route itself refuses the request.

---

## 1. Install Python packages

Open **Command Prompt** (or PowerShell), `cd` into the unzipped `rawstock-flask` folder, then:

```
pip install -r requirements.txt
```

If Windows says `pip` isn't recognized, use:
```
py -m pip install -r requirements.txt
```

## 2. Set up your `.env` file

Copy `.env.example` to a new file named `.env` in the same folder, then open it in Notepad and fill in `SECRET_KEY`. Generate one with:
```
python -c "import secrets; print(secrets.token_hex(32))"
```
Paste the output in as `SECRET_KEY=...`.

Leave `DATABASE_URL` commented out for now — without it, the app automatically uses a local SQLite file (`rawstock.db`), so you can try everything with zero external setup.

## 3. Run it

```
python app.py
```

Then open **http://127.0.0.1:5000** in your browser.

**Using IDLE instead:** open `app.py` in IDLE and press **F5** (Run Module) — same effect, the Python Shell window just becomes your server log. Leave it running and open the URL above in your browser.

At this point: sign up, write a blog post, download it — all fully working. Image/video upload will show an error until S3 is configured (next step), since there's nowhere to put the files yet.

## 4. Add S3 for image/video uploads

1. [aws.amazon.com/s3](https://aws.amazon.com/s3) → **Create bucket** (any name, e.g. `rawstock-uploads`) → leave it **private**, no CORS setup needed (uploads go through your Flask server, not straight from the browser).
2. **IAM** → create a user → attach a policy granting `s3:PutObject` and `s3:GetObject` on just that bucket → generate an access key.
3. Fill `AWS_REGION`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `S3_BUCKET_NAME` into `.env`.
4. Restart `python app.py` — image/video uploads now work too.

---

## 5. Deploying it as a real website

**[Render](https://render.com)** is the simplest host for a Flask app — free tier, connects straight to a GitHub repo, and gives you a free Postgres database in a couple of clicks.

1. Push this folder to a GitHub repo (Command Prompt, inside the folder):
   ```
   git init
   git add .
   git commit -m "initial commit"
   git remote add origin https://github.com/yourname/rawstock-flask.git
   git push -u origin main
   ```
2. On Render: **New +** → **Postgres** → create a free database → copy its **Internal Database URL**.
3. **New +** → **Web Service** → connect your GitHub repo.
   - Build command: `pip install -r requirements.txt`
   - Start command: `gunicorn app:app`
4. In the service's **Environment** tab, add: `SECRET_KEY`, `DATABASE_URL` (the Postgres URL from step 2), and the four `AWS_*` / `S3_BUCKET_NAME` values.
5. Deploy. Render gives you a live URL (like `rawstock.onrender.com`) — open it from any device.

---

## Known gaps before real production use

- No email verification or password-reset flow
- No rate limiting on `/login` or `/signup` (worth adding before a public launch)
- No virus/content scanning on uploads
- No pagination on the browse page (caps at the 60 most recent items)
- Presigned preview URLs expire after 10 minutes — fine for casual browsing, but a page left open a long time may need a refresh to reload thumbnails
