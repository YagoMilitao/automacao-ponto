import datetime as dt
import fcntl
import os
import plistlib
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path

from .browser import register_date
from .config import (
    APP_SUPPORT,
    AUTO_REGISTER_TIME,
    HOURS_TO_REGISTER,
    LAUNCH_AGENT_LABEL,
    LAUNCHD_STDERR_FILE,
    LAUNCHD_STDOUT_FILE,
    LOCK_FILE,
    LOG_DIR,
    PROFILE_DIR,
    STATE_FILE,
    WAKE_GAP,
)
from .dates import previous_business_day
from .notifications import notify_result
from .ntfy import load_config
from .storage import read_json, write_json


def _check_missed_day() -> None:
    target_date = previous_business_day(dt.date.today())
    result = register_date(target_date, confirm_if_empty=True)
    notify_result(target_date, result)


def run_in_background() -> None:
    APP_SUPPORT.mkdir(parents=True, exist_ok=True)
    with LOCK_FILE.open("a", encoding="utf-8") as lock:
        try:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return

        now = dt.datetime.now().astimezone()
        state = read_json(STATE_FILE)
        last_run_value = state.get("last_background_run")
        last_run = (
            dt.datetime.fromisoformat(last_run_value)
            if isinstance(last_run_value, str)
            else None
        )
        resumed_or_started = (
            last_run is None
            or now.date() != last_run.date()
            or now - last_run >= WAKE_GAP
        )
        state["last_background_run"] = now.isoformat()
        write_json(STATE_FILE, state)

        if now.time() >= AUTO_REGISTER_TIME and now.weekday() < 5:
            today_key = now.date().isoformat()
            if state.get("automatico_concluido_em") != today_key:
                result = register_date(now.date(), HOURS_TO_REGISTER)
                notify_result(now.date(), result)
                state["automatico_concluido_em"] = today_key
                write_json(STATE_FILE, state)

        if resumed_or_started:
            _check_missed_day()


def _desktop_app_path() -> Path:
    return Path.home() / "Desktop" / "Bater ponto.app"


def install_desktop_app() -> Path:
    desktop = Path.home() / "Desktop"
    desktop.mkdir(parents=True, exist_ok=True)
    app_path = _desktop_app_path()
    if app_path.exists():
        raise FileExistsError(f"O aplicativo já existe: {app_path}")

    entry_script = Path(__file__).resolve().parents[1] / "bater_ponto.py"
    command = shlex.join([sys.executable, str(entry_script), "--manual"])
    applescript_command = command.replace("\\", "\\\\").replace('"', '\\"')
    source = f'''on run
    try
        do shell script "{applescript_command}"
    on error errorMessage number errorNumber
        display dialog "Falha ao registrar o ponto: " & errorMessage ¬
            buttons {{"OK"}} default button "OK" with title "Automação de ponto"
    end try
end run
'''
    with tempfile.TemporaryDirectory(dir=APP_SUPPORT) as temp_dir:
        source_path = Path(temp_dir) / "BaterPonto.applescript"
        source_path.write_text(source, encoding="utf-8")
        subprocess.run(
            ["osacompile", "-o", str(app_path), str(source_path)],
            check=True,
            capture_output=True,
            text=True,
        )
    return app_path


def install_launch_agent() -> Path:
    if not (PROFILE_DIR / "Local State").exists():
        raise RuntimeError("Execute --setup-login antes de instalar a automação.")
    load_config()

    APP_SUPPORT.mkdir(parents=True, exist_ok=True)
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    agent_path = (
        Path.home()
        / "Library"
        / "LaunchAgents"
        / f"{LAUNCH_AGENT_LABEL}.plist"
    )
    agent_path.parent.mkdir(parents=True, exist_ok=True)
    if agent_path.exists():
        raise FileExistsError(
            f"O LaunchAgent já existe em {agent_path}. "
            "Desinstale a versão anterior antes de reinstalar."
        )

    app_path = install_desktop_app()
    entry_script = Path(__file__).resolve().parents[1] / "bater_ponto.py"
    configuration = {
        "Label": LAUNCH_AGENT_LABEL,
        "ProgramArguments": [sys.executable, str(entry_script), "--background"],
        "RunAtLoad": True,
        "StartInterval": 900,
        "StartCalendarInterval": {"Hour": 17, "Minute": 7},
        "StandardOutPath": str(LAUNCHD_STDOUT_FILE),
        "StandardErrorPath": str(LAUNCHD_STDERR_FILE),
    }
    with agent_path.open("wb") as file:
        plistlib.dump(configuration, file)

    domain = f"gui/{os.getuid()}"
    subprocess.run(
        ["launchctl", "bootstrap", domain, str(agent_path)],
        check=True,
        capture_output=True,
        text=True,
    )
    print(f"LaunchAgent instalado: {agent_path}")
    print(f"Atalho criado: {app_path}")
    return agent_path
