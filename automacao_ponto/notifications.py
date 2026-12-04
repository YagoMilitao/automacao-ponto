import datetime as dt
import logging
import subprocess

from .ntfy import NtfyError, publish_notification

FAILURE_MESSAGE = (
    "Confira o calendário antes de tentar novamente. "
    "Os detalhes técnicos estão no log local do Mac."
)


def _escape_applescript(text: str) -> str:
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ") + '"'


def notify(title: str, message: str) -> None:
    script = (
        f"display notification {_escape_applescript(message)} "
        f"with title {_escape_applescript(title)}"
    )
    subprocess.run(["osascript", "-e", script], check=True, capture_output=True, text=True)


def ask_confirmation(message: str) -> bool:
    script = f"""
try
    set answer to display dialog {_escape_applescript(message)} ¬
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


def _notify_local_best_effort(title: str, message: str) -> None:
    try:
        notify(title, message)
    except (OSError, subprocess.SubprocessError):
        logging.exception("Não foi possível exibir a notificação local do macOS.")


def notify_result(target_date: dt.date, result: tuple[str, str]) -> None:
    status, hours = result
    formatted_date = target_date.strftime("%d/%m/%Y")
    if status == "registered":
        local_title = "✅ Ponto batido"
        remote_title = "Ponto registrado"
        message = (
            f"🕒 O site confirmou: {hours}h lançadas para {formatted_date}."
        )
        tags = "heavy_check_mark"
        logging.info("Registro confirmado pela Vylex: %sh em %s.", hours, formatted_date)
    elif status == "existing":
        local_title = "✅ Ponto já registrado"
        remote_title = "Ponto preservado"
        message = f"🕒 O dia {formatted_date} já tinha {hours}h; nada foi alterado."
        tags = "heavy_check_mark"
        logging.info("Registro existente preservado: %sh em %s.", hours, formatted_date)
    elif status == "declined":
        local_title = "Registro adiado"
        remote_title = "Registro adiado"
        message = f"O lançamento de {formatted_date} foi adiado."
        tags = ""
        logging.info("Lançamento adiado pelo usuário: %s.", formatted_date)
    else:
        raise ValueError(f"Resultado desconhecido da automação: {status!r}")
    try:
        publish_notification(remote_title, message, tags=tags)
    except NtfyError:
        _notify_local_best_effort(
            "⚠️ Falha ao avisar o celular",
            "O resultado pode estar salvo no site; verifique o calendário e o log.",
        )
        raise
    _notify_local_best_effort(local_title, message)


def notify_test() -> None:
    message = "🔔 Teste do aviso de ponto: ntfy está conectado."
    logging.info("Teste de notificação solicitado.")
    publish_notification("Teste de ntfy", message, tags="loudspeaker")
    _notify_local_best_effort("Automação de ponto", message)


def notify_failure(message: str) -> None:
    logging.error("Falha na automação: %s", message)
    logging.error(
        "Detalhes técnicos em "
        "~/Library/Application Support/automacao-ponto/logs/activity.log"
    )
    _notify_local_best_effort("⚠️ Falha na automação de ponto", FAILURE_MESSAGE)
    try:
        publish_notification(
            "Falha na automação de ponto",
            f"⚠️ {FAILURE_MESSAGE}",
            tags="warning",
        )
    except NtfyError:
        logging.exception("Também não foi possível enviar o aviso de falha pelo ntfy.")
