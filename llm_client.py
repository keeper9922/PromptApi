"""Унифицированный клиент для API больших языковых моделей.

Один интерфейс для разных провайдеров:
- OpenAI-совместимые (OpenAI, DeepSeek, OpenRouter, Groq) — Chat Completions API;
- Anthropic — Messages API через официальный SDK;
- mock — локальная заглушка без сети.

Клиент берёт ключ из переменных окружения (.env), формирует запрос,
повторяет его при временных ошибках, приводит ответ к общей структуре
LLMResponse и записывает метаданные вызова в logs/calls.jsonl.

Пример:
    client = LLMClient()                       # провайдер из LLM_PROVIDER
    r = client.complete("Привет!", system="Отвечай кратко", max_tokens=100)
    print(r.text, r.usage, r.cost)
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import requests
import yaml
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")

RETRY_STATUSES = {408, 409, 429, 500, 502, 503, 504, 529}


# ---------- ошибки ----------

class LLMError(Exception):
    """Базовая ошибка вызова LLM."""

    def __init__(self, message, provider=None, status=None, retryable=False):
        super().__init__(message)
        self.provider = provider
        self.status = status
        self.retryable = retryable


class ConfigError(LLMError):
    """Неизвестный провайдер или не задан ключ."""


class AuthError(LLMError):
    """Ключ неверный или у него нет прав (401/403)."""


class BadRequestError(LLMError):
    """Неверные параметры запроса или модель (400/404/422)."""


class RateLimitError(LLMError):
    """Превышен лимит запросов или исчерпан баланс (429)."""


class ProviderError(LLMError):
    """Ошибка на стороне провайдера (5xx)."""


class LLMConnectionError(LLMError):
    """Сеть недоступна или истёк таймаут."""


# ---------- структуры ----------

@dataclass
class Usage:
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    reasoning_tokens: int = 0     # часть completion_tokens, ушедшая на скрытое рассуждение


@dataclass
class LLMResponse:
    """Структурированный ответ модели с метаданными вызова."""
    text: str
    provider: str
    model: str
    finish_reason: str | None
    usage: Usage
    cost: float | None            # USD, None — нет тарифа для модели
    latency_s: float
    request_id: str | None = None
    attempts: int = 1
    ignored_params: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    raw: dict = field(default_factory=dict, repr=False)

    def to_dict(self, with_raw=False):
        data = asdict(self)
        if not with_raw:
            data.pop("raw")
        return data


def load_providers(path=ROOT / "providers.yaml"):
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)["providers"]


def calc_cost(prices, model, usage):
    """cost = (input_tokens * price_input + output_tokens * price_output) / 1000."""
    price = prices.get(model)
    if price is None and model.endswith(":free"):
        price = {"input": 0.0, "output": 0.0}
    if price is None:
        return None
    return round((usage.prompt_tokens * price["input"]
                  + usage.completion_tokens * price["output"]) / 1000, 8)


# ---------- клиент ----------

class LLMClient:
    def __init__(self, provider=None, model=None, api_key=None, base_url=None,
                 timeout=120.0, max_retries=2, log_path=ROOT / "logs" / "calls.jsonl",
                 session=None):
        providers = load_providers()
        self.provider = provider or os.getenv("LLM_PROVIDER") or "mock"
        if self.provider not in providers:
            raise ConfigError(f"Неизвестный провайдер {self.provider!r}; доступны: {sorted(providers)}")
        self.config = providers[self.provider]
        self.kind = self.config["kind"]
        self.model = model or os.getenv("LLM_MODEL") or self.config["default_model"]
        self.base_url = (base_url or os.getenv(f"{self.provider.upper()}_BASE_URL")
                         or self.config.get("base_url"))
        self.timeout = timeout
        self.max_retries = max_retries
        self.log_path = Path(log_path) if log_path else None
        self.session = session or requests.Session()

        self.api_key = None
        if self.kind != "mock":
            self.api_key = api_key or os.getenv(self.config["key_env"])
            if not self.api_key:
                raise ConfigError(f"Не задан ключ {self.config['key_env']} (добавьте его в .env)",
                                  self.provider)
        if self.kind == "anthropic":
            import anthropic
            # base_url передаётся явно, чтобы не подхватить ANTHROPIC_BASE_URL из окружения
            self._anthropic = anthropic.Anthropic(api_key=self.api_key, base_url=self.base_url,
                                                  timeout=timeout, max_retries=max_retries)

    # --- публичный интерфейс ---

    def chat(self, messages, temperature=None, max_tokens=1024, top_p=None, **extra):
        """Отправляет список сообщений [{role, content}] и возвращает LLMResponse."""
        params = {"temperature": temperature, "max_tokens": max_tokens, "top_p": top_p, **extra}
        params = {k: v for k, v in params.items() if v is not None}
        started = time.perf_counter()
        try:
            handler = {"openai": self._chat_openai, "anthropic": self._chat_anthropic,
                       "mock": self._chat_mock}[self.kind]
            response = handler(messages, params)
        except LLMError as e:
            self._log(messages, params, error=e, latency=time.perf_counter() - started)
            raise
        response.latency_s = round(time.perf_counter() - started, 3)
        if response.finish_reason in ("length", "max_tokens"):
            response.warnings.append("ответ обрезан по max_tokens")
        if not response.text.strip():
            response.warnings.append(
                f"пустой ответ: {response.usage.reasoning_tokens} токенов ушло на рассуждение"
                if response.usage.reasoning_tokens else "пустой ответ")
        response.cost = calc_cost(self.config.get("prices", {}), response.model, response.usage)
        self._log(messages, params, response=response)
        return response

    def complete(self, prompt, system=None, **params):
        """Одиночный запрос: системный промпт (необязательно) и сообщение пользователя."""
        messages = [{"role": "system", "content": system}] if system else []
        messages.append({"role": "user", "content": prompt})
        return self.chat(messages, **params)

    # --- OpenAI-совместимый Chat Completions API ---

    def _chat_openai(self, messages, params):
        url = f"{self.base_url.rstrip('/')}/chat/completions"
        headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json",
                   **self.config.get("headers", {})}
        # extra_body из providers.yaml (например, настройка reasoning у OpenRouter)
        body = {"model": self.model, "messages": messages, **self.config.get("extra_body", {}), **params}

        for attempt in range(1, self.max_retries + 2):
            try:
                resp = self.session.post(url, headers=headers, json=body, timeout=self.timeout)
            except (requests.Timeout, requests.ConnectionError) as e:
                error = LLMConnectionError(f"Нет соединения с {url}: {e}", self.provider, retryable=True)
            else:
                if resp.status_code == 200:
                    return self._parse_openai(resp.json(), attempt)
                error = self._http_error(resp)
            if not error.retryable or attempt > self.max_retries:
                raise error
            time.sleep(self._backoff(attempt, getattr(error, "retry_after", None)))

    def _parse_openai(self, data, attempt):
        if "choices" not in data:  # некоторые шлюзы возвращают ошибку с кодом 200
            raise ProviderError(f"Ответ без choices: {data.get('error', data)}", self.provider)
        choice = data["choices"][0]
        u = data.get("usage") or {}
        usage = Usage(u.get("prompt_tokens", 0), u.get("completion_tokens", 0),
                      u.get("total_tokens", u.get("prompt_tokens", 0) + u.get("completion_tokens", 0)),
                      (u.get("completion_tokens_details") or {}).get("reasoning_tokens") or 0)
        return LLMResponse(text=choice["message"].get("content") or "", provider=self.provider,
                           model=data.get("model", self.model), finish_reason=choice.get("finish_reason"),
                           usage=usage, cost=None, latency_s=0.0, request_id=data.get("id"),
                           attempts=attempt, raw=data)

    def _http_error(self, resp):
        try:
            detail = resp.json().get("error", resp.text)
            if isinstance(detail, dict):
                detail = detail.get("message", detail)
        except ValueError:
            detail = resp.text[:300]
        status = resp.status_code
        message = f"HTTP {status}: {detail}"
        if status in (401, 403):
            error = AuthError(message, self.provider, status)
        elif status == 429:
            error = RateLimitError(message, self.provider, status, retryable=True)
        elif status in RETRY_STATUSES:
            error = ProviderError(message, self.provider, status, retryable=True)
        elif 400 <= status < 500:
            error = BadRequestError(message, self.provider, status)
        else:
            error = ProviderError(message, self.provider, status)
        retry_after = resp.headers.get("Retry-After")
        error.retry_after = float(retry_after) if retry_after and retry_after.isdigit() else None
        return error

    @staticmethod
    def _backoff(attempt, retry_after=None):
        return min(retry_after if retry_after is not None else 2 ** (attempt - 1), 30)

    # --- Anthropic Messages API (официальный SDK) ---

    def _chat_anthropic(self, messages, params):
        import anthropic

        system = "\n\n".join(m["content"] for m in messages if m["role"] == "system")
        turns = [m for m in messages if m["role"] != "system"]
        # Текущие модели Claude не принимают temperature/top_p (ответ 400),
        # поэтому эти параметры не отправляются и помечаются как проигнорированные.
        ignored = [k for k in ("temperature", "top_p") if k in params]
        kwargs = {"model": self.model, "max_tokens": params.get("max_tokens", 1024), "messages": turns,
                  # при отказе модели запрос автоматически повторяется на резервной модели
                  "betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"}
        if system:
            kwargs["system"] = system
        try:
            msg = self._anthropic.beta.messages.create(**kwargs)
        except anthropic.AuthenticationError as e:
            raise AuthError(str(e), self.provider, 401) from e
        except anthropic.PermissionDeniedError as e:
            raise AuthError(str(e), self.provider, 403) from e
        except anthropic.RateLimitError as e:
            raise RateLimitError(str(e), self.provider, 429) from e
        except anthropic.BadRequestError as e:
            raise BadRequestError(str(e), self.provider, 400) from e
        except anthropic.NotFoundError as e:
            raise BadRequestError(str(e), self.provider, 404) from e
        except anthropic.APIStatusError as e:
            raise ProviderError(str(e), self.provider, e.status_code) from e
        except anthropic.APIConnectionError as e:  # включает APITimeoutError
            raise LLMConnectionError(str(e), self.provider) from e

        text = "".join(b.text for b in msg.content if b.type == "text")
        usage = Usage(msg.usage.input_tokens, msg.usage.output_tokens,
                      msg.usage.input_tokens + msg.usage.output_tokens)
        return LLMResponse(text=text, provider=self.provider, model=msg.model,
                           finish_reason=msg.stop_reason, usage=usage, cost=None, latency_s=0.0,
                           request_id=msg.id, ignored_params=ignored, raw=msg.model_dump(mode="json"))

    # --- заглушка ---

    def _chat_mock(self, messages, params):
        prompt = "\n".join(m["content"] for m in messages)
        text = f"[mock] Получено {len(messages)} сообщ., {len(prompt)} симв. Последнее: " \
               f"{messages[-1]['content'][:80]}"
        limit = params.get("max_tokens", 1024)
        out_tokens = min(len(text) // 4 + 1, limit)
        usage = Usage(len(prompt) // 4 + 1, out_tokens, len(prompt) // 4 + 1 + out_tokens)
        return LLMResponse(text=text, provider=self.provider, model=self.model,
                           finish_reason="length" if out_tokens == limit else "stop", usage=usage,
                           cost=None, latency_s=0.0, request_id="mock-" + _digest(prompt)[:12])

    # --- журнал метаданных ---

    def _log(self, messages, params, response=None, error=None, latency=None):
        if not self.log_path:
            return
        prompt = json.dumps(messages, ensure_ascii=False)
        record = {
            "time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "provider": self.provider, "model": self.model, "params": params,
            "messages": len(messages), "prompt_chars": len(prompt), "prompt_sha256": _digest(prompt),
        }
        if response:
            record.update(status="ok", **{k: v for k, v in response.to_dict().items() if k != "text"},
                          response_chars=len(response.text))
        else:
            record.update(status="error", error_type=type(error).__name__, http_status=error.status,
                          error=str(error)[:500], latency_s=round(latency, 3))
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.log_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")


def _digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class Conversation:
    """Диалог поверх LLMClient. Модель не хранит состояние, поэтому история
    передаётся в каждом запросе; для экономии input_tokens отправляются только
    последние max_history сообщений."""

    def __init__(self, client, system=None, max_history=10, **params):
        self.client, self.system, self.max_history, self.params = client, system, max_history, params
        self.history = []

    def context(self):
        recent = self.history[-self.max_history:]
        if recent and recent[0]["role"] == "assistant":  # контекст начинается с реплики пользователя
            recent = recent[1:]
        return ([{"role": "system", "content": self.system}] if self.system else []) + recent

    def send(self, text):
        self.history.append({"role": "user", "content": text})
        try:
            response = self.client.chat(self.context(), **self.params)
        except LLMError:
            self.history.pop()
            raise
        self.history.append({"role": "assistant", "content": response.text})
        return response
