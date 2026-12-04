import datetime as dt
from decimal import Decimal, InvalidOperation

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import sync_playwright

from .config import (
    CALENDAR_URL,
    HOURS_TO_REGISTER,
    LOG_DIR,
    POINT_LOG_FILE,
    PROFILE_DIR,
    SITE_URL,
)
from .dates import format_date_pt, normalize_text, validate_hours
from .notifications import ask_confirmation
from .storage import read_json, write_json


def _select_date(page, target_date: dt.date) -> None:
    page.goto(CALENDAR_URL, wait_until="domcontentloaded")
    page.locator("body").wait_for(state="visible", timeout=15000)
    if "calendario-entregas" not in page.url:
        raise RuntimeError(
            "A sessão do site não está ativa. Execute --setup-login para autenticar "
            "no perfil isolado da automação."
        )

    expected_date = normalize_text(format_date_pt(target_date))
    expected_day = normalize_text(format_date_pt(target_date).split(", ", 1)[1])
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
                dialog_text = " ".join(page.locator("h1, h2, h3").all_inner_texts())
        except PlaywrightError:
            dialog_text = ""

        normalized_dialog = normalize_text(dialog_text)
        if expected_date in normalized_dialog or expected_day in normalized_dialog:
            return

        page.keyboard.press("Escape")

    raise RuntimeError(
        f"Não encontrei uma célula de calendário que corresponda a "
        f"{format_date_pt(target_date)}. Nenhum lançamento foi feito."
    )


def _hours_field(page):
    field = page.get_by_label("Serviços Executados", exact=False)
    field.wait_for(state="visible", timeout=5000)
    return field


def _read_field_hours(field) -> Decimal:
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


def register_date(
    target_date: dt.date,
    hours: str = HOURS_TO_REGISTER,
    *,
    confirm_if_empty: bool = False,
) -> tuple[str, str]:
    validate_hours(hours)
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
            _select_date(page, target_date)
            field = _hours_field(page)
            current_hours = _read_field_hours(field)

            if current_hours > 0:
                return "existing", str(current_hours)

            if confirm_if_empty and not ask_confirmation(
                f"O dia {format_date_pt(target_date)} está sem horas registradas. "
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

            log = read_json(POINT_LOG_FILE)
            log[target_date.isoformat()] = {
                "horas": hours,
                "registrado_em": dt.datetime.now().astimezone().isoformat(),
            }
            write_json(POINT_LOG_FILE, log)
            return "registered", hours
        finally:
            context.close()


def prepare_login() -> None:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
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
