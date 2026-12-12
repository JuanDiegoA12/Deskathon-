"""Synchronous Timba adapters with private-by-default routing."""

import asyncio
import json
import logging
import os
from collections.abc import Callable, Collection
from decimal import Decimal, InvalidOperation
from ipaddress import ip_address
from threading import Lock
from time import monotonic
from typing import Annotated, Literal
from urllib.parse import urlsplit

import httpx
from pydantic import Field, ValidationError

from timba.contracts import Contract, ErrorCode, Failure, JsonData, ModelRequest, ModelResponse, RuntimeFailure
from timba.runtime.core import Operations, failure, has_known_secret, remaining

log = logging.getLogger(__name__)
_MAX_RESPONSE = 4 * 1024 * 1024
_GROQ_MODELS = frozenset({"llama-3.3-70b-versatile", "llama-3.1-8b-instant"})


class ModelCall(ModelRequest):
    system: Annotated[str, Field(max_length=32768)] = ""
    response_format: Literal["text", "json"] = "text"
    json_schema: JsonData | None = None
    max_tokens: Annotated[int, Field(ge=1, le=4096)] = 512
    sensitivity: Literal["sensitive", "public", "approved"] = "sensitive"
    external_allowed: bool = False
    task: Literal["analysis", "extraction", "development", "general"] = "general"
    complexity: Literal["light", "complex"] = "light"
    deterministic: bool = False


class Usage(Contract):
    prompt_tokens: Annotated[int, Field(ge=0)] | None = None
    completion_tokens: Annotated[int, Field(ge=0)] | None = None
    cost_usd: Annotated[Decimal, Field(ge=0, allow_inf_nan=False)] | None = None


class ModelResult(ModelResponse, Usage):
    elapsed_seconds: Annotated[float, Field(ge=0, allow_inf_nan=False)]
    backend_seconds: Annotated[float, Field(ge=0, allow_inf_nan=False)] | None = None

    def for_request(self, request: ModelRequest) -> ModelResponse:
        if isinstance(request, ModelCall):
            return self
        return ModelResponse(text=self.text, model=self.model, provider=self.provider)


class TruncatedUsage(Usage):
    elapsed_seconds: Annotated[float, Field(ge=0, allow_inf_nan=False)]
    backend_seconds: Annotated[float, Field(ge=0, allow_inf_nan=False)] | None = None


class OllamaOutputLimit(RuntimeFailure):
    def __init__(self, usage: TruncatedUsage, *, path: str | None = None):
        self.usage = usage
        prefix = f"{path}: " if path else ""
        super().__init__(Failure(code=ErrorCode.INVALID_OUTPUT, message=(
            f"{prefix}Ollama interrumpió la generación al alcanzar el límite de tokens."
        )))


class HttpError(Exception):
    def __init__(self, status: int):
        self.status = status


async def _exchange(method, url, timeout, headers, payload):
    async with asyncio.timeout(timeout):
        async with httpx.AsyncClient(trust_env=False, follow_redirects=False, timeout=timeout) as client:
            kwargs = {"json": payload} if payload is not None else {}
            async with client.stream(method, url, headers=headers, **kwargs) as response:
                if not 200 <= response.status_code < 300:
                    raise HttpError(response.status_code)
                body = bytearray()
                async for chunk in response.aiter_bytes(chunk_size=65536):
                    body.extend(chunk)
                    if len(body) > _MAX_RESPONSE:
                        raise failure(ErrorCode.INVALID_OUTPUT, "La respuesta supera el tamaño permitido.")
                return json.loads(body)


def request_json(method, url, *, timeout, headers=None, payload=None):
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        pass
    else:
        raise failure(ErrorCode.INVALID_INPUT, "Ejecuta el puerto síncrono de modelos en un hilo de trabajo.")
    return asyncio.run(_exchange(method, url, timeout, headers, payload))


def _call(request: ModelRequest) -> ModelCall:
    if isinstance(request, ModelCall):
        return request
    return ModelCall.model_validate(request.model_dump())


def _zero(value) -> bool:
    try:
        return Decimal(str(value)).is_zero()
    except InvalidOperation:
        return False


def _messages(call: ModelCall) -> list[dict[str, str]]:
    system = [{"role": "system", "content": call.system}] if call.system else []
    return [*system, {"role": "user", "content": call.prompt}]


