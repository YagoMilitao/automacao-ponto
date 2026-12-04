import getpass
import logging
import re
from dataclasses import asdict, dataclass
from typing import Optional
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit
from urllib.request import Request, urlopen

from .config import NTFY_CONFIG_FILE
from .storage import read_json, write_private_json


DEFAULT_SERVER_URL = "https://ntfy.sh"
TOPIC_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


class NtfyError(RuntimeError):
    """Falha ao configurar ou enviar uma notificação pelo ntfy."""


@dataclass(frozen=True)
class NtfyConfig:
    server_url: str
    topic: str
    access_token: Optional[str] = None


def _validate_config(config: NtfyConfig) -> NtfyConfig:
    if not isinstance(config.server_url, str) or not isinstance(config.topic, str):
        raise ValueError("Informe o servidor e o tópico ntfy.")
    if config.access_token is not None and not isinstance(config.access_token, str):
        raise ValueError("O token ntfy informado é inválido.")
    parsed_url = urlsplit(config.server_url)
    if (
        parsed_url.scheme != "https"
        or not parsed_url.hostname
        or parsed_url.username
        or parsed_url.password
        or parsed_url.query
        or parsed_url.fragment
    ):
        raise ValueError("Informe uma URL HTTPS base válida do servidor ntfy.")
    if not TOPIC_PATTERN.fullmatch(config.topic):
        raise ValueError(
            "O tópico ntfy deve ter de 1 a 64 caracteres: letras, números, _ ou -."
        )
    if config.access_token and any(char in config.access_token for char in "\r\n"):
        raise ValueError("O token ntfy informado é inválido.")
    return NtfyConfig(
        server_url=config.server_url.rstrip("/"),
        topic=config.topic,
        access_token=config.access_token or None,
    )


def load_config() -> NtfyConfig:
    if not NTFY_CONFIG_FILE.exists():
        raise NtfyError("Configure o ntfy localmente com --configure-ntfy.")
    data = read_json(NTFY_CONFIG_FILE)
    try:
        config = NtfyConfig(
            server_url=data["server_url"],
            topic=data["topic"],
            access_token=data.get("access_token"),
        )
    except (KeyError, TypeError) as exc:
        raise NtfyError("O arquivo local de configuração do ntfy está incompleto.") from exc
    try:
        return _validate_config(config)
    except ValueError as exc:
        raise NtfyError("A configuração local do ntfy é inválida.") from exc


def configure_ntfy() -> None:
    server_url = (
        input(f"Servidor ntfy [{DEFAULT_SERVER_URL}]: ").strip()
        or DEFAULT_SERVER_URL
    )
    topic = getpass.getpass("Tópico ntfy (entrada oculta): ").strip()
    access_token = getpass.getpass(
        "Token de acesso, se necessário (entrada oculta; Enter para nenhum): "
    ).strip()
    config = _validate_config(NtfyConfig(server_url, topic, access_token))
    write_private_json(NTFY_CONFIG_FILE, asdict(config))
    logging.info("Configuração ntfy salva fora do repositório.")


def publish_notification(
    title: str,
    message: str,
    *,
    tags: str,
    config: Optional[NtfyConfig] = None,
) -> None:
    active_config = _validate_config(config or load_config())
    topic_url = (
        f"{active_config.server_url.rstrip('/')}/"
        f"{quote(active_config.topic, safe='')}"
    )
    headers = {
        "Title": title,
        "Priority": "3",
        "Content-Type": "text/plain; charset=utf-8",
    }
    if tags:
        headers["Tags"] = tags
    if active_config.access_token:
        headers["Authorization"] = f"Bearer {active_config.access_token}"

    request = Request(
        topic_url,
        data=message.encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urlopen(request, timeout=10) as response:
            if response.status < 200 or response.status >= 300:
                raise NtfyError(f"O servidor ntfy respondeu HTTP {response.status}.")
    except HTTPError as exc:
        raise NtfyError(f"O servidor ntfy respondeu HTTP {exc.code}.") from None
    except (URLError, TimeoutError, OSError):
        raise NtfyError(
            "Não foi possível conectar ao ntfy. Verifique o servidor e a conexão."
        ) from None
