"""Client for the local Ollama chat API."""

import json
import logging
import math
import os
import subprocess
from functools import lru_cache
from http.client import HTTPException as HTTPProtocolError
from threading import Lock
from time import monotonic
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

logger = logging.getLogger(__name__)
DEFAULT_MODEL = "gemma4:12b"
MODEL_8GB = "qwen3.5:9b-q4_K_M"
_pull_lock = Lock()


class LocalModelUnavailable(RuntimeError):
    """Ollama is unreachable or the requested model is unavailable."""


class LocalModelTimeout(RuntimeError):
    """Ollama did not finish in time."""


class LocalModelResponseError(RuntimeError):
    """Ollama returned an invalid or incomplete response."""


def _detect_model() -> str:
    try:
        output = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=memory.total", "--format=csv,noheader,nounits"],
            text=True, timeout=5,
        )
        # Use the largest card, not the sum. Drivers can reserve some of the nominal VRAM.
        memory_mib = max(int(line) for line in output.splitlines() if line.strip())
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        logger.warning("Cannot detect NVIDIA VRAM, using %s: %s", DEFAULT_MODEL, exc)
        return DEFAULT_MODEL
    model = MODEL_8GB if 7680 <= memory_mib < 8704 else DEFAULT_MODEL
    logger.info("Detected %d MiB VRAM, using %s", memory_mib, model)
    return model


def _ensure_qwen(base_url: str) -> None:
    """Only download the automatic 8 GB model when missing from local Ollama."""
    with _pull_lock:
        try:
            with urlopen(f"{base_url}/api/tags", timeout=10) as response:
                models = json.load(response)["models"]
            if any(item["name"].lower() == MODEL_8GB.lower() for item in models):
                return
            logger.info("Downloading %s from the Ollama registry", MODEL_8GB)
            request = Request(
                f"{base_url}/api/pull",
                data=json.dumps({"model": MODEL_8GB, "stream": False}).encode(),
                headers={"Content-Type": "application/json"},
            )
            with urlopen(request, timeout=3600) as response:
                if json.load(response)["status"] != "success":
                    raise LocalModelUnavailable(f"Ollama failed to download {MODEL_8GB}.")
        except (OSError, HTTPProtocolError, ValueError, KeyError, TypeError, AttributeError) as exc:
            raise LocalModelUnavailable(f"Could not prepare {MODEL_8GB} in Ollama: {exc}") from exc


@lru_cache(maxsize=1)
def _automatic_model(base_url: str) -> str:
    model = _detect_model()
    if model == MODEL_8GB and base_url == "http://ollama:11434":
        _ensure_qwen(base_url)
    return model


def configured_model() -> str:
    model = os.getenv("OLLAMA_MODEL", DEFAULT_MODEL)
    if model == "auto":
        return _automatic_model(os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/"))
    return model


def generate_json(
    messages: list[dict[str, str]], schema: dict, *, max_output_tokens: int = 768,
) -> tuple[str, str]:
    base_url = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
    try:
        timeout = float(os.getenv("OLLAMA_TIMEOUT_SECONDS", "120"))
    except ValueError as exc:
        raise LocalModelUnavailable("OLLAMA_TIMEOUT_SECONDS must be a positive number.") from exc
    if not math.isfinite(timeout) or timeout <= 0:
        raise LocalModelUnavailable("OLLAMA_TIMEOUT_SECONDS must be a positive number.")
    model = configured_model()
    request = Request(
        f"{base_url}/api/chat",
        data=json.dumps({
            "model": model,
            "messages": messages,
            "format": schema,
            "stream": False,
            "think": False,
            "options": {"num_ctx": 4096, "num_predict": max_output_tokens, "temperature": 0},
        }).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    stage = schema.get("title", "JSON")
    started = monotonic()
    try:
        with urlopen(request, timeout=timeout) as response:
            result = json.load(response)
    except HTTPError as exc:
        exc.close()
        if exc.code == 404:
            raise LocalModelUnavailable(f"Ollama model {model} is unavailable. Pull it first.") from exc
        if exc.code == 503:
            raise LocalModelUnavailable("Ollama is temporarily unavailable.") from exc
        raise LocalModelResponseError(f"Ollama returned HTTP {exc.code}.") from exc
    except (URLError, TimeoutError) as exc:
        if isinstance(exc, URLError) and not isinstance(exc.reason, TimeoutError):
            raise LocalModelUnavailable("Could not connect to Ollama.") from exc
        logger.warning(
            "Ollama timeout model=%s stage=%s elapsed=%.1fs input_chars=%d",
            model, stage, monotonic() - started, sum(len(message["content"]) for message in messages),
        )
        raise LocalModelTimeout("Ollama request timed out.") from exc
    except OSError as exc:
        raise LocalModelUnavailable("Connection to Ollama was lost.") from exc
    except (json.JSONDecodeError, UnicodeDecodeError, HTTPProtocolError) as exc:
        raise LocalModelResponseError("Ollama returned an invalid response.") from exc

    try:
        content = result["message"]["content"]
    except (KeyError, TypeError) as exc:
        raise LocalModelResponseError("Ollama returned no analysis.") from exc
    if result.get("done") is not True or not isinstance(content, str) or not content.strip():
        raise LocalModelResponseError("Ollama returned an incomplete analysis.")
    elapsed = monotonic() - started
    load_ns = result.get("load_duration")
    logger.log(
        logging.WARNING if elapsed >= 30 else logging.DEBUG,
        "Ollama model=%s stage=%s elapsed=%.1fs load=%s input_tokens=%s output_tokens=%s",
        model, stage, elapsed, f"{load_ns / 1e9:.1f}s" if isinstance(load_ns, int) else "unknown",
        result.get("prompt_eval_count"), result.get("eval_count"),
    )
    if result.get("done_reason") == "length":
        raise LocalModelResponseError("Ollama reached the analysis output limit.")
    return model, content
