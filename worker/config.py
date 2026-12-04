import os
from dotenv import load_dotenv

load_dotenv()

DATABASE_URL       = os.environ["DATABASE_URL"]
HIKER_API_KEY      = os.environ.get("HIKER_API_KEY", "")
OPENROUTER_API_KEY = os.environ.get("OPENROUTER_API_KEY", "")
META_ACCESS_TOKEN  = os.environ.get("META_ACCESS_TOKEN", "")
OUTSCRAPER_API_KEY = os.environ.get("OUTSCRAPER_API_KEY", "")
INSTAGRAM_USERNAME = os.environ.get("INSTAGRAM_USERNAME", "")
INSTAGRAM_PASSWORD = os.environ.get("INSTAGRAM_PASSWORD", "")
SMTP_EMAIL         = os.environ.get("SMTP_EMAIL", "")
SMTP_PASSWORD      = os.environ.get("SMTP_PASSWORD", "")
SMTP_HOST          = os.environ.get("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT          = int(os.environ.get("SMTP_PORT", "587"))
GMAIL_CLIENT_ID    = os.environ.get("GMAIL_CLIENT_ID", "")
GMAIL_CLIENT_SECRET= os.environ.get("GMAIL_CLIENT_SECRET", "")
GMAIL_REFRESH_TOKEN= os.environ.get("GMAIL_REFRESH_TOKEN", "")

TARGET_NAF_CODES = [
    "4771Z", "4719B", "4775Z", "4729Z", "4764Z",
    "4759B", "7311Z", "7312Z", "6201Z", "4762Z",
]

TARGET_CITIES = ["Paris", "Lyon", "Marseille", "Bordeaux", "Lille", "Nantes", "Toulouse"]

MAX_EMAILS_PER_DAY = 50
MAX_DMS_PER_DAY    = 30
