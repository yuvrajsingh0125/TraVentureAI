import os
from dotenv import load_dotenv
from openai import OpenAI

# Load environment
load_dotenv()

# Read API keys & connection settings
OPENROUTER_API_KEY = os.getenv('OPENROUTER_API_KEY')
GEMINI_API_KEY = os.getenv('GEMINI_API_KEY')
MONGODB_USERNAME = os.getenv('MONGODB_USERNAME')
MONGODB_PASSWORD = os.getenv('MONGODB_PASSWORD')
MONGODB_CLUSTER = os.getenv('MONGODB_CLUSTER')
MONGO_URI = os.getenv('MONGO_URI')
MONGO_DB_NAME = os.getenv('MONGO_DB_NAME')
MONGODB_URI = (
    f'mongodb+srv://{MONGODB_USERNAME}:{MONGODB_PASSWORD}@{MONGODB_CLUSTER}/'
    if (MONGODB_USERNAME and MONGODB_PASSWORD and MONGODB_CLUSTER)
    else None
)
EFFECTIVE_MONGO_URI = MONGO_URI or MONGODB_URI

# Initialize OpenAI-compatible Gemini client
openai_client = (
    OpenAI(api_key=GEMINI_API_KEY, base_url="https://generativelanguage.googleapis.com/v1beta/openai/")
    if GEMINI_API_KEY
    else None
)

maps_demo_key = os.getenv('MAPS_DEMO')
OPENWEATHER_API_KEY = os.getenv('OPENWEATHER_API_KEY')
JWT_SECRET = os.getenv('JWT_SECRET', '')
INTERNAL_SERVICE_SECRET = os.getenv('INTERNAL_SERVICE_SECRET', '')
