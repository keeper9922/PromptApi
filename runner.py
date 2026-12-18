"""Запуск шаблонов из библиотеки промптов через API LLM.

Runner связывает PromptLibrary и LLMClient: рендерит шаблон, берёт
рекомендуемые параметры модели из шаблона (их можно переопределить),
вызывает API, сохраняет ответ с метаданными в results/ и, если в
библиотеке есть тестовый сценарий, проверяет ответ по его ожиданиям.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from llm_client import LLMClient, LLMResponse
from prompt_library import PromptLibrary, RenderedPrompt, load_yaml

ROOT = Path(__file__).resolve().parent
TRUNCATED = {"length", "max_tokens"}


def timestamp():
    """Текущие дата и время с миллисекундами: 2026-12-18_09-47-05-123."""
    return datetime.now().strftime("%Y-%m-%d_%H-%M-%S-%f")[:-3]


@dataclass
class RunResult:
    template_id: str
    template_version: str
    prompt: RenderedPrompt
    response: LLMResponse
    output_path: Path | None = None
    checks: dict = field(default_factory=dict)

    @property
    def truncated(self):
        return self.response.finish_reason in TRUNCATED

    @property
    def passed(self):
        return bool(self.checks) and self.checks["passed"]


class Runner:
    def __init__(self, client=None, library=None, output_dir=ROOT / "results", system=None):
        self.client = client or LLMClient()
        self.library = library or PromptLibrary()
        self.output_dir = Path(output_dir)
        self.system = system

    def run(self, template_id, params, save=True, check=True, **overrides):
        """Рендерит шаблон, отправляет его в модель и возвращает RunResult.

        overrides — temperature, max_tokens, top_p; без них берутся значения
        из раздела model шаблона.
        """
        prompt = self.library.render(template_id, params, system=self.system)
        generation = {**prompt.model_params, **{k: v for k, v in overrides.items() if v is not None}}
        response = self.client.chat(prompt.messages, **generation)
        result = RunResult(template_id, prompt.template_version, prompt, response)
        if check:
            result.checks = self.check(template_id, response.text)
        if save:
            result.output_path = self._save(result, generation)
        return result

    def run_many(self, template_ids, params, **kwargs):
        return [self.run(t, params, **kwargs) for t in template_ids]

    def check(self, template_id, text):
        """Проверка ответа по сценарию tests/test_<id>.yaml библиотеки ЛР2.

        Метрики считает check_output из promptlib.py самой библиотеки, поэтому
        ответ из API оценивается так же, как ручной ответ в ЛР2: заголовки,
        блоки кода и count, полнота, галлюцинации, объём. Тест, написанный для
        другой версии шаблона, не применяется.
        """
        test_path = self.library.path / "tests" / f"test_{template_id}.yaml"
        if not test_path.is_file():
            return {}
        spec = load_yaml(test_path)
        version = str(spec.get("template_version", ""))
        current = self.library.load(template_id).version
        if version and version != current:
            return {"passed": False, "error": f"тест для версии {version}, шаблон {current}"}
        m = self.library.checker()(text, spec["cases"][0]["expect"])
        (f_ok, f_all, blocks_ok), (c_ok, c_all) = m["format"], m["coverage"]
        words, max_words = m["words"]
        return {
            "headings": f"{f_ok}/{f_all}" if f_all else "-",
            "blocks_ok": blocks_ok,
            "coverage": f"{c_ok}/{c_all}",
            "hallucinations": m["hallucinations"],
            "words": words,
            "max_words": max_words,
            "passed": (f_ok == f_all and blocks_ok and c_ok == c_all and not m["hallucinations"]
                       and (max_words is None or words <= max_words)),
        }

    def _save(self, result, generation):
        r = result.response
        model = re.sub(r"[^\w.-]+", "_", r.model)
        path = self.output_dir / f"{result.template_id}_{model}_{timestamp()}.md"
        meta = {
            "template": result.template_id, "template_version": result.template_version,
            "provider": r.provider, "model": r.model, "generation": generation,
            "finish_reason": r.finish_reason, "usage": r.usage.__dict__, "cost_usd": r.cost,
            "saved_at": datetime.now().isoformat(timespec="milliseconds"),
            "latency_s": r.latency_s, "request_id": r.request_id, "checks": result.checks,
        }
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("<!--\n" + json.dumps(meta, ensure_ascii=False, indent=2) + "\n-->\n\n"
                        + r.text.strip() + "\n", encoding="utf-8")
        return path
