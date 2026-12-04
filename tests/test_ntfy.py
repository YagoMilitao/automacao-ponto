import stat
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from automacao_ponto.ntfy import (
    NtfyConfig,
    _validate_config,
    publish_notification,
)
from automacao_ponto.storage import write_private_json


class NtfyTests(unittest.TestCase):
    def test_topic_and_server_are_validated(self):
        config = _validate_config(
            NtfyConfig("https://ntfy.example.test/alerts/", "secure_topic-19")
        )

        self.assertEqual(config.server_url, "https://ntfy.example.test/alerts")

        with self.assertRaises(ValueError):
            _validate_config(NtfyConfig("https://ntfy.example.test", "bad/topic"))

        with self.assertRaisesRegex(ValueError, "HTTPS"):
            _validate_config(NtfyConfig("http://ntfy.example.test", "secure_topic"))

    def test_publish_sends_icon_tag_utf8_and_optional_bearer_token(self):
        response = Mock()
        response.status = 200
        response_context = Mock()
        response_context.__enter__ = Mock(return_value=response)
        response_context.__exit__ = Mock(return_value=False)
        config = NtfyConfig(
            "https://ntfy.example.test",
            "private_topic",
            "test-token",
        )

        with patch(
            "automacao_ponto.ntfy.urlopen",
            return_value=response_context,
        ) as urlopen:
            publish_notification(
                "Ponto registrado",
                "🕒 8h confirmadas",
                tags="heavy_check_mark",
                config=config,
            )

        request = urlopen.call_args.args[0]
        headers = {key.lower(): value for key, value in request.header_items()}
        self.assertEqual(
            request.full_url,
            "https://ntfy.example.test/private_topic",
        )
        self.assertEqual(headers["tags"], "heavy_check_mark")
        self.assertEqual(headers["authorization"], "Bearer test-token")
        self.assertEqual(request.data.decode("utf-8"), "🕒 8h confirmadas")
        self.assertEqual(urlopen.call_args.kwargs["timeout"], 10)

    def test_private_json_is_owner_only(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            config_path = Path(temp_dir) / "ntfy.json"
            write_private_json(config_path, {"topic": "do-not-print"})

            mode = stat.S_IMODE(config_path.stat().st_mode)

        self.assertEqual(mode, 0o600)


if __name__ == "__main__":
    unittest.main()
