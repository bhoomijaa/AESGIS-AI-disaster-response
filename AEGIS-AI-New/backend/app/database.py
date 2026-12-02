from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker, DeclarativeBase
from app.core.config import DATABASE_URL

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args, future=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)

class Base(DeclarativeBase):
    pass

def ensure_resource_allocation_mode():
    if "resources" not in inspect(engine).get_table_names():
        return
    columns = {column["name"] for column in inspect(engine).get_columns("resources")}
    if "allocation_mode" not in columns:
        with engine.begin() as connection:
            connection.execute(text(
                "ALTER TABLE resources ADD COLUMN allocation_mode VARCHAR(24) NOT NULL DEFAULT 'consumable'"
            ))

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
