import os
import secrets
import uuid
from datetime import datetime

from dotenv import load_dotenv
load_dotenv()

from flask import Flask, render_template, request, redirect, url_for, flash, Response, abort
from flask_login import (
    LoginManager, login_user, logout_user, login_required, current_user,
)
from sqlalchemy.exc import IntegrityError
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

from models import db, User, Content, CreditLedger, Collection, CollectionItem, ActivityLog
from s3_utils import upload_fileobj, presigned_view_url, presigned_download_url

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev-only-change-me")

db_url = os.environ.get("DATABASE_URL", "sqlite:///rawstock.db")
if db_url.startswith("postgres://"):  # some providers hand out the old-style prefix
    db_url = db_url.replace("postgres://", "postgresql://", 1)
app.config["SQLALCHEMY_DATABASE_URI"] = db_url
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["MAX_CONTENT_LENGTH"] = 200 * 1024 * 1024  # 200MB upload cap

db.init_app(app)

CONTENT_TYPES = ("image", "video", "audio", "blog")
FILE_TYPES = ("image", "video", "audio")  # types that upload a file to S3 rather than storing text

login_manager = LoginManager(app)
login_manager.login_view = "login"          # where @login_required sends anonymous users
login_manager.login_message = "Sign in to continue."
login_manager.login_message_category = "info"


@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))


with app.app_context():
    db.create_all()


def is_safe_next(target):
    return bool(target) and target.startswith("/") and not target.startswith("//")


def credit_balance(user_id):
    total = db.session.query(db.func.sum(CreditLedger.delta)).filter_by(user_id=user_id).scalar()
    return total or 0.0


def add_credit(user_id, delta, reason, content_id=None):
    balance = credit_balance(user_id) + delta
    db.session.add(CreditLedger(
        user_id=user_id, delta=delta, reason=reason, content_id=content_id, balance_after=balance,
    ))
    return balance


@app.context_processor
def inject_credit_balance():
    if current_user.is_authenticated:
        return {"credit_balance": credit_balance(current_user.id)}
    return {}


def log_activity(user_id, content_id, content_type, action):
    db.session.add(ActivityLog(user_id=user_id, content_id=content_id, content_type=content_type, action=action))


def personalize(items, user_id):
    """Re-rank a recency-ordered list using the user's past activity as a type-affinity signal.
    Not ML — just a weighted reshuffle so a user who mostly watches videos sees more videos first,
    while still surfacing everything (no type is ever hidden)."""
    weights = dict(
        db.session.query(ActivityLog.content_type, db.func.count())
        .filter_by(user_id=user_id)
        .group_by(ActivityLog.content_type)
        .all()
    )
    if not weights:
        return items
    return sorted(items, key=lambda it: (weights.get(it.type, 0), it.created_at), reverse=True)


# ---------- browse (public) ----------

def build_previews(items):
    previews = {}
    for item in items:
        if item.s3_key:
            try:
                previews[item.id] = presigned_view_url(item.s3_key)
            except Exception:
                previews[item.id] = None
    return previews


def search_filtered(search_query):
    query = Content.query.order_by(Content.created_at.desc())
    if search_query:
        like = f"%{search_query}%"
        query = query.filter(db.or_(Content.title.ilike(like), Content.body.ilike(like)))
    return query


@app.route("/")
def index():
    search_query = request.args.get("q", "").strip()
    items = search_filtered(search_query).limit(200).all()
    if current_user.is_authenticated:
        items = personalize(items, current_user.id)
    items = items[:60]

    return render_template(
        "index.html", items=items, previews=build_previews(items), search_query=search_query, page="home",
    )


@app.route("/explore")
def explore():
    search_query = request.args.get("q", "").strip()
    items = search_filtered(search_query).limit(60).all()

    return render_template(
        "index.html", items=items, previews=build_previews(items), search_query=search_query, page="explore",
    )


@app.route("/content/<int:content_id>")
def content_detail(content_id):
    item = db.session.get(Content, content_id) or abort(404)
    preview = presigned_view_url(item.s3_key) if item.s3_key else None
    if current_user.is_authenticated:
        log_activity(current_user.id, item.id, item.type, "view")
        db.session.commit()

    user_collections = []
    if current_user.is_authenticated:
        user_collections = Collection.query.filter_by(user_id=current_user.id).all()

    return render_template("detail.html", item=item, preview=preview, user_collections=user_collections)


# ---------- auth ----------

