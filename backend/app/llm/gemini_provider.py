"""Centralized Google Gemini REST provider adapted from Project 1 urllib transport."""

import json
import logging
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional, Set, Type, TypeVar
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


def clean_schema_for_gemini(schema: Dict[str, Any], is_root: bool = False) -> Dict[str, Any]:
    """Convert Pydantic JSON Schema into Gemini-compatible OpenAPI schema."""
    if not isinstance(schema, dict):
        return {"type": "OBJECT", "properties": {}} if is_root else schema

    definitions = schema.get("$defs", {})

    def _convert(node: Dict[str, Any], root: bool = False) -> Dict[str, Any]:
        if "$ref" in node:
            ref_name = node["$ref"].split("/")[-1]
            node = definitions.get(ref_name, {})

        res: Dict[str, Any] = {}
        if "anyOf" in node:
            for opt in node["anyOf"]:
                if isinstance(opt, dict) and opt.get("type") != "null":
                    res.update(_convert(opt, root=False))
                    break

        for key, value in node.items():
            if key in ("title", "default", "anyOf", "$defs", "$ref"):
                continue
            if key == "type" and isinstance(value, str):
                res["type"] = value.upper()
            elif key == "properties" and isinstance(value, dict):
                res["properties"] = {
                    prop_k: _convert(prop_v, root=False) for prop_k, prop_v in value.items()
                }
            elif key == "items" and isinstance(value, dict):
                res["items"] = _convert(value, root=False)
            elif key == "additionalProperties":
                continue
            else:
                res[key] = value

        if root or "properties" in res:
            res["type"] = "OBJECT"
            if "properties" not in res:
                res["properties"] = {}
        elif "type" not in res:
            res["type"] = "STRING"
        return res

    return _convert(schema, root=is_root)


class GeminiLLMProvider(BaseLLMProvider):
    """
    Centralized Google Gemini REST provider using stdlib urllib transport.
    Adapted from Project 1 to ensure reliable SSL behavior on Windows Python 3.13,
    structured JSON schema enforcement, and automatic model failover without secret leakage.
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        primary_model: Optional[str] = None,
        fallback_model: Optional[str] = None,
    ):
        self._api_key = settings.gemini_api_key if api_key is None else api_key
        self._primary_model = settings.gemini_model if primary_model is None else primary_model
        self._fallback_model = (
            settings.gemini_fallback_model if fallback_model is None else fallback_model
        )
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
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{clean_model}:generateContent?key={self._api_key}"
        headers = {"Content-Type": "application/json"}
        body = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(url, data=body, headers=headers)

        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            err_body = exc.read().decode("utf-8", errors="replace")
            if exc.code in (429, 503):
                self._exhausted_models.add(clean_model)
            raise LLMProviderError(f"Gemini HTTP {exc.code}: {err_body[:250]}") from exc
        except Exception as exc:
            raise LLMProviderError(f"Gemini transport error: {exc}") from exc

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

        effective_timeout = timeout or float(settings.command_timeout_seconds)
        cleaned_schema = clean_schema_for_gemini(response_schema.model_json_schema(), is_root=True)

        payload: Dict[str, Any] = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {
                "temperature": temperature,
                "responseMimeType": "application/json",
                "responseSchema": cleaned_schema,
            },
        }

        last_error: Optional[Exception] = None
        for candidate in self._candidate_models():
            try:
                raw_resp = self._post_rest(candidate, payload, effective_timeout)
                self._active_model = candidate
                text = (
                    raw_resp.get("candidates", [{}])[0]
                    .get("content", {})
                    .get("parts", [{}])[0]
                    .get("text", "")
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
            except LLMValidationError:
                raise
            except LLMProviderError as err:
                last_error = err
                logger.warning("Model %s failed (%s); checking fallback.", candidate, err)

        raise LLMProviderError(f"All Gemini candidate models failed: {last_error}")
