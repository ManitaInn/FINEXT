from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse

from app.database import Base, engine
from app.api import (
    auth_routes,
    business_routes,
    financial_statements_routes,
    import_routes,
    inventory_routes,
    policy_routes,
    risk_analysis_routes,
    transaction_routes,
)

# Create tables that don't exist yet (fine for early development;
# switch to Alembic migrations once the schema stabilizes)
Base.metadata.create_all(bind=engine)

app = FastAPI(title="Financial Record & Risk Assessment Platform")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # tighten this before deploying
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(business_routes.router)
app.include_router(auth_routes.router)
app.include_router(financial_statements_routes.router)
app.include_router(risk_analysis_routes.router)
app.include_router(import_routes.router)
app.include_router(transaction_routes.router)
app.include_router(inventory_routes.router)
app.include_router(policy_routes.router)

@app.get("/health")
def health_check():
    return {"status": "ok"}


@app.get("/", include_in_schema=False)
def root():
    return RedirectResponse(url="/docs")