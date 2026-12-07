"""Centralized Google Gemini REST provider adapted from Project 1 urllib transport."""

import json
import logging
import re
import socket
import time
import urllib.error
import urllib.request
from typing import Any, Callable, Dict, List, Optional, Set, Tuple, Type, TypeVar
from pydantic import BaseModel, ValidationError

from app.core.config import settings
from app.llm.base import (
    BaseLLMProvider,
    LLMConfigurationError,
    LLMProviderError,
    LLMResult,
    LLMValidationError,
)

logger = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)

_KEY_QUERY_PATTERN = re.compile(r"([?&]key=)[^&\s]+")
_RAW_KEY_PATTERN = re.compile(r"AIza[0-9A-Za-z_-]{10,}")
_RETRYABLE_HTTP_STATUS = {429, 500, 502, 503, 504}
_AUTH_HTTP_STATUS = {401, 403}


def _sanitize_error_text(text: str) -> str:
    masked = _KEY_QUERY_PATTERN.sub(r"\1[REDACTED]", text)
    return _RAW_KEY_PATTERN.sub("[REDACTED_KEY]", masked)


def clean_schema_for_gemini(schema: Dict[str, Any], is_root: bool = False) -> Dict[str, Any]:
    """Convert Pydantic JSON Schema into Gemini-compatible OpenAPI schema."""
    if not isinstance(schema, dict):
        return {"type": "OBJECT", "properties": {}} if is_root else schema

    definitions = schema.get("$defs", {})

    def _convert(
        node: Dict[str, Any],
        root: bool = False,
        visited_refs: Optional[Set[str]] = None,
    ) -> Dict[str, Any]:
        refs = set(visited_refs or set())
        if "$ref" in node:
            ref_name = node["$ref"].split("/")[-1]
            if ref_name in refs:
                return {"type": "OBJECT", "properties": {"value": {"type": "STRING"}}}
            refs.add(ref_name)
            resolved = dict(definitions.get(ref_name, {}))
            # Preserve sibling metadata such as description
            for sibling_k, sibling_v in node.items():
                if sibling_k != "$ref" and sibling_k not in resolved:
                    resolved[sibling_k] = sibling_v
            node = resolved

        res: Dict[str, Any] = {}
        if "anyOf" in node:
            has_null = False
            chosen: Optional[Dict[str, Any]] = None
            for opt in node["anyOf"]:
                if isinstance(opt, dict):
                    if opt.get("type") == "null":
                        has_null = True
                    elif chosen is None:
                        chosen = opt
            if chosen is not None:
                res.update(_convert(chosen, root=False, visited_refs=refs))
            if has_null and res:
                res["nullable"] = True

        has_additional_props = "additionalProperties" in node
        for key, value in node.items():
            if key in ("title", "default", "anyOf", "$defs", "$ref", "additionalProperties"):
                continue
            if key == "type" and isinstance(value, str):
                res["type"] = value.upper()
            elif key == "properties" and isinstance(value, dict):
                res["properties"] = {
                    prop_k: _convert(prop_v, root=False, visited_refs=refs)
                    for prop_k, prop_v in value.items()
                }
            elif key == "items" and isinstance(value, dict):
                res["items"] = _convert(value, root=False, visited_refs=refs)
            elif key == "enum" and isinstance(value, list):
                res["enum"] = [str(item) for item in value]
                if "type" not in res:
                    res["type"] = "STRING"
            elif key == "required" and isinstance(value, list):
                res["required"] = list(value)
            elif key in ("description", "format", "minItems", "maxItems", "nullable"):
                res[key] = value

        # Handle free-form Dict[str, str] (object with additionalProperties and no explicit properties)
        if res.get("type") == "OBJECT" and not res.get("properties") and has_additional_props:
            res["properties"] = {
                "name": {"type": "STRING", "description": "Entity or model name"},
                "fields": {"type": "STRING", "description": "Comma-separated attributes or definition"},
            }

        if root or "properties" in res:
            res["type"] = "OBJECT"
            if "properties" not in res or not res["properties"]:
                res["properties"] = {"value": {"type": "STRING"}}
            if "required" in res:
                valid_props = set(res["properties"].keys())
                res["required"] = [req for req in res["required"] if req in valid_props]
                if not res["required"]:
                    res.pop("required", None)
        elif "type" not in res:
            res["type"] = "STRING"
        return res

    return _convert(schema, root=is_root)


