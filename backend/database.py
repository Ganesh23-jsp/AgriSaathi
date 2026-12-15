
import os

from dotenv import load_dotenv
from pymongo import MongoClient

# Load environment variables
load_dotenv()

# MongoDB connection
MONGODB_URI = os.getenv(
    "MONGODB_URI",
    "mongodb://127.0.0.1:27017"
)

client = MongoClient(
    MONGODB_URI,
    serverSelectionTimeoutMS=5000
)

# Database and collections
db = client["agrisaathi"]

users_collection = db["users"]
conversations_collection = db["conversations"]


def test_database_connection():
    client.admin.command("ping")
    print("MongoDB connection successful!")
