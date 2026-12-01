from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Integer, String, Text, UniqueConstraint, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

from app.config import settings


class Base(DeclarativeBase):
    pass


class Server(Base):
    __tablename__ = "servers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    collector_type: Mapped[str] = mapped_column(String(32), default="ssh")
    host: Mapped[str] = mapped_column(String(256), default="")
    port: Mapped[int] = mapped_column(Integer, default=22)
    username: Mapped[str] = mapped_column(String(128), default="")
    key_path: Mapped[str] = mapped_column(String(512), default="")
    auth_type: Mapped[str] = mapped_column(String(16), default="key")  # key | password | agent
    password_enc: Mapped[str] = mapped_column(Text, default="")
    log_paths: Mapped[str] = mapped_column(Text, default="[]")
    collect_logs: Mapped[bool] = mapped_column(Boolean, default=True)
    collect_resources: Mapped[bool] = mapped_column(Boolean, default=False)
    instances: Mapped[str] = mapped_column(Text, default="[]")
    plugins: Mapped[str] = mapped_column(Text, default="[]")
    log_plugins: Mapped[str] = mapped_column(Text, default="[]")
    custom_plugins: Mapped[str] = mapped_column(Text, default="[]")
    collect_path: Mapped[str] = mapped_column(Text, default="")
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    last_collect_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_error: Mapped[str] = mapped_column(Text, default="")
    last_resource_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_resource_error: Mapped[str] = mapped_column(Text, default="")
    last_connect_ok: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    last_connect_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_connect_error: Mapped[str] = mapped_column(Text, default="")
    note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class CollectCursor(Base):
    __tablename__ = "collect_cursors"
    __table_args__ = (UniqueConstraint("server_id", "log_path", name="uq_cursor"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    server_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    log_path: Mapped[str] = mapped_column(String(1024), nullable=False)
    offset: Mapped[int] = mapped_column(Integer, default=0)
    size: Mapped[int] = mapped_column(Integer, default=0)
    inode: Mapped[int] = mapped_column(Integer, default=0)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class LogEvent(Base):
    __tablename__ = "log_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    server_id: Mapped[int] = mapped_column(Integer, index=True)
    occurred_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)
    host: Mapped[str] = mapped_column(String(256), default="")
    level: Mapped[str] = mapped_column(String(16), default="info", index=True)
    process_name: Mapped[str] = mapped_column(String(128), default="")
    message: Mapped[str] = mapped_column(Text, default="")
    raw: Mapped[str] = mapped_column(Text, default="")
    signature: Mapped[str] = mapped_column(String(512), default="", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)


class Finding(Base):
    __tablename__ = "findings"
    __table_args__ = (
        UniqueConstraint(
            "server_id", "plugin", "signature", "severity", "bucket",
            name="uq_finding_bucket",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    server_id: Mapped[int] = mapped_column(Integer, index=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    host: Mapped[str] = mapped_column(String(256), default="")
    severity: Mapped[str] = mapped_column(String(16), default="error", index=True)
    signature: Mapped[str] = mapped_column(String(512), default="")
    sample_lines: Mapped[str] = mapped_column(Text, default="[]")
    count: Mapped[int] = mapped_column(Integer, default=1)
    plugin: Mapped[str] = mapped_column(String(128), default="stage1.common")
    ai_comment: Mapped[str] = mapped_column(Text, default="")
    bucket: Mapped[str] = mapped_column(String(16), default="")  # YYYY-MM-DD
    read_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class Report(Base):
    __tablename__ = "reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    plugin: Mapped[str] = mapped_column(String(128), default="daily_report")
    title: Mapped[str] = mapped_column(String(256), default="")
    period_start: Mapped[datetime] = mapped_column(DateTime)
    period_end: Mapped[datetime] = mapped_column(DateTime)
    markdown_path: Mapped[str] = mapped_column(String(1024), default="")
    html_path: Mapped[str] = mapped_column(String(1024), default="")
    summary: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class CollectRun(Base):
    __tablename__ = "collect_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    started_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    servers: Mapped[int] = mapped_column(Integer, default=0)
    lines: Mapped[int] = mapped_column(Integer, default=0)
    findings: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str] = mapped_column(Text, default="")


class Monitor(Base):
    """생존 감시 대상 한 줄. 개인 토큰은 config, 감시 주소는 여기(운영 데이터)."""

    __tablename__ = "monitors"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    url: Mapped[str] = mapped_column(String(512), default="")
    expect_json: Mapped[str] = mapped_column(Text, default="{}")
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    status: Mapped[str] = mapped_column(String(16), default="unknown", index=True)
    fail_streak: Mapped[int] = mapped_column(Integer, default=0)
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_changed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_status_code: Mapped[int] = mapped_column(Integer, default=0)
    last_error: Mapped[str] = mapped_column(Text, default="")
    last_notified: Mapped[str] = mapped_column(Text, default="")
    note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class MonitorEvent(Base):
    """상태가 바뀐 순간만 남긴다. 매 확인을 적으면 쓸데없이 커진다."""

    __tablename__ = "monitor_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    monitor_id: Mapped[int] = mapped_column(Integer, index=True)
    status: Mapped[str] = mapped_column(String(16), default="down")
    occurred_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    detail: Mapped[str] = mapped_column(Text, default="")


def _sqlite_connect_args(url: str) -> dict:
    if url.startswith("sqlite"):
        return {"check_same_thread": False, "timeout": 30}
    return {}


def _configure_sqlite(dbapi_connection, _connection_record) -> None:
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA busy_timeout=30000")
    cursor.execute("PRAGMA synchronous=NORMAL")
    cursor.close()


def make_engine(url: str | None = None):
    db_url = url or settings.database.url
    engine = create_engine(db_url, future=True, connect_args=_sqlite_connect_args(db_url))
    if db_url.startswith("sqlite"):
        event.listen(engine, "connect", _configure_sqlite)
    return engine


engine = make_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)


def init_db() -> None:
    from sqlalchemy import inspect, text

    settings.data_path.mkdir(parents=True, exist_ok=True)
    settings.reports_path.mkdir(parents=True, exist_ok=True)
    Base.metadata.create_all(engine)
    inspector = inspect(engine)
    if inspector.has_table("collect_cursors"):
        columns = {col["name"] for col in inspector.get_columns("collect_cursors")}
        if "inode" not in columns:
            with engine.begin() as conn:
                conn.execute(text("ALTER TABLE collect_cursors ADD COLUMN inode INTEGER DEFAULT 0"))
    if inspector.has_table("servers"):
        columns = {col["name"] for col in inspector.get_columns("servers")}
        added = [
            ("auth_type", "VARCHAR(16) DEFAULT 'key'"),
            ("password_enc", "TEXT DEFAULT ''"),
            ("collect_logs", "BOOLEAN DEFAULT 1"),
            ("collect_resources", "BOOLEAN DEFAULT 0"),
            ("instances", "TEXT DEFAULT '[]'"),
            ("plugins", "TEXT DEFAULT '[]'"),
            ("last_resource_at", "DATETIME"),
            ("last_resource_error", "TEXT DEFAULT ''"),
            ("last_connect_ok", "INTEGER"),
            ("last_connect_at", "DATETIME"),
            ("last_connect_error", "TEXT DEFAULT ''"),
            ("note", "TEXT DEFAULT ''"),
            ("collect_path", "TEXT DEFAULT ''"),
            ("log_plugins", "TEXT DEFAULT '[]'"),
            ("custom_plugins", "TEXT DEFAULT '[]'"),
        ]
        with engine.begin() as conn:
            for column, ddl in added:
                if column not in columns:
                    conn.execute(text(f"ALTER TABLE servers ADD COLUMN {column} {ddl}"))
    if inspector.has_table("findings"):
        columns = {col["name"] for col in inspector.get_columns("findings")}
        if "read_at" not in columns:
            with engine.begin() as conn:
                conn.execute(text("ALTER TABLE findings ADD COLUMN read_at DATETIME"))
