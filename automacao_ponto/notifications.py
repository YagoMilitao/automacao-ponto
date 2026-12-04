import datetime as dt
import logging
import subprocess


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


def notify_result(target_date: dt.date, result: tuple[str, str]) -> None:
    status, hours = result
    formatted_date = target_date.strftime("%d/%m/%Y")
    if status == "registered":
        title = "Ponto registrado"
        message = f"{hours}h lançadas para {formatted_date}."
        logging.info("Registro confirmado pela Vylex: %sh em %s.", hours, formatted_date)
    elif status == "existing":
        title = "Ponto preservado"
        message = f"O dia {formatted_date} já tinha {hours}h; nada foi alterado."
        logging.info("Registro existente preservado: %sh em %s.", hours, formatted_date)
    elif status == "declined":
        title = "Registro não realizado"
        message = f"O lançamento de {formatted_date} foi adiado."
        logging.info("Lançamento adiado pelo usuário: %s.", formatted_date)
    else:
        raise ValueError(f"Resultado desconhecido da automação: {status!r}")
    notify(title, message)


def notify_test() -> None:
    message = "As notificações da automação estão funcionando."
    logging.info("Teste de notificação solicitado.")
    notify("Automação de ponto", message)
