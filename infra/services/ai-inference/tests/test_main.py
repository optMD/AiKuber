import io
import unittest
import urllib.error
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from app import main


class TestInference(unittest.TestCase):
    def test_upstream_response_extracts_text(self):
        response = MagicMock()
        response.status = 200
        response.read.return_value = b'{"content":[{"type":"text","text":"Hello"},{"type":"text","text":" world"}],"usage":{"input_tokens":2,"output_tokens":3}}'
        response.__enter__.return_value = response
        with patch.object(main.urllib.request, "urlopen", return_value=response):
            self.assertEqual(main.call_claudehub("prompt"), "Hello world")

    def test_upstream_retries_transient_error(self):
        error = urllib.error.HTTPError("https://example.test", 503, "Unavailable", {}, io.BytesIO())
        response = MagicMock()
        response.status = 200
        response.read.return_value = b'{"content":[{"type":"text","text":"Recovered"}]}'
        response.__enter__.return_value = response
        with patch.object(main.urllib.request, "urlopen", side_effect=[error, response]) as fetch:
            with patch.object(main.time, "sleep"):
                self.assertEqual(main.call_claudehub("prompt"), "Recovered")
        self.assertEqual(fetch.call_count, 2)

    def test_cached_answer_skips_external_api(self):
        request = SimpleNamespace(headers={}, client=SimpleNamespace(host="127.0.0.1"))
        connection = MagicMock()
        connection.__enter__.return_value = connection
        with patch.object(main, "redis_client") as cache:
            cache.incr.return_value = 1
            cache.get.return_value = "Cached answer"
            with patch.object(main, "db_connect", return_value=connection):
                with patch.object(main, "call_claudehub") as upstream:
                    result = main.ask(main.AskIn(prompt="Hello"), request)
        self.assertEqual(result, {"answer": "Cached answer", "from_cache": True})
        upstream.assert_not_called()
        connection.execute.assert_called_once()


if __name__ == "__main__":
    unittest.main()
