# Parse kết quả structured output của LangChain và trích usage an toàn, độc lập provider.
import math
import re
from collections.abc import Mapping
from typing import Any, cast

from pydantic import BaseModel, ValidationError

from src.agentic.model.contract import Output
from src.agentic.model.pricing import estimate_cost
from src.agentic.tools.shared.contract import ToolError


def strict_json_schema(schema: type[BaseModel]) -> dict[str, Any]:
    """JSON Schema accepted by strict providers (OpenAI via OpenRouter).

    Strict mode demands every property in ``required`` and ``additionalProperties: false`` on
    every object, and rejects ``default``. Optional fields keep their nullable type, so the
    model sends ``null``; the reply is still validated by the Pydantic schema afterwards.
    """

    def tighten(node: Any) -> Any:
        if isinstance(node, dict):
            cleaned = {key: tighten(value) for key, value in node.items() if key != "default"}
            if cleaned.get("type") == "object" and isinstance(cleaned.get("properties"), dict):
                cleaned["required"] = list(cleaned["properties"])
                cleaned["additionalProperties"] = False
            return cleaned
        if isinstance(node, list):
            return [tighten(value) for value in node]
        return node

    result = tighten(schema.model_json_schema())
    result["title"] = schema.__name__
    return cast(dict[str, Any], result)


class StructuredOutputError(ToolError):
    """A fixed diagnostic category; never contains model output or validation input."""

    def __init__(self, reason: str) -> None:
        super().__init__("invalid_data", "model")
        self.reason = reason


def parse_structured_output(result: dict[str, Any] | BaseModel, schema: type[Output]) -> Output:
    try:
        if isinstance(result, schema):
            return result
        if isinstance(result, BaseModel):
            return schema.model_validate(result.model_dump())
        if result.get("parsing_error") is not None:
            metadata = getattr(result.get("raw"), "response_metadata", None)
            if isinstance(metadata, Mapping) and metadata.get("finish_reason") in {
                "length",
                "max_tokens",
            }:
                raise StructuredOutputError("structured_output_truncated")
            raise StructuredOutputError("structured_parse_error")
        parsed = result.get("parsed")
        if isinstance(parsed, BaseModel):
            return schema.model_validate(parsed.model_dump())
        return schema.model_validate(parsed)
    except ValidationError:
        raise StructuredOutputError("structured_schema_error") from None
    except (AttributeError, TypeError, ValueError):
        raise StructuredOutputError("structured_shape_error") from None


def usage_metadata(result: dict[str, Any] | BaseModel) -> dict[str, object]:
    if not isinstance(result, dict):
        return {"token_source": "unavailable"}
    usage = getattr(result.get("raw"), "usage_metadata", None)
    if not isinstance(usage, Mapping):
        return {"token_source": "unavailable"}
    input_tokens = usage.get("input_tokens")
    output_tokens = usage.get("output_tokens")
    details = usage.get("input_token_details")
    cached_tokens = details.get("cache_read") if isinstance(details, Mapping) else None
    values = (input_tokens, output_tokens, cached_tokens)
    if any(value is not None and (type(value) is not int or value < 0) for value in values):
        return {"token_source": "unavailable"}
    return {
        "input_tokens": input_tokens,
        "cached_input_tokens": cached_tokens,
        "output_tokens": output_tokens,
        "token_source": "provider" if input_tokens is not None else "unavailable",
    }


def provider_metadata(result: dict[str, Any] | BaseModel, provider: str) -> dict[str, object]:
    raw = result.get("raw") if isinstance(result, dict) else None
    metadata = getattr(raw, "response_metadata", None)
    if not isinstance(metadata, Mapping):
        return {"cost_status": "unavailable"}
    fields: dict[str, object] = {"cost_status": "unavailable"}
    for target, value, limit in (
        ("resolved_model", metadata.get("model_name") or metadata.get("model"), 255),
        ("model_revision", metadata.get("system_fingerprint"), 128),
        ("provider_request_id", metadata.get("id") or metadata.get("request_id"), 128),
    ):
        if isinstance(value, str) and len(value) <= limit and re.fullmatch(r"[\w./:@-]+", value):
            fields[target] = value
    cost = metadata.get("cost")
    if (
        provider == "openrouter"
        and isinstance(cost, (int, float))
        and not isinstance(cost, bool)
        and math.isfinite(cost)
        and cost >= 0
    ):
        fields["api_cost_usd"] = cost
        fields["cost_status"] = "provider"
    elif cost is None:
        resolved_model = fields.get("resolved_model")
        fields.update(
            estimate_cost(
                provider,
                resolved_model if isinstance(resolved_model, str) else None,
                usage_metadata(result),
            )
        )
    return fields


## Kết quả: output sai schema luôn thành ToolError invalid_data; usage thiếu giữ token_source=unavailable.
