from datetime import datetime
from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin

db = SQLAlchemy()


class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(180), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    content = db.relationship("Content", backref="author", lazy=True)


class Content(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    type = db.Column(db.String(10), nullable=False)  # "image" | "video" | "audio" | "blog"
    title = db.Column(db.String(200), nullable=False)
    license = db.Column(db.String(20), default="CC-BY")
    body = db.Column(db.Text, nullable=True)          # used for blog posts
    s3_key = db.Column(db.String(400), nullable=True)  # used for image/video
    mime_type = db.Column(db.String(100), nullable=True)
    size_bytes = db.Column(db.Integer, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    upload_token = db.Column(db.String(40), unique=True, nullable=True)  # one-time token, blocks double-submits at the DB level

    author_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)


class CreditLedger(db.Model):
    """Append-only ledger. Balance is always the sum of a user's deltas — never edit or delete a row."""
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    delta = db.Column(db.Float, nullable=False)  # +1 signup, +0.5 per upload, -1 per download
    reason = db.Column(db.String(20), nullable=False)  # "signup" | "upload" | "download"
    content_id = db.Column(db.Integer, db.ForeignKey("content.id"), nullable=True)
    balance_after = db.Column(db.Float, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class Collection(db.Model):
    """A user-made folder/board (like a Pinterest board) for saving content."""
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    name = db.Column(db.String(80), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    items = db.relationship("CollectionItem", backref="collection", lazy=True, cascade="all, delete-orphan")


class CollectionItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    collection_id = db.Column(db.Integer, db.ForeignKey("collection.id"), nullable=False)
    content_id = db.Column(db.Integer, db.ForeignKey("content.id"), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    content = db.relationship("Content")

    __table_args__ = (db.UniqueConstraint("collection_id", "content_id", name="uq_collection_content"),)


class ActivityLog(db.Model):
    """Lightweight signal for the 'content you might like' feed — a view, download, or save."""
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    content_id = db.Column(db.Integer, db.ForeignKey("content.id"), nullable=False)
    content_type = db.Column(db.String(10), nullable=False)  # denormalized, avoids a join for scoring
    action = db.Column(db.String(10), nullable=False)  # "view" | "download" | "save"
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
