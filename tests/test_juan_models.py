from uuid import uuid4

import pytest

from timba.contracts import ErrorCode, ModelRequest, ModelResponse, RuntimeFailure


def test_router_keeps_sensitive_prompts_local_even_when_external_is_authorized():
    from timba.runtime.models import ModelCall, ModelRouter, Ollama, Groq

    def request(method, url, **kwargs):
        assert url == "http://127.0.0.1:11434/api/chat"
        assert kwargs["payload"]["options"]["num_predict"] == 20
        return {"model": "qwen3:1.7b", "message": {"content": "local"}, "eval_count": 4}

    router = ModelRouter(Ollama(request=request), Groq(key="dummy", request=request))
    result = router.generate(ModelCall(
        operation_id=uuid4(), prompt="privado", external_allowed=True,
        max_tokens=20, sensitivity="sensitive", complexity="complex",
    ))
    assert (result.text, result.provider, result.completion_tokens) == ("local", "ollama", 4)
    assert result.cost_usd is None


def test_deterministic_request_is_blocked_before_inference():
    from timba.runtime.models import ModelCall, ModelRouter, Ollama

    def unexpected(*args, **kwargs):
        pytest.fail("La decisión determinista no debe llamar a un modelo")

    router = ModelRouter(Ollama(request=unexpected))
    with pytest.raises(RuntimeFailure) as error:
        router.generate(ModelCall(operation_id=uuid4(), prompt="sumar", deterministic=True))
    assert error.value.failure.code == ErrorCode.INVALID_INPUT


def test_existing_model_contract_defaults_to_local_and_is_idempotent():
    from timba.runtime.models import ModelRouter, Ollama

    calls = []

    def request(method, url, **kwargs):
        calls.append(url)
        return {"message": {"content": "respuesta"}}

    router = ModelRouter(Ollama(request=request))
    call = ModelRequest(operation_id=uuid4(), prompt="hola")
    first = ModelResponse.model_validate_json(router.generate(call).model_dump_json())
    assert first.text == router.generate(call).text == "respuesta"
    assert len(calls) == 1
    with pytest.raises(RuntimeFailure) as error:
        router.generate(call.model_copy(update={"prompt": "distinto"}))
    assert error.value.failure.code == ErrorCode.INVALID_INPUT


def test_groq_requires_free_account_and_maps_failures():
    from timba.runtime.models import Groq, HttpError, ModelCall

    call = ModelCall(operation_id=uuid4(), prompt="publico", sensitivity="public", external_allowed=True)
    for status, code in ((401, ErrorCode.UNAVAILABLE), (429, ErrorCode.QUOTA_EXHAUSTED), (408, ErrorCode.TIMEOUT)):
        def request(*args, **kwargs):
            raise HttpError(status)

        with pytest.raises(RuntimeFailure) as error:
            Groq(key="dummy", free_account=True, request=request).generate(call)
        assert error.value.failure.code == code

    for provider in (Groq(key=""), Groq(key="dummy", free_account=False)):
        with pytest.raises(RuntimeFailure) as error:
            provider.generate(call)
        assert error.value.failure.code == ErrorCode.UNAVAILABLE


def test_openrouter_only_sends_prompt_after_verifying_zero_prices():
    from timba.runtime.models import ModelCall, OpenRouter

    model = "example/test:free"
    payloads = []

    def request(method, url, **kwargs):
        payloads.append(kwargs.get("payload"))
        if method == "GET":
            return {"data": [{"id": model, "pricing": {
                "prompt": "0", "completion": "0", "request": "0",
            }}]}
        return {"model": model, "choices": [{"message": {"content": "ok"}}], "usage": {"cost": 0}}

    result = OpenRouter(key="dummy", model=model, allowed_models={model}, request=request).generate(
        ModelCall(operation_id=uuid4(), prompt="publico", sensitivity="public", external_allowed=True),
    )
    assert result.cost_usd == 0
    assert payloads[0] is None
    assert payloads[1]["provider"]["allow_fallbacks"] is False
    assert payloads[1]["provider"]["max_price"]["completion"] == 0


def test_router_falls_back_from_groq_quota_to_verified_openrouter():
    from timba.runtime.models import Groq, HttpError, ModelCall, ModelRouter, Ollama, OpenRouter

    model = "example/test:free"

    def request(method, url, **kwargs):
        if "api.groq.com" in url:
            raise HttpError(429)
        if method == "GET":
            return {"data": [{"id": model, "pricing": {"prompt": "0", "completion": "0"}}]}
        return {"model": model, "choices": [{"message": {"content": "respaldo"}}]}

    router = ModelRouter(Ollama(), Groq(key="dummy", free_account=True, request=request),
                         OpenRouter(key="dummy", model=model, allowed_models={model}, request=request))
    result = router.generate(ModelCall(
        operation_id=uuid4(), prompt="publico", sensitivity="public",
        external_allowed=True, complexity="complex",
    ))
    assert (result.provider, result.text) == ("openrouter", "respaldo")


def test_openrouter_rejects_unverified_paid_price_before_prompt():
    from timba.runtime.models import ModelCall, OpenRouter

    model = "example/test:free"

    def request(method, url, **kwargs):
        assert method == "GET"
        return {"data": [{"id": model, "pricing": {"prompt": "0", "completion": "0.01"}}]}

    with pytest.raises(RuntimeFailure) as error:
        OpenRouter(key="dummy", model=model, allowed_models={model}, request=request).generate(
            ModelCall(operation_id=uuid4(), prompt="publico", sensitivity="public", external_allowed=True),
        )
    assert error.value.failure.code == ErrorCode.UNAVAILABLE


@pytest.mark.parametrize(("text", "reason", "expected"), [
    ('{"format": "cli",', "stop", "JSON válido"),
    ('{"format":cli}', "stop", "JSON válido"),
    ('{"format": "cli",', "length", "límite de tokens"),
])
def test_structured_ollama_distinguishes_malformed_output_and_token_limit(text, reason, expected):
    from timba.m05_runtime import LocalJsonModel
    from timba.runtime.deployment import _StructuredOllama
    from timba.runtime.models import ModelRouter

    def request(method, url, **kwargs):
        assert (method, url) == ("POST", "http://127.0.0.1:11434/api/chat")
        assert kwargs["payload"]["format"] == {"type": "object"}
        return {"model": "qwen3:1.7b", "done": True, "done_reason": reason, "message": {"content": text}}

    model = LocalJsonModel(ModelRouter(_StructuredOllama(request=request)))
    call = ModelRequest(operation_id=uuid4(), prompt='{"response_schema":{"type":"object"},"input":"sintético"}')
    with pytest.raises(RuntimeFailure, match=expected) as error:
        model.generate(call)
    assert error.value.failure.code == ErrorCode.INVALID_OUTPUT
    assert not error.value.failure.retryable
