from contextlib import asynccontextmanager
import logging
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from backend.routers import chat, trips, sessions, geocode, providers
from databases import mongo_client, sessions_collection

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Verify MongoDB connectivity/indexes on startup and close MongoClient cleanly on shutdown."""
    try:
        mongo_client.admin.command("ping")
        sessions_collection.create_index("id", unique=True)
        sessions_collection.create_index([("userId", 1), ("updatedAt", -1)])
    except Exception as exc:
        logger.warning(f"MongoDB startup ping/index check skipped or failed: {exc}")
    try:
        yield
    finally:
        mongo_client.close()


app = FastAPI(
    title="Traventure AI API",
    description="Backend API gateway for Traventure travel planning assistant",
    version="1.0.0",
    lifespan=lifespan,
)

# CORS configuration
# NOTE: In production, replace wildcard with specific trusted origin(s) (e.g. ["https://traventure.app"])
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(chat.router)
app.include_router(trips.router)
app.include_router(sessions.router)
app.include_router(geocode.router)
app.include_router(providers.router)


@app.get("/health", tags=["system"])
def health_check():
    return {"status": "ok", "service": "traventure-backend"}
