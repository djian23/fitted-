import os
from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.environ["DATABASE_URL"]

# Plafonds d'envoi par défaut (modifiables dans Réglages → Email)
DEFAULT_DAILY_EMAILS = 40
MAX_DMS_PER_DAY = 20

# Taille « micro-influenceur » par défaut
DEFAULT_FOLLOWERS_MIN = 5_000
DEFAULT_FOLLOWERS_MAX = 100_000

USER_AGENT = "Mozilla/5.0 (compatible; FittedBot/1.0; +https://fitted.fr)"
