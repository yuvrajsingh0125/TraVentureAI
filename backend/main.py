from contextlib import asynccontextmanager
import logging
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

import config
from backend.routers import auth, chat, trips, sessions, geocode, providers
from databases import (
    geocode_cache_collection,
    mongo_client,
    refresh_tokens_collection,
    sessions_collection,
    trips_collection,
    users_collection,
)

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Verify MongoDB connectivity/indexes on startup and close MongoClient cleanly on shutdown."""
    try:
        mongo_client.admin.command("ping")
        sessions_collection.create_index("id", unique=True)
        sessions_collection.create_index([("userId", 1), ("updatedAt", -1)])
        trips_collection.create_index([("user_id", 1), ("created_at", -1)])
        geocode_cache_collection.create_index("key", unique=True)
        users_collection.create_index("email", unique=True)
        refresh_tokens_collection.create_index("tokenHash", unique=True)
        refresh_tokens_collection.create_index("userId")
        refresh_tokens_collection.create_index("expiresAt", expireAfterSeconds=0)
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

app.add_middleware(
    CORSMiddleware,
    allow_origins=config.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(chat.router)
app.include_router(trips.router)
app.include_router(sessions.router)
app.include_router(geocode.router)
app.include_router(providers.router)


@app.get("/health", tags=["system"])
def health_check():
    return {"status": "ok", "service": "traventure-backend"}