class Provider:
    external = False

    def __init__(self, model: str, allowed: Collection[str], request: Callable):
        self.model = model
        self.allowed_models = frozenset(allowed)
        self.request = request
        self.operations = Operations()

    def supports(self, call: ModelCall) -> bool:
        return (call.model_hint or self.model) in self.allowed_models

    def generate(self, request: ModelRequest) -> ModelResponse:
        call = _call(request)
        deadline = monotonic() + call.timeout_seconds
        result = self.operations.run(call, call.operation_id, deadline, lambda: self.generate_until(call, deadline))
        return result.for_request(request)

    def generate_until(self, call: ModelCall, deadline: float) -> ModelResult:
        if call.deterministic:
            raise failure(ErrorCode.INVALID_INPUT, "La tarea requiere procesamiento determinista.")
        if call.json_schema is not None and (self.external or call.response_format != "json"):
            raise failure(ErrorCode.INVALID_INPUT, "El esquema JSON solo está disponible en generación local JSON.")
        if len(call.prompt) > 64000:
            raise failure(ErrorCode.INVALID_INPUT, "El prompt supera el tamaño permitido.")
        if self.external and (call.sensitivity == "sensitive" or not call.external_allowed):
            raise failure(ErrorCode.INVALID_INPUT, "La solicitud requiere procesamiento local.")
        if self.external and (has_known_secret(call.prompt) or has_known_secret(call.system)):
            raise failure(ErrorCode.INVALID_INPUT, "Se detectó una posible credencial en la solicitud.")
        if not self.supports(call):
            raise failure(ErrorCode.INVALID_INPUT, "Modelo fuera de la lista autorizada.")
        start = monotonic()
        model = call.model_hint or self.model
        text, usage, backend_seconds = self.complete(call, model, deadline)
        try:
            result = ModelResult(
                text=text, model=model, provider=self.name, elapsed_seconds=monotonic() - start,
                backend_seconds=backend_seconds, **usage,
            )
        except ValidationError:
            raise failure(ErrorCode.INVALID_OUTPUT, "El proveedor devolvió una respuesta inválida.") from None
        if call.response_format == "json":
            try:
                json.dumps(json.loads(result.text), allow_nan=False)
            except (ValueError, RecursionError):
                raise failure(ErrorCode.INVALID_OUTPUT, "El contenido del modelo no es JSON válido.") from None
        log.info(
            "model operation=%s provider=%s model=%s prompt_tokens=%s completion_tokens=%s cost_usd=%s seconds=%.3f",
            call.operation_id, self.name, model, result.prompt_tokens, result.completion_tokens,
            result.cost_usd, result.elapsed_seconds,
        )
        return result

    def send(self, method, path, deadline, *, headers=None, payload=None):
        try:
            data = self.request(
                method, self.base_url + path, timeout=remaining(deadline), headers=headers, payload=payload,
            )
        except HttpError as error:
            if error.status == 429:
                raise failure(ErrorCode.QUOTA_EXHAUSTED, "Cuota del proveedor agotada.", True) from None
            if error.status in {408, 504}:
                raise failure(ErrorCode.TIMEOUT, "El proveedor agotó el tiempo de respuesta.", True) from None
            if error.status in {401, 403}:
                raise failure(ErrorCode.UNAVAILABLE, "El proveedor rechazó la autenticación o el acceso.") from None
            if error.status in {400, 422}:
                raise failure(ErrorCode.INVALID_INPUT, "El proveedor rechazó los parámetros.") from None
            raise failure(ErrorCode.UNAVAILABLE, "El proveedor no está disponible.", error.status >= 500) from None
        except (httpx.TimeoutException, TimeoutError):
            raise failure(ErrorCode.TIMEOUT, "El proveedor agotó el tiempo de respuesta.", True) from None
        except (httpx.HTTPError, OSError):
            raise failure(ErrorCode.UNAVAILABLE, "No se pudo conectar con el proveedor.", True) from None
        except (ValueError, RecursionError):
            raise failure(ErrorCode.INVALID_OUTPUT, "El proveedor devolvió JSON inválido.") from None
        if not isinstance(data, dict):
            raise failure(ErrorCode.INVALID_OUTPUT, "El proveedor devolvió una respuesta inválida.")
        return data


