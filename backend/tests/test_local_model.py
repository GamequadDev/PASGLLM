import io
import json
import os
import unittest
from unittest.mock import patch
from urllib.error import URLError

import local_model


def response(payload):
    return io.BytesIO(json.dumps(payload).encode())


def chat_response():
    return response({"done": True, "message": {"content": "{}"}})


class AutomaticModelTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, {
            "OLLAMA_MODEL": "auto",
            "OLLAMA_BASE_URL": "http://ollama:11434",
            "OLLAMA_TIMEOUT_SECONDS": "120",
        }))
        self.gpu = self.enterContext(patch("local_model.subprocess.check_output", return_value="8192\n"))
        self.http = self.enterContext(patch("local_model.urlopen"))
        local_model._automatic_model.cache_clear()
        self.addCleanup(local_model._automatic_model.cache_clear)

    def test_8gb_downloads_once_and_chats_with_qwen(self):
        self.http.side_effect = [
            response({"models": []}), response({"status": "success"}), chat_response(), chat_response(),
        ]
        for _ in range(2):
            self.assertEqual(local_model.generate_json([], {}), ("qwen3.5:9b-q4_K_M", "{}"))
        tags, pull, first, second = self.http.call_args_list
        self.assertEqual(tags.args[0], "http://ollama:11434/api/tags")
        self.assertEqual(pull.args[0].full_url, "http://ollama:11434/api/pull")
        for call in (pull, first, second):
            self.assertEqual(json.loads(call.args[0].data)["model"], "qwen3.5:9b-q4_K_M")
        self.gpu.assert_called_once()

    def test_reserved_vram_and_existing_model(self):
        self.gpu.return_value = "4096\n8130\n"
        self.http.side_effect = [response({"models": [{"name": local_model.MODEL_8GB}]}), chat_response()]
        self.assertEqual(local_model.generate_json([], {})[0], local_model.MODEL_8GB)
        self.assertEqual(self.http.call_count, 2)

    def test_other_gpu_sizes_keep_gemma(self):
        for sizes in ("12227", "4096\n4096", "8192\n12288", "6144"):
            with self.subTest(sizes=sizes):
                local_model._automatic_model.cache_clear()
                self.gpu.return_value = sizes
                self.http.return_value = chat_response()
                self.assertEqual(local_model.generate_json([], {})[0], "gemma4:12b")

    def test_missing_nvidia_smi_keeps_default(self):
        self.gpu.side_effect = FileNotFoundError()
        self.http.return_value = chat_response()
        with self.assertLogs("local_model", level="WARNING"):
            self.assertEqual(local_model.generate_json([], {})[0], "gemma4:12b")

    def test_manual_selection_skips_detection_and_download(self):
        os.environ["OLLAMA_MODEL"] = "qwen3:8b"
        self.http.return_value = chat_response()
        self.assertEqual(local_model.generate_json([], {})[0], "qwen3:8b")
        self.gpu.assert_not_called()
        self.http.assert_called_once()

    def test_timeout_identifies_stage_without_logging_report_text(self):
        os.environ["OLLAMA_MODEL"] = "test"
        for error in (TimeoutError(), URLError(TimeoutError())):
            self.http.side_effect = error
            with (
                self.assertLogs("local_model", level="WARNING") as logs,
                self.assertRaises(local_model.LocalModelTimeout),
            ):
                local_model.generate_json([{"role": "user", "content": "secret"}], {"title": "ProductCandidates"})
            self.assertIn("stage=ProductCandidates", logs.output[0])
            self.assertIn("input_chars=6", logs.output[0])
            self.assertNotIn("secret", logs.output[0])

    def test_slow_query_logs_loading_time_and_token_counts(self):
        os.environ["OLLAMA_MODEL"] = "test"
        self.http.return_value = response({
            "done": True, "message": {"content": "{}"}, "load_duration": 32_000_000_000,
            "prompt_eval_count": 825, "eval_count": 64,
        })
        with patch("local_model.monotonic", side_effect=[2, 36]), self.assertLogs("local_model") as logs:
            local_model.generate_json([], {"title": "VerifiedProducts"})
        self.assertIn("stage=VerifiedProducts", logs.output[0])
        self.assertIn("elapsed=34.0s load=32.0s input_tokens=825 output_tokens=64", logs.output[0])

    def test_failed_pull_can_be_retried(self):
        self.http.side_effect = [
            response({"models": []}), URLError("offline"),
            response({"models": []}), response({"status": "success"}), chat_response(),
        ]
        with self.assertRaises(local_model.LocalModelUnavailable):
            local_model.generate_json([], {})
        self.assertEqual(local_model.generate_json([], {})[0], local_model.MODEL_8GB)

    def test_custom_ollama_server_never_receives_pull(self):
        os.environ["OLLAMA_BASE_URL"] = "http://other:11434"
        self.http.return_value = chat_response()
        local_model.generate_json([], {})
        self.http.assert_called_once()
        self.assertEqual(self.http.call_args.args[0].full_url, "http://other:11434/api/chat")
