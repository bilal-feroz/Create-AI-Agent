"""The one place that talks to the language model. It counts every token, also those of unusable answers."""

import logging
from typing import Any, Protocol

import anthropic
from pydantic import BaseModel, ValidationError

from app.config import Settings

log = logging.getLogger("aftershow.extraction")

# Room for the thinking and every field of a long message. It also caps what one message can cost.
MAX_TOKENS = 8000


class ProviderError(Exception):
    """The model gave no usable answer. A person fills in the form, or fixed rules take over."""


class SchemaMissed(ProviderError):
    """The answer did not fit the schema. Asking again can help."""


class Provider(Protocol):
    name: str

    def ask[Answer: BaseModel](
        self, schema: type[Answer], system: str, content: str | list[dict[str, Any]]
    ) -> Answer: ...


class ClaudeProvider:
    def __init__(self, settings: Settings):
        self.name = f"live:{settings.llm_model}"
        self.input_tokens = self.output_tokens = 0
        self._model, self._effort = settings.llm_model, settings.llm_effort
        self._client = anthropic.Anthropic(
            api_key=settings.llm_api_key or None, timeout=settings.llm_timeout_seconds, max_retries=1
        )

    def ask[Answer: BaseModel](
        self, schema: type[Answer], system: str, content: str | list[dict[str, Any]]
    ) -> Answer:
        try:
            response = self._client.beta.messages.create(
                model=self._model,
                max_tokens=MAX_TOKENS,
                system=system,
                messages=[{"role": "user", "content": content}],
                output_config={
                    "effort": self._effort,
                    "format": {"type": "json_schema", "schema": anthropic.transform_schema(schema)},
                },
                # If this model declines a harmless message, another one may read it in the same call.
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            )
        except anthropic.APITimeoutError as err:
            raise ProviderError("timeout") from err
        except anthropic.APIStatusError as err:
            raise ProviderError(f"api status {err.status_code}") from err
        except anthropic.AnthropicError as err:
            raise ProviderError(type(err).__name__) from err
        except TypeError as err:  # How the SDK says that it found neither a key nor a sign-in.
            raise ProviderError(str(err)) from err
        self.input_tokens += response.usage.input_tokens
        self.output_tokens += response.usage.output_tokens
        if response.stop_reason == "schema_enforcement_failed":
            raise SchemaMissed("stopped: schema_enforcement_failed")
        if response.stop_reason != "end_turn":
            raise ProviderError(f"stopped: {response.stop_reason}")
        self.name = f"live:{response.model}"
        return schema.model_validate_json("".join(b.text for b in response.content if b.type == "text"))


def answer_from[Answer: BaseModel](
    provider: Provider, schema: type[Answer], system: str, content: str | list[dict[str, Any]]
) -> Answer | None:
    """Asks once more when the answer does not fit the schema. None when there is no usable answer."""
    for attempt in (1, 2):
        try:
            return provider.ask(schema, system, content)
        except (ValidationError, SchemaMissed):
            log.warning("model output did not match the schema, attempt %d", attempt)
        except ProviderError as err:
            log.warning("model unavailable: %s", err)
            break
    return None
