from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from backend.routers import chat, trips, sessions, geocode

app = FastAPI(
    title="Traventure AI API",
    description="Backend API gateway for Traventure travel planning assistant",
    version="1.0.0"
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



@app.get("/health", tags=["system"])
def health_check():
    return {"status": "ok", "service": "traventure-backend"}

