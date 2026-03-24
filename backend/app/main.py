from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.documents import router as documents_router
from app.api.manuscript import router as manuscript_router
from app.core.config import settings
from app.core.database import Base, engine
from sqlalchemy import text

Base.metadata.create_all(bind=engine)


def _run_migrations():
    with engine.connect() as conn:
        text_cols = [
            ("manuscript_sections", "flag_note", "TEXT"),
            ("manuscript_sections", "lock_reason", "TEXT"),
        ]
        for table, col, col_type in text_cols:
            try:
                conn.execute(text(f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS {col} {col_type}"))
                conn.commit()
            except Exception:
                conn.rollback()

        enum_cols = [
            (
                "manuscript_sections",
                "approval_status",
                "approvalstatus",
                "'PENDING', 'REVIEWED', 'APPROVED', 'LOCKED'",
                "'PENDING'",
            ),
        ]
        for table, col, enum_name, enum_vals, default_val in enum_cols:
            try:
                conn.execute(text(f"DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = '{enum_name}') THEN CREATE TYPE {enum_name} AS ENUM ({enum_vals}); END IF; END $$"))
                conn.commit()
            except Exception:
                conn.rollback()
            try:
                conn.execute(text(f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS {col} {enum_name} NOT NULL DEFAULT {default_val}"))
                conn.commit()
            except Exception:
                conn.rollback()


_run_migrations()

app = FastAPI(title=settings.PROJECT_NAME, version="2.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(documents_router)
app.include_router(manuscript_router)


@app.get("/")
def read_root():
    return {"message": f"Welcome to the {settings.PROJECT_NAME} API"}


@app.get("/api/health")
def health_check():
    return {"status": "healthy"}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=True)
