import argparse
import datetime as dt
import logging
import subprocess
import sys

from playwright.sync_api import Error as PlaywrightError

from .browser import prepare_login, register_date
from .config import ACTIVITY_LOG_FILE, HOURS_TO_REGISTER, LOG_DIR
from .dates import parse_date
from .launch_agent import install_launch_agent, run_in_background
from .notifications import ask_confirmation, notify, notify_result, notify_test


def _configure_logging() -> None:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        handlers=[
            logging.FileHandler(ACTIVITY_LOG_FILE, encoding="utf-8"),
            logging.StreamHandler(),
        ],
        force=True,
    )


def _create_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Automação local para registrar horas.")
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
    parser.add_argument(
        "--test-notification",
        action="store_true",
        help="Enviar uma notificação de teste do macOS.",
    )
    parser.add_argument("--background", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--manual", action="store_true", help=argparse.SUPPRESS)
    return parser


def main() -> None:
    args = _create_parser().parse_args()
    if sys.platform != "darwin":
        raise RuntimeError("Esta automação e sua instalação foram feitas para macOS.")
    _configure_logging()

    try:
        if args.setup_login:
            prepare_login()
            logging.info("Login inicial concluído.")
            return
        if args.install_agent:
            install_launch_agent()
            return
        if args.test_notification:
            notify_test()
            return
        if args.background:
            run_in_background()
            return
        if args.manual:
            today = dt.date.today()
            if today.weekday() >= 5:
                logging.info("Nenhum lançamento feito: hoje é fim de semana.")
                notify(
                    "Automação de ponto",
                    "Hoje é fim de semana; nenhum lançamento foi feito.",
                )
                return
            if not ask_confirmation(f"Deseja lançar {args.hours}h para hoje?"):
                logging.info("Lançamento manual de hoje cancelado.")
                return
            notify_result(today, register_date(today, args.hours))
            return

        target_date = args.date or dt.date.today()
        notify_result(target_date, register_date(target_date, args.hours))
    except (
        OSError,
        RuntimeError,
        ValueError,
        PlaywrightError,
        subprocess.SubprocessError,
    ) as exc:
        logging.exception("Falha na execução da automação.")
        try:
            notify(
                "Falha na automação de ponto",
                "Confira o calendário antes de tentar novamente. "
                f"Detalhes no log: {ACTIVITY_LOG_FILE}",
            )
        except (OSError, subprocess.SubprocessError) as notification_error:
            logging.error("Não foi possível exibir a notificação: %s", notification_error)
        raise SystemExit(1) from exc
