# Parse kết quả structured output của LangChain và trích usage an toàn, độc lập provider.
from collections.abc import Mapping
from typing import Any, cast

from pydantic import BaseModel, ValidationError

from src.agentic.model.contract import Output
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


def parse_structured_output(result: dict[str, Any] | BaseModel, schema: type[Output]) -> Output:
    try:
        if isinstance(result, schema):
            return result
        if isinstance(result, BaseModel):
            return schema.model_validate(result.model_dump())
        if result.get("parsing_error") is not None:
            raise ValueError("Structured model parsing failed")
        parsed = result.get("parsed")
        if isinstance(parsed, BaseModel):
            return schema.model_validate(parsed.model_dump())
        return schema.model_validate(parsed)
    except (AttributeError, TypeError, ValueError, ValidationError):
        raise ToolError("invalid_data", "model") from None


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


## Kết quả: output sai schema luôn thành ToolError invalid_data; usage thiếu giữ token_source=unavailable.
