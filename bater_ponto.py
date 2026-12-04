import argparse
import datetime as dt
import fcntl
import json
import os
import plistlib
import shlex
import subprocess
import sys
import tempfile
import unicodedata
from decimal import Decimal, InvalidOperation
from pathlib import Path

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import sync_playwright


SITE_URL = "https://vylex.medcof.tech/"
CALENDAR_URL = f"{SITE_URL.rstrip('/')}/calendario-entregas"
APP_SUPPORT = Path.home() / "Library" / "Application Support" / "automacao-ponto"
PROFILE_DIR = APP_SUPPORT / "chrome-profile"
STATE_FILE = APP_SUPPORT / "state.json"
LOG_FILE = APP_SUPPORT / "ponto_log.json"
LOCK_FILE = APP_SUPPORT / "background.lock"
LAUNCH_AGENT_LABEL = "br.com.automacao-ponto"
HOURS_TO_REGISTER = "8"
AUTO_REGISTER_TIME = dt.time(hour=17, minute=7)
WAKE_GAP = dt.timedelta(minutes=20)

WEEKDAYS_PT = (
    "segunda-feira",
    "terça-feira",
    "quarta-feira",
    "quinta-feira",
    "sexta-feira",
    "sábado",
    "domingo",
)
MONTHS_PT = (
    "janeiro",
    "fevereiro",
    "março",
    "abril",
    "maio",
    "junho",
    "julho",
    "agosto",
    "setembro",
    "outubro",
    "novembro",
    "dezembro",
)


