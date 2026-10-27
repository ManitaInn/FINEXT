from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse, RedirectResponse
from sqlalchemy.exc import OperationalError

from app.database import init_schema, local_engine, primary_available
from app.api import (
    auth_routes,
    business_routes,
    financial_statements_routes,
    import_routes,
    month_end_routes,
    policy_routes,
    risk_analysis_routes,
    sync_routes,
    transaction_routes,
)
from app.services import sync

# Create missing tables/columns (switch to Alembic migrations once the schema stabilizes).
# Supabase is the primary database; the local SQLite file is its offline mirror. Supabase's
# schema is checked by the sync worker's first run, so startup does not wait on the network.
init_schema(local_engine)
sync.start_sync()

app = FastAPI(title="Financial Record & Risk Assessment Platform")

app.add_middleware(sync.SyncMiddleware)
# Dashboard and statement responses are large JSON; compressing them cuts download time.
app.add_middleware(GZipMiddleware, minimum_size=1024)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # tighten this before deploying
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(OperationalError)
async def database_unavailable(_request: Request, _exc: OperationalError):
    return JSONResponse(
        status_code=503,
        content={"detail": "The connection to the database was lost. Please try again in a moment."},
    )


app.include_router(business_routes.router)
app.include_router(auth_routes.router)
app.include_router(financial_statements_routes.router)
app.include_router(risk_analysis_routes.router)
app.include_router(import_routes.router)
app.include_router(transaction_routes.router)
app.include_router(month_end_routes.router)
app.include_router(policy_routes.router)
app.include_router(sync_routes.router)

@app.get("/health")
def health_check():
    return {"status": "ok", "database": "supabase" if primary_available() else "local"}


@app.get("/", include_in_schema=False)
def root():
    return RedirectResponse(url="/docs")
