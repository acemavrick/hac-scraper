import os
from dotenv import load_dotenv

load_dotenv()

ADMIN_KEY = os.getenv("ADMIN_KEY", "1412134a12")
HAC_BASE_URL = os.getenv("HAC_BASE_URL", "https://home-access.cfisd.net/HomeAccess")
TEMP_DIR = os.getenv("TEMP_DIR", "./temp")
OUT_DIR = os.getenv("OUT_DIR", "./out")
TASK_TTL_SECONDS = int(os.getenv("TASK_TTL_SECONDS", "3600"))
PORT = int(os.getenv("PORT", "5301"))
CORS_ORIGINS = os.getenv("CORS_ORIGINS", "*").split(",")
BROWSER_HEADLESS = os.getenv("BROWSER_HEADLESS", "true").lower() == "true"
MAX_CONCURRENT_SCRAPES = int(os.getenv("MAX_CONCURRENT_SCRAPES", "3"))
MAX_SCRAPE_SECONDS = int(os.getenv("MAX_SCRAPE_SECONDS", "120"))
