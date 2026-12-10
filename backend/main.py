import os
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from database import init_db, execute_query
from routes import patients, caretakers, logs, alerts

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in os.environ.get(
        "CORS_ORIGINS", "http://localhost:5173"
    ).split(",") if origin.strip()],
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.on_event("startup")
def startup():
    init_db()

app.include_router(patients.router,   prefix="/api/patients")
app.include_router(caretakers.router, prefix="/api/caretakers")
app.include_router(logs.router,       prefix="/api/logs")
app.include_router(alerts.router,     prefix="/api/alerts")

@app.get("/health")
def health():
    try:
        execute_query("SELECT 1 AS connected")
    except Exception:
        # Never disclose connection parameters or database errors to callers.
        return JSONResponse(status_code=503, content={"status": "unhealthy", "database": "unavailable"})
    return {"status": "healthy", "database": "connected"}