class GeminiLLMProvider(BaseLLMProvider):
    """
    Centralized Google Gemini REST provider using stdlib urllib transport.
    Adapted from Project 1 to ensure reliable SSL behavior on Windows Python 3.13,
    structured JSON schema enforcement, bounded exponential backoff, and model failover.
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        primary_model: Optional[str] = None,
        fallback_model: Optional[str] = None,
        timeout_seconds: Optional[float] = None,
        max_output_tokens: Optional[int] = None,
        max_retries: Optional[int] = None,
        retry_delays: Tuple[float, ...] = (2.0, 4.0, 8.0),
        sleep_fn: Callable[[float], None] = time.sleep,
    ):
        self._api_key = settings.gemini_api_key if api_key is None else api_key
        self._primary_model = settings.gemini_model if primary_model is None else primary_model
        self._fallback_model = (
            settings.gemini_fallback_model if fallback_model is None else fallback_model
        )
        self._timeout_seconds = (
            settings.gemini_timeout_seconds if timeout_seconds is None else float(timeout_seconds)
        )
        self._max_output_tokens = (
            settings.gemini_max_output_tokens
            if max_output_tokens is None
            else int(max_output_tokens)
        )
        self._max_retries = max(
            0, settings.gemini_max_retries if max_retries is None else int(max_retries)
        )
        self._retry_delays = retry_delays
        self._sleep_fn = sleep_fn
        self._active_model: str = self._primary_model
        self._exhausted_models: Set[str] = set()

    @property
    def model_name(self) -> str:
        return self._active_model

    def _candidate_models(self) -> List[str]:
        candidates: List[str] = []
        for model in (self._primary_model, self._fallback_model):
            if model and model not in candidates and model not in self._exhausted_models:
                candidates.append(model)
        if not candidates and self._primary_model:
            candidates.append(self._primary_model)
        return candidates

    def _post_rest(self, model_name: str, payload: Dict[str, Any], timeout: float) -> Dict[str, Any]:
        clean_model = model_name.replace("models/", "")
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{clean_model}:generateContent?key={self._api_key}"
        )
        headers = {"Content-Type": "application/json"}
        body = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(url, data=body, headers=headers)

        max_attempts = 1 + self._max_retries
        last_transient_error: Optional[Exception] = None

        for attempt in range(max_attempts):
            try:
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    return json.loads(resp.read().decode("utf-8"))
            except urllib.error.HTTPError as exc:
                err_body = _sanitize_error_text(exc.read().decode("utf-8", errors="replace"))
                if exc.code in _AUTH_HTTP_STATUS:
                    raise LLMConfigurationError(
                        f"Gemini authentication/authorization error (HTTP {exc.code}): {err_body[:250]}"
                    ) from exc
                if exc.code in _RETRYABLE_HTTP_STATUS:
                    last_transient_error = LLMProviderError(
                        f"Gemini transient HTTP {exc.code}: {err_body[:250]}"
                    )
                    if attempt < max_attempts - 1:
                        delay = self._retry_delays[min(attempt, len(self._retry_delays) - 1)]
                        logger.warning(
                            "Gemini model %s returned HTTP %s (attempt %s/%s); retrying in %.1fs.",
                            clean_model,
                            exc.code,
                            attempt + 1,
                            max_attempts,
                            delay,
                        )
                        self._sleep_fn(delay)
                        continue
                    self._exhausted_models.add(clean_model)
                    raise last_transient_error from exc
                raise LLMProviderError(
                    f"Gemini HTTP {exc.code}: {err_body[:250]}"
                ) from exc
            except (TimeoutError, socket.timeout) as exc:
                last_transient_error = LLMProviderError(
                    f"Gemini request timed out after {timeout}s."
                )
                if attempt < max_attempts - 1:
                    delay = self._retry_delays[min(attempt, len(self._retry_delays) - 1)]
                    logger.warning(
                        "Gemini model %s timed out (attempt %s/%s); retrying in %.1fs.",
                        clean_model,
                        attempt + 1,
                        max_attempts,
                        delay,
                    )
                    self._sleep_fn(delay)
                    continue
                raise last_transient_error from exc
            except urllib.error.URLError as exc:
                reason_text = _sanitize_error_text(str(exc.reason))
                if isinstance(exc.reason, (TimeoutError, socket.timeout)) or "timed out" in reason_text.lower():
                    last_transient_error = LLMProviderError(
                        f"Gemini request timed out after {timeout}s."
                    )
                else:
                    last_transient_error = LLMProviderError(
                        f"Gemini network error: {reason_text}"
                    )
                if attempt < max_attempts - 1:
                    delay = self._retry_delays[min(attempt, len(self._retry_delays) - 1)]
                    logger.warning(
                        "Gemini transport issue on %s (attempt %s/%s); retrying in %.1fs.",
                        clean_model,
                        attempt + 1,
                        max_attempts,
                        delay,
                    )
                    self._sleep_fn(delay)
                    continue
                raise last_transient_error from exc
            except Exception as exc:
                raise LLMProviderError(
                    f"Gemini transport error: {_sanitize_error_text(str(exc))}"
                ) from exc

        raise last_transient_error or LLMProviderError("Gemini request failed.")

    def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_schema: Type[T],
        temperature: float = 0.2,
        timeout: Optional[float] = None,
    ) -> LLMResult:
        if not self._api_key or self._api_key.startswith("your_gemini_api_key"):
            raise LLMConfigurationError(
                "GEMINI_API_KEY is missing or uses a placeholder value."
            )

        effective_timeout = self._timeout_seconds if timeout is None else float(timeout)
        cleaned_schema = clean_schema_for_gemini(response_schema.model_json_schema(), is_root=True)

        payload: Dict[str, Any] = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {
                "temperature": temperature,
                "maxOutputTokens": self._max_output_tokens,
                "responseMimeType": "application/json",
                "responseSchema": cleaned_schema,
            },
        }

        last_error: Optional[Exception] = None
        for candidate in self._candidate_models():
            try:
                raw_resp = self._post_rest(candidate, payload, effective_timeout)
                self._active_model = candidate
                candidates = raw_resp.get("candidates") or []
                first_candidate = candidates[0] if candidates else {}
                finish_reason = first_candidate.get("finishReason", "")
                text = (
                    first_candidate.get("content", {})
                    .get("parts", [{}])[0]
                    .get("text", "")
                )
                if finish_reason == "MAX_TOKENS":
                    raise LLMValidationError(
                        f"Gemini response for {response_schema.__name__} was truncated at maxOutputTokens={self._max_output_tokens}."
                    )
                if not text:
                    raise LLMValidationError("Gemini returned an empty candidate text payload.")

                try:
                    parsed_dict = json.loads(text)
                    validated = response_schema.model_validate(parsed_dict)
                except (json.JSONDecodeError, ValidationError) as val_err:
                    raise LLMValidationError(
                        f"Gemini response failed schema validation for {response_schema.__name__}: {val_err}"
                    ) from val_err

                usage_meta = raw_resp.get("usageMetadata", {})
                token_usage = int(usage_meta.get("totalTokenCount", 0) or 0)
                return LLMResult(
                    raw_text=text,
                    parsed_data=validated.model_dump(),
                    model_name=candidate,
                    token_usage=token_usage,
                    is_mock=False,
                )
            except (LLMConfigurationError, LLMValidationError):
                raise
            except LLMProviderError as err:
                last_error = err
                logger.warning("Model %s failed (%s); checking fallback.", candidate, _sanitize_error_text(str(err)))

        raise LLMProviderError(f"All Gemini candidate models failed: {last_error}")