@app.route("/signup", methods=["GET", "POST"])
def signup():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not name or not email or len(password) < 6:
            flash("Name, a valid email, and a password of at least 6 characters are required.", "error")
            return render_template("signup.html")

        if User.query.filter_by(email=email).first():
            flash("An account with that email already exists.", "error")
            return render_template("signup.html")

        user = User(name=name, email=email, password_hash=generate_password_hash(password))
        db.session.add(user)
        db.session.flush()  # assigns user.id for the ledger row below
        add_credit(user.id, 1.0, "signup")
        db.session.commit()
        login_user(user)
        flash("Welcome to RawStock — you've got 1 free download credit.", "success")
        next_url = request.args.get("next")
        return redirect(next_url if is_safe_next(next_url) else url_for("index"))

    return render_template("signup.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        user = User.query.filter_by(email=email).first()

        if not user or not check_password_hash(user.password_hash, password):
            flash("Incorrect email or password.", "error")
            return render_template("login.html")

        login_user(user)
        next_url = request.args.get("next")
        return redirect(next_url if is_safe_next(next_url) else url_for("index"))

    return render_template("login.html")


@app.route("/logout")
def logout():
    logout_user()
    flash("Signed out.", "info")
    return redirect(url_for("index"))


# ---------- upload (gated) ----------

@app.route("/upload", methods=["GET", "POST"])
@login_required
def upload():
    if request.method == "POST":
        content_type = request.form.get("type")
        title = request.form.get("title", "").strip()
        license_ = request.form.get("license", "CC-BY")
        body = request.form.get("body", "").strip()
        upload_token = request.form.get("upload_token") or secrets.token_hex(16)

        if content_type not in CONTENT_TYPES:
            flash("Invalid content type.", "error")
            return render_template("upload.html", upload_token=upload_token, page="upload")
        if not title:
            flash("Give it a title.", "error")
            return render_template("upload.html", upload_token=upload_token, page="upload")
        if content_type == "blog" and not body:
            flash("Write something first.", "error")
            return render_template("upload.html", upload_token=upload_token, page="upload")

        if Content.query.filter_by(upload_token=upload_token).first():
            # Same page load submitted twice (double-click, retry, etc.) — already handled.
            flash("That upload already went through.", "info")
            return redirect(url_for("index"))

        s3_key = mime_type = None
        size_bytes = None

        if content_type in FILE_TYPES:
            file = request.files.get("file")
            if not file or file.filename == "":
                flash("Choose a file to upload.", "error")
                return render_template("upload.html", upload_token=upload_token, page="upload")

            filename = secure_filename(file.filename)
            s3_key = f"uploads/{current_user.id}/{uuid.uuid4()}-{filename}"
            mime_type = file.mimetype

            file.stream.seek(0, os.SEEK_END)
            size_bytes = file.stream.tell()
            file.stream.seek(0)

            try:
                upload_fileobj(file.stream, s3_key, mime_type)
            except Exception as e:
                flash(f"Upload failed: {e}", "error")
                return render_template("upload.html", upload_token=upload_token, page="upload")

        item = Content(
            type=content_type,
            title=title,
            license=license_,
            body=body if content_type == "blog" else None,
            s3_key=s3_key,
            mime_type=mime_type,
            size_bytes=size_bytes,
            author_id=current_user.id,
            upload_token=upload_token,
        )
        db.session.add(item)
        try:
            db.session.flush()  # assigns item.id; the unique upload_token index catches concurrent double-submits here
        except IntegrityError:
            db.session.rollback()
            flash("That upload already went through.", "info")
            return redirect(url_for("index"))

        add_credit(current_user.id, 0.5, "upload", content_id=item.id)
        db.session.commit()
        flash("Uploaded — thanks for contributing. You earned 0.5 credit (2 uploads = 1 download).", "success")
        return redirect(url_for("index"))

    return render_template("upload.html", upload_token=secrets.token_hex(16), page="upload")


# ---------- download (gated) ----------
# This is the real enforcement point: @login_required means Flask-Login
# bounces anonymous visitors to /login?next=/download/<id> and only lets
# the file through once they're actually signed in.

@app.route("/download/<int:content_id>")
@login_required
def download(content_id):
    item = db.session.get(Content, content_id) or abort(404)

    if item.type == "blog":
        text = f"{item.title}\n\n{item.body}"
        log_activity(current_user.id, item.id, item.type, "download")
        db.session.commit()
        return Response(
            text,
            mimetype="text/plain",
            headers={"Content-Disposition": f'attachment; filename="{item.title}.txt"'},
        )

    if credit_balance(current_user.id) < 1:
        flash("You're out of download credits. Upload 2 clips/images/audio to earn 1, or subscribe.", "error")
        return redirect(url_for("upload"))

    ext = (item.mime_type or "").split("/")[-1] or "bin"
    filename = f"{item.title}.{ext}"
    try:
        url = presigned_download_url(item.s3_key, filename)
    except Exception as e:
        flash(f"Couldn't generate a download link: {e}", "error")
        return redirect(url_for("content_detail", content_id=content_id))

    add_credit(current_user.id, -1.0, "download", content_id=item.id)
    log_activity(current_user.id, item.id, item.type, "download")
    db.session.commit()
    return redirect(url)


# ---------- collections (gated) ----------

@app.route("/collections")
@login_required
def collections():
    cols = Collection.query.filter_by(user_id=current_user.id).order_by(Collection.created_at.desc()).all()
    covers = {}
    for col in cols:
        last_item = (
            CollectionItem.query.filter_by(collection_id=col.id).order_by(CollectionItem.created_at.desc()).first()
        )
        if last_item and last_item.content.s3_key:
            try:
                covers[col.id] = presigned_view_url(last_item.content.s3_key)
            except Exception:
                covers[col.id] = None
    return render_template("collections.html", collections=cols, covers=covers, page="collections")


@app.route("/collections/new", methods=["POST"])
@login_required
def new_collection():
    name = request.form.get("name", "").strip()
    if not name:
        flash("Give your collection a name.", "error")
        return redirect(request.referrer or url_for("collections"))

    col = Collection(user_id=current_user.id, name=name)
    db.session.add(col)
    db.session.commit()
    flash(f"Created “{name}”.", "success")

    content_id = request.form.get("content_id")
    if content_id:
        return redirect(url_for("save_to_collection", content_id=content_id))
    return redirect(url_for("collections"))


@app.route("/collections/<int:collection_id>")
@login_required
def collection_detail(collection_id):
    col = Collection.query.filter_by(id=collection_id, user_id=current_user.id).first() or abort(404)
    items = [ci.content for ci in col.items]
    return render_template(
        "collection_detail.html", collection=col, items=items, previews=build_previews(items), page="collections",
    )


@app.route("/collections/<int:collection_id>/delete", methods=["POST"])
@login_required
def delete_collection(collection_id):
    col = Collection.query.filter_by(id=collection_id, user_id=current_user.id).first() or abort(404)
    db.session.delete(col)
    db.session.commit()
    flash("Collection deleted.", "info")
    return redirect(url_for("collections"))


@app.route("/save/<int:content_id>", methods=["GET", "POST"])
@login_required
def save_to_collection(content_id):
    item = db.session.get(Content, content_id) or abort(404)

    if request.method == "POST":
        collection_id = request.form.get("collection_id")
        col = Collection.query.filter_by(id=collection_id, user_id=current_user.id).first()
        if not col:
            flash("Pick a collection first.", "error")
            return redirect(url_for("save_to_collection", content_id=content_id))

        exists = CollectionItem.query.filter_by(collection_id=col.id, content_id=item.id).first()
        if not exists:
            db.session.add(CollectionItem(collection_id=col.id, content_id=item.id))
            log_activity(current_user.id, item.id, item.type, "save")
            db.session.commit()
        flash(f"Saved to “{col.name}”.", "success")
        return redirect(url_for("content_detail", content_id=content_id))

    cols = Collection.query.filter_by(user_id=current_user.id).order_by(Collection.created_at.desc()).all()
    return render_template("save_modal.html", item=item, collections=cols)


@app.route("/collections/<int:collection_id>/remove/<int:content_id>", methods=["POST"])
@login_required
def remove_from_collection(collection_id, content_id):
    col = Collection.query.filter_by(id=collection_id, user_id=current_user.id).first() or abort(404)
    CollectionItem.query.filter_by(collection_id=col.id, content_id=content_id).delete()
    db.session.commit()
    flash("Removed.", "info")
    return redirect(url_for("collection_detail", collection_id=collection_id))


# ---------- settings ----------

@app.route("/settings")
@login_required
def settings():
    return render_template("settings.html", page="settings")


@app.errorhandler(413)
def too_large(e):
    flash("That file is too large (200MB limit).", "error")
    return redirect(url_for("upload"))


if __name__ == "__main__":
    app.run(debug=True)
