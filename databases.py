from pymongo import MongoClient
from config import EFFECTIVE_MONGO_URI, MONGO_DB_NAME

# Fix MongoDB Atlas SRV DNS resolution timeout on local Wi-Fi routers
try:
    import dns.resolver

    dns.resolver.default_resolver = dns.resolver.Resolver(configure=False)
    dns.resolver.default_resolver.nameservers = ["8.8.8.8", "8.8.4.4", "1.1.1.1"]
except Exception:
    pass

mongo_client = MongoClient(EFFECTIVE_MONGO_URI)
db = (
    mongo_client[MONGO_DB_NAME]
    if MONGO_DB_NAME
    else mongo_client.get_default_database(default="traventureai")
)

trips_collection = db["trips"]
sessions_collection = db["sessions"]
geocode_cache_collection = db["geocode_cache"]
users_collection = db["users"]
refresh_tokens_collection = db["refresh_tokens"]
