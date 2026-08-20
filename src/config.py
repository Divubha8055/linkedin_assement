import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(dotenv_path=BASE_DIR / ".env")

# Ensure required runtime folders exist
(BASE_DIR / "data").mkdir(parents=True, exist_ok=True)
(BASE_DIR / "logs").mkdir(parents=True, exist_ok=True)

LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
LOG_FILE_PATH = os.getenv("LOG_FILE_PATH", str(BASE_DIR / "logs" / "collector.log"))

# Browser settings
BROWSER_PROFILE_PATH = os.getenv("BROWSER_PROFILE_PATH", str(BASE_DIR / "browser_profile"))
CHROME_PROFILE_NAME = os.getenv("CHROME_PROFILE_NAME")

HEADLESS = os.getenv("HEADLESS", "False").lower() in ("true", "1", "yes")
ELEMENT_WAIT = int(os.getenv("ELEMENT_WAIT", "10"))
EXTRACTION_SLEEP = int(os.getenv("EXTRACTION_SLEEP", "3"))
MAX_PAGES = int(os.getenv("MAX_PAGES", "10"))

# Queue settings
REDIS_URL = os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0")

# Storage outputs
INITIAL_DATA_PATH = os.getenv("INITIAL_DATA_PATH", str(BASE_DIR / "data" / "graduates_initial.csv"))
FINAL_DATA_PATH = os.getenv("FINAL_DATA_PATH", str(BASE_DIR / "data" / "graduates_final.csv"))