class Ollama(Provider):
    name = "ollama"
    _slot = Lock()

    def __init__(
        self, base_url="http://127.0.0.1:11434", model="qwen3:1.7b",
        context_tokens=4096, request=request_json, *, development_max_tokens: int | None = None,
    ):
        url = urlsplit(base_url)
        try:
            local = ip_address(url.hostname or "").is_loopback
            port = url.port
        except ValueError:
            local, port = False, None
        if not (
            local and url.scheme == "http" and port and not url.username and not url.password
            and url.path in {"", "/"} and not url.query and not url.fragment
        ):
            raise ValueError("OLLAMA_BASE_URL debe apuntar a una dirección HTTP numérica de loopback.")
        if not 1024 <= context_tokens <= 8192:
            raise ValueError("El contexto local debe estar entre 1024 y 8192 tokens.")
        if development_max_tokens is not None and (
            type(development_max_tokens) is not int
            or not 1 <= development_max_tokens <= min(4096, context_tokens // 2)
        ):
            raise ValueError("La salida de desarrollo excede el límite del contexto local.")
        super().__init__(model, {model}, request)
        self.base_url = base_url.rstrip("/")
        self.context_tokens = context_tokens
        self.development_max_tokens = development_max_tokens if development_max_tokens is not None else 1024

    def model_tags(self, deadline: float) -> list:
        data = self.send("GET", "/api/tags", deadline)
        models = data.get("models")
        if not isinstance(models, list):
            raise failure(ErrorCode.INVALID_OUTPUT, "Ollama no devolvió una lista de modelos.")
        return models

    def list_models(self, timeout_seconds=5) -> tuple[str, ...]:
        return tuple(
            item["name"] for item in self.model_tags(monotonic() + timeout_seconds)
            if isinstance(item, dict) and isinstance(item.get("name"), str)
        )

    def available(self, timeout_seconds=5) -> bool:
        try:
            return self.model in self.list_models(timeout_seconds)
        except RuntimeFailure:
            return False

    def complete(self, call, model, deadline):
        started = monotonic()
        structured_build = call.task == "development" and call.json_schema is not None
        output_limit = self.development_max_tokens if structured_build else 1024
        if call.max_tokens > min(output_limit, self.context_tokens // 2):
            raise failure(ErrorCode.INVALID_INPUT, "La salida solicitada supera el límite local.")
        payload = {
            "model": model, "messages": _messages(call), "stream": False, "keep_alive": 0,
            "options": {"num_ctx": self.context_tokens, "num_predict": call.max_tokens},
        }
        if model.startswith("qwen3:"):
            payload["think"] = False
        if call.response_format == "json":
            payload["format"] = call.json_schema if call.json_schema is not None else "json"
        if call.json_schema is not None:
            payload["options"]["temperature"] = 0
        if not self._slot.acquire(timeout=remaining(deadline)):
            raise failure(ErrorCode.TIMEOUT, "Ollama sigue ocupado.", True)
        try:
            data = self.send("POST", "/api/chat", deadline, payload=payload)
        finally:
            self._slot.release()
        if data.get("model", model) != model or data.get("done") is False:
            raise failure(ErrorCode.INVALID_OUTPUT, "Ollama respondió con un modelo o estado inesperado.")
        message = data.get("message")
        duration = data.get("total_duration")
        backend_seconds = duration / 1e9 if type(duration) is int and 0 <= duration < 2**63 else None
        usage = {"prompt_tokens": data.get("prompt_eval_count"), "completion_tokens": data.get("eval_count")}
        if call.json_schema is not None and data.get("done_reason") == "length":
            raise OllamaOutputLimit(TruncatedUsage(
                **{key: value for key, value in usage.items() if type(value) is int and value >= 0},
                elapsed_seconds=monotonic() - started,
                backend_seconds=backend_seconds,
            ))
        return (
            message.get("content") if isinstance(message, dict) else None,
            usage,
            backend_seconds,
        )


class ChatAPI(Provider):
    external = True

    def chat(self, call, model, deadline, extras):
        payload = {
            "model": model, "messages": _messages(call), "max_completion_tokens": call.max_tokens,
            "stream": False, **extras,
        }
        if call.response_format == "json":
            payload["response_format"] = {"type": "json_object"}
        data = self.send("POST", "/chat/completions", deadline, headers=self.headers, payload=payload)
        try:
            text = data["choices"][0]["message"]["content"]
            usage = data.get("usage") or {}
            cost = usage.get("cost")
            if cost is not None and not _zero(cost):
                raise failure(ErrorCode.INVALID_OUTPUT, "El proveedor reportó un costo distinto de cero.")
            actual_model = data.get("model", model)
            if self.name == "openrouter":
                actual_model = actual_model.removesuffix(":free")
                expected = model.removesuffix(":free")
            else:
                expected = model
            if actual_model != expected:
                raise failure(ErrorCode.INVALID_OUTPUT, "El proveedor respondió con un modelo inesperado.")
            return text, {
                "prompt_tokens": usage.get("prompt_tokens"),
                "completion_tokens": usage.get("completion_tokens"), "cost_usd": cost,
            }, None
        except (KeyError, TypeError, IndexError, AttributeError):
            raise failure(ErrorCode.INVALID_OUTPUT, "El proveedor devolvió una respuesta inválida.") from None

    @property
    def headers(self):
        if not self.key:
            raise failure(ErrorCode.UNAVAILABLE, "El proveedor está sin configurar.")
        if any(char.isspace() for char in self.key) or not self.key.isascii():
            raise failure(ErrorCode.UNAVAILABLE, "La credencial del proveedor tiene formato inválido.")
        return {"Authorization": f"Bearer {self.key}"}


class Groq(ChatAPI):
    name = "groq"
    base_url = "https://api.groq.com/openai/v1"

    def __init__(self, key="", model="llama-3.3-70b-versatile", free_account=False, request=request_json):
        super().__init__(model, _GROQ_MODELS, request)
        self.key = key
        self.free_account = free_account is True

    def complete(self, call, model, deadline):
        if not self.free_account:
            raise failure(ErrorCode.UNAVAILABLE, "Groq requiere una organización confirmada en el plan gratuito.")
        return self.chat(call, model, deadline, {"service_tier": "on_demand"})


class OpenRouter(ChatAPI):
    name = "openrouter"
    base_url = "https://openrouter.ai/api/v1"

    def __init__(self, key="", model="", allowed_models=(), request=request_json):
        super().__init__(model, (item for item in allowed_models if item.endswith(":free")), request)
        self.key = key

    def complete(self, call, model, deadline):
        data = self.send("GET", "/models", deadline, headers=self.headers)
        models = data.get("data")
        if not isinstance(models, list):
            raise failure(ErrorCode.INVALID_OUTPUT, "No se pudo leer el catálogo de precios.")
        for candidate in models:
            if isinstance(candidate, dict) and candidate.get("id") == model:
                prices = candidate.get("pricing")
                if (isinstance(prices, dict) and {"prompt", "completion"} <= prices.keys()
                        and all(_zero(price) for price in prices.values())):
                    return self.chat(call, model, deadline, {
                        "provider": {"allow_fallbacks": False, "max_price": {
                            "prompt": 0, "completion": 0, "request": 0,
                        }},
                    })
        raise failure(ErrorCode.UNAVAILABLE, "No se pudo confirmar el precio cero del modelo autorizado.")


class ModelRouter:
    def __init__(
        self, ollama: Ollama, groq: Groq | None = None, openrouter: OpenRouter | None = None,
        *, free_only: bool = True, max_cost_usd: Decimal = Decimal("0"),
    ):
        if free_only is not True or max_cost_usd != 0:
            raise ValueError("Timba requiere presupuesto cero y modo exclusivamente gratuito.")
        self.ollama = ollama
        self.remote = tuple(provider for provider in (groq, openrouter) if provider is not None)
        self.operations = Operations()

    @classmethod
    def from_env(cls):
        allowed = os.getenv("OPENROUTER_ALLOWED_MODELS", "").replace(" ", "").split(",")
        return cls(
            Ollama(os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434"),
                   os.getenv("OLLAMA_MODEL", "qwen3:1.7b")),
            Groq(os.getenv("GROQ_API_KEY", ""), os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile"),
                 os.getenv("GROQ_FREE_ACCOUNT") == "true"),
            OpenRouter(os.getenv("OPENROUTER_API_KEY", ""), os.getenv("OPENROUTER_MODEL", ""), allowed),
            free_only=os.getenv("FREE_ONLY", "true") == "true",
            max_cost_usd=Decimal(os.getenv("MAX_COST_USD", "0")),
        )

    def generate(self, request: ModelRequest) -> ModelResponse:
        call = _call(request)
        deadline = monotonic() + call.timeout_seconds
        result = self.operations.run(call, call.operation_id, deadline, lambda: self._route(call, deadline))
        return result.for_request(request)

    def _route(self, call, deadline):
        if call.deterministic:
            raise failure(ErrorCode.INVALID_INPUT, "La tarea requiere procesamiento determinista.")
        if not call.external_allowed or call.sensitivity == "sensitive":
            candidates = (self.ollama,)
        elif call.complexity == "complex" or call.task == "development" or call.max_tokens > 1024:
            candidates = (*self.remote, self.ollama)
        else:
            candidates = (self.ollama, *self.remote)
        last = failure(ErrorCode.UNAVAILABLE, "No hay un modelo autorizado para la solicitud.")
        eligible = [provider for provider in candidates if provider.supports(call)]
        for index, provider in enumerate(eligible):
            for attempt in range(2):
                left = remaining(deadline)
                try:
                    return provider.generate_until(call, monotonic() + left / (len(eligible) - index))
                except RuntimeFailure as error:
                    last = error
                    if error.failure.code == ErrorCode.INVALID_OUTPUT:
                        raise
                    if attempt or error.failure.code != ErrorCode.UNAVAILABLE or not error.failure.retryable:
                        break
        raise last
