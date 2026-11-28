import enum

from sqlalchemy import Column, Date, DateTime, Enum, ForeignKey, Index, Integer, String, Text, func

from app.db.session import Base


class ApplicationStatus(enum.StrEnum):
    APPLIED = "Applied"
    INTERVIEW = "Interview"
    OFFER = "Offer"
    REJECTED = "Rejected"


class UserDB(Base):
    __tablename__ = "users"
    __mapper_args__ = {"eager_defaults": True}  # INSERT ... RETURNING id, created_at

    id = Column(Integer, primary_key=True)
    email = Column(String(320), nullable=False, unique=True)
    hashed_password = Column(String, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())


class ApplicationDB(Base):
    __tablename__ = "applications"
    # INSERT/UPDATE ... RETURNING the server-set columns (id, dates), so no refresh() is needed.
    __mapper_args__ = {"eager_defaults": True}
    __table_args__ = (
        # Match the list queries: filter by user (and status), newest first, id as tie-breaker.
        # The leading user_id column also serves the foreign key.
        Index("ix_applications_user_created", "user_id", "created_at", "id"),
        Index("ix_applications_user_status_created", "user_id", "status", "created_at", "id"),
    )

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    company = Column(String(200), nullable=False)
    role = Column(String(200), nullable=False)
    status = Column(
        # Stored as VARCHAR + CHECK constraint (not a native Postgres ENUM),
        # so adding a new status later is a one-line migration.
        Enum(
            ApplicationStatus,
            name="application_status",
            native_enum=False,
            create_constraint=True,
            length=20,
            values_callable=lambda e: [m.value for m in e],
        ),
        nullable=False,
        default=ApplicationStatus.APPLIED,
        server_default=ApplicationStatus.APPLIED.value,
    )
    applied_on = Column(Date, nullable=True, server_default=func.current_date())
    job_url = Column(String(500), nullable=True)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at = Column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
