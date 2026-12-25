from pathlib import Path

# Base directory (where this file lives)
BASE_DIR = Path(__file__).parent

# BLE settings
SCALE_NAME = "tzc"

# Database (stored alongside code)
DATABASE_PATH = BASE_DIR / "measurements.db"

# Dashboard
DASHBOARD_HOST = "0.0.0.0"
DASHBOARD_PORT = 5000
