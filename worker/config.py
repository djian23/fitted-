import os
from dotenv import load_dotenv

load_dotenv()

SUPABASE_URL         = os.environ["SUPABASE_URL"]
SUPABASE_SERVICE_KEY = os.environ["SUPABASE_SERVICE_KEY"]
HIKER_API_KEY        = os.environ.get("HIKER_API_KEY", "")
OPENROUTER_API_KEY   = os.environ.get("OPENROUTER_API_KEY", "")
META_ACCESS_TOKEN    = os.environ.get("META_ACCESS_TOKEN", "")
OUTSCRAPER_API_KEY   = os.environ.get("OUTSCRAPER_API_KEY", "")
INSTAGRAM_USERNAME   = os.environ.get("INSTAGRAM_USERNAME", "")
INSTAGRAM_PASSWORD   = os.environ.get("INSTAGRAM_PASSWORD", "")
SMTP_EMAIL           = os.environ.get("SMTP_EMAIL", "")
SMTP_PASSWORD        = os.environ.get("SMTP_PASSWORD", "")
SMTP_HOST            = os.environ.get("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT            = int(os.environ.get("SMTP_PORT", "587"))
GMAIL_CLIENT_ID      = os.environ.get("GMAIL_CLIENT_ID", "")
GMAIL_CLIENT_SECRET  = os.environ.get("GMAIL_CLIENT_SECRET", "")
GMAIL_REFRESH_TOKEN  = os.environ.get("GMAIL_REFRESH_TOKEN", "")

# Codes NAF ciblés (mode, beauté, food tendance, sport, cosmétiques, déco)
TARGET_NAF_CODES = [
    "4771Z",  # Commerce détail habillement
    "4719B",  # Autres commerces alimentaires
    "4775Z",  # Commerce détail parfumerie
    "4729Z",  # Autres commerces alimentaires spécialisés
    "4764Z",  # Commerce détail articles sport
    "4759B",  # Commerce détail autres équipements
    "7311Z",  # Publicité
    "7312Z",  # Régie publicitaire
    "6201Z",  # Programmation informatique (startups)
    "4762Z",  # Commerce détail journaux
]

# Villes françaises prioritaires
TARGET_CITIES = ["Paris", "Lyon", "Marseille", "Bordeaux", "Lille", "Nantes", "Toulouse"]

# Limites journalières outreach
MAX_EMAILS_PER_DAY = 50
MAX_DMS_PER_DAY    = 30
