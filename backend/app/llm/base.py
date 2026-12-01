"""Centralized LLM provider abstraction and structured output types."""

from abc import ABC, abstractmethod
from typing import Optional, Type, TypeVar
from pydantic import BaseModel, Field

T = TypeVar("T", bound=BaseModel)


class LLMProviderError(Exception):
    """Base error raised when an LLM provider request fails."""


class LLMConfigurationError(LLMProviderError):
    """Raised when required LLM credentials or configuration are missing."""


class LLMValidationError(LLMProviderError):
    """Raised when an LLM returns malformed JSON or schema-invalid output."""


class LLMResult(BaseModel):
    """Standardized response envelope returned by all LLM providers."""

    raw_text: str
    parsed_data: dict
    model_name: str
    token_usage: int = Field(default=0, ge=0)
    is_mock: bool = Field(default=False)


class BaseLLMProvider(ABC):
    """Abstract provider interface keeping agents independent of specific LLM SDKs."""

    @property
    @abstractmethod
    def model_name(self) -> str:
        """Identifier of the active model."""

    @property
    def is_mock(self) -> bool:
        """Whether this provider emits deterministic offline mock responses."""
        return False

    @abstractmethod
    def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_schema: Type[T],
        temperature: float = 0.2,
        timeout: Optional[float] = None,
    ) -> LLMResult:
        """Generate a JSON response conforming strictly to response_schema."""