def ler_json(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Arquivo JSON inválido: {path}") from exc
    if not isinstance(value, dict):
        raise RuntimeError(f"Formato inesperado no arquivo: {path}")
    return value


def salvar_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = path.with_suffix(path.suffix + ".tmp")
    temporary_path.write_text(
        json.dumps(data, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    temporary_path.replace(path)


def ultimo_dia_util(reference_date: dt.date) -> dt.date:
    target_date = reference_date - dt.timedelta(days=1)
    while target_date.weekday() >= 5:
        target_date -= dt.timedelta(days=1)
    return target_date


def titulo_data_pt(target_date: dt.date) -> str:
    weekday = WEEKDAYS_PT[target_date.weekday()]
    month = MONTHS_PT[target_date.month - 1]
    return f"{weekday}, {target_date.day} de {month} de {target_date.year}"


def normalizar(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text.casefold())
    return " ".join(
        "".join(char for char in decomposed if not unicodedata.combining(char)).split()
    )


def validar_horas(hours: str) -> Decimal:
    try:
        value = Decimal(hours.strip().replace(",", "."))
    except (InvalidOperation, AttributeError) as exc:
        raise ValueError("Horas inválidas; informe um número, por exemplo 8 ou 7,5.") from exc
    if not value.is_finite() or value <= 0 or value > 24:
        raise ValueError("As horas devem ser maiores que 0 e não podem passar de 24.")
    return value


def parse_date(value: str) -> dt.date:
    try:
        return dt.date.fromisoformat(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("Use o formato YYYY-MM-DD.") from exc


def escape_applescript(text: str) -> str:
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ") + '"'


def notificar(title: str, message: str) -> None:
    script = (
        f"display notification {escape_applescript(message)} "
        f"with title {escape_applescript(title)}"
    )
    subprocess.run(["osascript", "-e", script], check=True, capture_output=True, text=True)


def pedir_confirmacao(message: str) -> bool:
    script = f"""
try
    set answer to display dialog {escape_applescript(message)} ¬
        buttons {{"Não", "Registrar"}} default button "Registrar" ¬
        with title "Automação de ponto"
    return button returned of answer
on error number -128
    return "Não"
end try
"""
    result = subprocess.run(
        ["osascript", "-e", script],
        check=True,
        capture_output=True,
        text=True,
    )
    return result.stdout.strip() == "Registrar"


def selecionar_data(page, target_date: dt.date) -> None:
    page.goto(CALENDAR_URL, wait_until="domcontentloaded")
    page.locator("body").wait_for(state="visible", timeout=15000)
    if "calendario-entregas" not in page.url:
        raise RuntimeError(
            "A sessão do site não está ativa. Execute --setup-login para autenticar "
            "no perfil isolado da automação."
        )

    expected_date = normalizar(titulo_data_pt(target_date))
    expected_day = normalizar(
        f"{target_date.day} de {MONTHS_PT[target_date.month - 1]} de {target_date.year}"
    )
    candidates = page.get_by_text(str(target_date.day), exact=True)

    for index in range(candidates.count()):
        candidate = candidates.nth(index)
        if not candidate.is_visible():
            continue
        try:
            candidate.click(timeout=2000)
        except PlaywrightError:
            continue

        dialog = page.get_by_role("dialog")
        try:
            if dialog.count() and dialog.first.is_visible(timeout=1500):
                dialog_text = dialog.first.inner_text(timeout=1500)
            else:
                dialog_text = " ".join(
                    page.locator("h1, h2, h3").all_inner_texts()
                )
        except PlaywrightError:
            dialog_text = ""

        normalized_dialog = normalizar(dialog_text)
        if expected_date in normalized_dialog or expected_day in normalized_dialog:
            return

        page.keyboard.press("Escape")

    raise RuntimeError(
        f"Não encontrei uma célula de calendário que corresponda a "
        f"{titulo_data_pt(target_date)}. Nenhum lançamento foi feito."
    )


def campo_horas(page):
    field = page.get_by_label("Serviços Executados", exact=False)
    field.wait_for(state="visible", timeout=5000)
    return field


def ler_horas_campo(field) -> Decimal:
    raw_value = field.input_value().strip()
    if not raw_value:
        return Decimal("0")
    try:
        value = Decimal(raw_value.replace(",", "."))
    except InvalidOperation as exc:
        raise RuntimeError(f"Valor inesperado no campo de horas: {raw_value!r}") from exc
    if not value.is_finite() or value < 0:
        raise RuntimeError(f"Valor inesperado no campo de horas: {raw_value!r}")
    return value


def registrar_data(
    target_date: dt.date,
    hours: str = HOURS_TO_REGISTER,
    *,
    confirm_if_empty: bool = False,
) -> tuple[str, str]:
    validar_horas(hours)
    if target_date > dt.date.today():
        raise ValueError(f"Data futura ({target_date}) não permitida.")
    if not PROFILE_DIR.exists():
        raise RuntimeError("Perfil do navegador ausente; execute --setup-login primeiro.")

    with sync_playwright() as playwright:
        context = playwright.chromium.launch_persistent_context(
            user_data_dir=str(PROFILE_DIR),
            channel="chrome",
            headless=True,
        )
        try:
            page = context.pages[0] if context.pages else context.new_page()
            selecionar_data(page, target_date)
            field = campo_horas(page)
            current_hours = ler_horas_campo(field)

            if current_hours > 0:
                return "existing", str(current_hours)

            if confirm_if_empty and not pedir_confirmacao(
                f"O dia {titulo_data_pt(target_date)} está sem horas registradas. "
                f"Deseja lançar {hours}h?"
            ):
                return "declined", "0"

            field.fill(hours)
            save_button = page.get_by_role("button", name="Salvar", exact=True)
            save_button.wait_for(state="visible", timeout=5000)
            if not save_button.is_enabled():
                raise RuntimeError("O botão Salvar está desabilitado.")
            save_button.click()
            page.get_by_text("Salvo com sucesso!", exact=False).wait_for(
                state="visible",
                timeout=10000,
            )

            log = ler_json(LOG_FILE)
            log[target_date.isoformat()] = {
                "horas": hours,
                "registrado_em": dt.datetime.now().astimezone().isoformat(),
            }
            salvar_json(LOG_FILE, log)
            return "registered", hours
        finally:
            context.close()


def preparar_login() -> None:
    APP_SUPPORT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        context = playwright.chromium.launch_persistent_context(
            user_data_dir=str(PROFILE_DIR),
            channel="chrome",
            headless=False,
        )
        try:
            page = context.pages[0] if context.pages else context.new_page()
            page.goto(SITE_URL, wait_until="domcontentloaded")
            print(
                "Conclua o login na janela do Chrome que abriu. "
                "Não cole sua senha neste terminal."
            )
            input("Depois de chegar ao site logado, pressione Enter aqui...")
            page.goto(CALENDAR_URL, wait_until="domcontentloaded")
            if "calendario-entregas" not in page.url:
                raise RuntimeError(
                    "Não consegui abrir o calendário autenticado. "
                    "Confirme o login e tente --setup-login novamente."
                )
            print("Sessão salva no perfil privado da automação.")
        finally:
            context.close()


def notificar_resultado(target_date: dt.date, result: tuple[str, str]) -> None:
    status, hours = result
    if status == "registered":
        notificar(
            "Ponto registrado",
            f"{hours}h lançadas para {target_date.strftime('%d/%m/%Y')}.",
        )
    elif status == "existing":
        notificar(
            "Ponto preservado",
            f"O dia {target_date.strftime('%d/%m/%Y')} já tinha {hours}h; nada foi alterado.",
        )
    elif status == "declined":
        notificar(
            "Registro não realizado",
            f"O lançamento de {target_date.strftime('%d/%m/%Y')} foi adiado.",
        )


def registrar_hoje(hours: str, *, ask_first: bool = False) -> None:
    today = dt.date.today()
    if today.weekday() >= 5:
        notificar("Automação de ponto", "Hoje é fim de semana; nenhum lançamento foi feito.")
        return
    if ask_first and not pedir_confirmacao(
        f"Deseja lançar {hours}h para hoje ({titulo_data_pt(today)})?"
    ):
        return
    result = registrar_data(today, hours)
    notificar_resultado(today, result)


def verificar_dia_perdido() -> None:
    target_date = ultimo_dia_util(dt.date.today())
    result = registrar_data(target_date, confirm_if_empty=True)
    notificar_resultado(target_date, result)


def executar_em_background() -> None:
    APP_SUPPORT.mkdir(parents=True, exist_ok=True)
    with LOCK_FILE.open("a", encoding="utf-8") as lock:
        try:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return

        now = dt.datetime.now().astimezone()
        state = ler_json(STATE_FILE)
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
        salvar_json(STATE_FILE, state)

        if now.time() >= AUTO_REGISTER_TIME and now.weekday() < 5:
            today_key = now.date().isoformat()
            if state.get("automatico_concluido_em") != today_key:
                result = registrar_data(now.date(), HOURS_TO_REGISTER)
                state["automatico_concluido_em"] = today_key
                salvar_json(STATE_FILE, state)
                notificar_resultado(now.date(), result)

        if resumed_or_started:
            verificar_dia_perdido()


def instalar_app_na_mesa() -> Path:
    desktop = Path.home() / "Desktop"
    desktop.mkdir(parents=True, exist_ok=True)
    app_path = desktop / "Bater ponto.app"
    if app_path.exists():
        raise FileExistsError(f"O aplicativo já existe: {app_path}")

    command = shlex.join([sys.executable, str(Path(__file__).resolve()), "--manual"])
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


def instalar_launch_agent() -> Path:
    if not (PROFILE_DIR / "Local State").exists():
        raise RuntimeError("Execute --setup-login antes de instalar a automação.")

    APP_SUPPORT.mkdir(parents=True, exist_ok=True)
    logs_dir = APP_SUPPORT / "logs"
    logs_dir.mkdir(parents=True, exist_ok=True)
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

    app_path = instalar_app_na_mesa()
    configuration = {
        "Label": LAUNCH_AGENT_LABEL,
        "ProgramArguments": [
            sys.executable,
            str(Path(__file__).resolve()),
            "--background",
        ],
        "RunAtLoad": True,
        "StartInterval": 900,
        "StartCalendarInterval": {"Hour": 17, "Minute": 7},
        "StandardOutPath": str(logs_dir / "automacao.log"),
        "StandardErrorPath": str(logs_dir / "automacao-error.log"),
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


def criar_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Automação local para registrar horas."
    )
    parser.add_argument("--date", type=parse_date, help="Data YYYY-MM-DD (padrão: hoje)")
    parser.add_argument("--hours", default=HOURS_TO_REGISTER, help="Horas a registrar.")
    parser.add_argument("--headless", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument(
        "--setup-login",
        action="store_true",
        help="Abrir Chrome para autenticar.",
    )
    parser.add_argument(
        "--install-agent",
        action="store_true",
        help="Instalar agendamento e atalho.",
    )
    parser.add_argument("--background", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--manual", action="store_true", help=argparse.SUPPRESS)
    return parser


def main() -> None:
    args = criar_parser().parse_args()
    if sys.platform != "darwin":
        raise RuntimeError("Esta automação e sua instalação foram feitas para macOS.")
    if args.setup_login:
        preparar_login()
        return
    if args.install_agent:
        instalar_launch_agent()
        return
    if args.background:
        executar_em_background()
        return
    if args.manual:
        registrar_hoje(args.hours, ask_first=True)
        return

    target_date = args.date or dt.date.today()
    result = registrar_data(target_date, args.hours)
    notificar_resultado(target_date, result)


if __name__ == "__main__":
    main()
