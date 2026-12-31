import os
from urllib.parse import quote_plus
from pathlib import Path


from dotenv import load_dotenv

load_dotenv()

DB_HOST = os.getenv("NDCC_DB_HOST", "localhost")
DB_PORT = os.getenv("NDCC_DB_PORT", "3306")
DB_USER = os.getenv("NDCC_DB_USER", "ndcc")
DB_PASSWORD = os.getenv("NDCC_DB_PASSWORD", "")
DB_NAME = os.getenv("NDCC_DB_NAME", "ndcc")
APP_PORT = int(os.getenv("NDCC_PORT", "8080"))

DATABASE_URL = (
    f"mysql+pymysql://{quote_plus(DB_USER)}:{quote_plus(DB_PASSWORD)}"
    f"@{DB_HOST}:{DB_PORT}/{DB_NAME}?charset=utf8mb4"
)

MAX_CONFIG_SIZE = 5 * 1024 * 1024  # 5 Mo
# Constructeurs créés par défaut pour chaque nouvelle entreprise (modifiables ensuite dans l'application)
VENDORS = ["Cisco", "Juniper", "Fortinet", "HPE / Aruba", "Huawei", "Autre"]
DEFAULT_FUNCTIONS = ["CORE", "DISTRI", "ACCESS", "DMZ"]
DEFAULT_TEMPLATE_TYPES = ["LINES", "BLOCK", "JSON"]


# --- Authentification ---
import secrets as _secrets
STORAGE_SECRET = os.getenv("NDCC_STORAGE_SECRET") or _secrets.token_hex(32)
ADMIN_USERNAME = os.getenv("NDCC_ADMIN_USERNAME", "admin")
ADMIN_PASSWORD = os.getenv("NDCC_ADMIN_PASSWORD", "")
MIN_PASSWORD_LENGTH = 8

# --- Config files Storage ---
STORAGE_DIR = Path(
    os.getenv("NDCC_CONFIG_DIR") or Path(__file__).resolve().parent.parent / "data" / "configs"
)
# --- Génération des fichiers de templates ---
TEMPLATE_DIR = Path(
    os.getenv("NDCC_TEMPLATE_DIR") or Path(__file__).resolve().parent.parent / "ndcc_files_templates"
)

# --- Journalisation ---
LOG_DIR = Path(os.getenv("NDCC_LOG_DIR") or Path(__file__).resolve().parent.parent / "logs")
LOG_LEVEL = (os.getenv("NDCC_LOG_LEVEL") or "INFO").upper()