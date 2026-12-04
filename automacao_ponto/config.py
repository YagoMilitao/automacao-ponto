import datetime as dt
from pathlib import Path


SITE_URL = "https://vylex.medcof.tech/"
CALENDAR_URL = f"{SITE_URL.rstrip('/')}/calendario-entregas"

APP_SUPPORT = Path.home() / "Library" / "Application Support" / "automacao-ponto"
PROFILE_DIR = APP_SUPPORT / "chrome-profile"
STATE_FILE = APP_SUPPORT / "state.json"
POINT_LOG_FILE = APP_SUPPORT / "ponto_log.json"
NTFY_CONFIG_FILE = APP_SUPPORT / "ntfy.json"
LOCK_FILE = APP_SUPPORT / "background.lock"

LOG_DIR = APP_SUPPORT / "logs"
ACTIVITY_LOG_FILE = LOG_DIR / "activity.log"
LAUNCHD_STDOUT_FILE = LOG_DIR / "launchd-out.log"
LAUNCHD_STDERR_FILE = LOG_DIR / "launchd-error.log"

LAUNCH_AGENT_LABEL = "br.com.automacao-ponto"
HOURS_TO_REGISTER = "8"
AUTO_REGISTER_TIME = dt.time(hour=17, minute=7)
WAKE_GAP = dt.timedelta(minutes=20)
