from datetime import datetime, timezone

from extensions import db


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class AdminUser(db.Model):
    __tablename__ = "admin_users"

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utc_now)
    last_login_at = db.Column(db.DateTime(timezone=True), nullable=True)


class Event(db.Model):
    __tablename__ = "events"

    id = db.Column(db.Integer, primary_key=True)
    event_code = db.Column(db.String(16), unique=True, nullable=False, index=True)
    event_name = db.Column(db.String(120), nullable=False)
    groom_name = db.Column(db.String(80), nullable=True)
    bride_name = db.Column(db.String(80), nullable=True)
    side_a_label = db.Column(db.String(30), nullable=False, default="신부측")
    side_b_label = db.Column(db.String(30), nullable=False, default="신랑측")
    side_order = db.Column(db.String(20), nullable=False, default="bride_first")
    input_pin_hash = db.Column(db.String(255), nullable=False)
    status = db.Column(db.String(20), nullable=False, default="active", index=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now)
    archived_at = db.Column(db.DateTime(timezone=True), nullable=True)
    delete_requested_at = db.Column(db.DateTime(timezone=True), nullable=True)

    gifts = db.relationship("Gift", back_populates="event", lazy="dynamic")
    relationship_categories = db.relationship(
        "RelationshipCategory",
        back_populates="event",
        lazy="dynamic",
        cascade="all, delete-orphan",
    )

    def side_label(self, side: str) -> str:
        return self.side_a_label if side == "a" else self.side_b_label

    def ordered_sides(self) -> list[str]:
        return ["b", "a"] if self.side_order == "groom_first" else ["a", "b"]


class Gift(db.Model):
    __tablename__ = "gifts"
    __table_args__ = (
        db.Index(
            "uq_gifts_active_envelope",
            "event_id",
            "side",
            "envelope_no",
            unique=True,
            postgresql_where=db.text("deleted_at IS NULL"),
            sqlite_where=db.text("deleted_at IS NULL"),
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    event_id = db.Column(db.Integer, db.ForeignKey("events.id"), nullable=False, index=True)
    side = db.Column(db.String(10), nullable=False, default="a", index=True)  # a / b
    envelope_no = db.Column(db.Integer, nullable=False)
    name = db.Column(db.String(80), nullable=False)
    amount = db.Column(db.Integer, nullable=False, default=0)
    meal_ticket_count = db.Column(db.Integer, nullable=False, default=1)
    relation = db.Column(db.String(80), nullable=True)
    memo = db.Column(db.Text, nullable=True)

    created_by_name = db.Column(db.String(80), nullable=True)
    updated_by_name = db.Column(db.String(80), nullable=True)
    deleted_by_name = db.Column(db.String(80), nullable=True)

    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now)
    deleted_at = db.Column(db.DateTime(timezone=True), nullable=True, index=True)

    event = db.relationship("Event", back_populates="gifts")

    @property
    def is_deleted(self) -> bool:
        return self.deleted_at is not None


class RelationshipCategory(db.Model):
    __tablename__ = "relationship_categories"
    __table_args__ = (
        db.UniqueConstraint("event_id", "name", name="uq_relationship_event_name"),
    )

    id = db.Column(db.Integer, primary_key=True)
    event_id = db.Column(db.Integer, db.ForeignKey("events.id"), nullable=False, index=True)
    name = db.Column(db.String(80), nullable=False)
    sort_order = db.Column(db.Integer, nullable=False, default=0)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    is_default = db.Column(db.Boolean, nullable=False, default=False)
    deleted_at = db.Column(db.DateTime(timezone=True), nullable=True)
    deleted_by_name = db.Column(db.String(80), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utc_now)

    event = db.relationship("Event", back_populates="relationship_categories")


class AuditLog(db.Model):
    __tablename__ = "audit_logs"

    id = db.Column(db.Integer, primary_key=True)
    event_id = db.Column(db.Integer, db.ForeignKey("events.id"), nullable=True, index=True)
    gift_id = db.Column(db.Integer, db.ForeignKey("gifts.id"), nullable=True, index=True)
    actor_type = db.Column(db.String(30), nullable=False, default="inputter")  # system_admin / inputter
    actor_name = db.Column(db.String(80), nullable=True)
    action = db.Column(db.String(50), nullable=False)
    detail = db.Column(db.Text, nullable=True)
    category = db.Column(db.String(30), nullable=True)
    summary = db.Column(db.String(255), nullable=True)
    details_json = db.Column(db.JSON, nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utc_now)


def log_action(
    *,
    event_id: int | None,
    action: str,
    actor_type: str = "inputter",
    actor_name: str | None = None,
    gift_id: int | None = None,
    detail: str | None = None,
    category: str | None = None,
    summary: str | None = None,
    details_json: dict | None = None,
) -> None:
    db.session.add(
        AuditLog(
            event_id=event_id,
            gift_id=gift_id,
            actor_type=actor_type,
            actor_name=actor_name,
            action=action,
            detail=detail,
            category=category,
            summary=summary,
            details_json=details_json,
        )
    )
