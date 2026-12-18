"""Юнит-тесты без сети: HTTP и SDK подменяются заглушками.

    python -m unittest -v
"""
import importlib.util
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import requests

import llm_client
from llm_client import (AuthError, BadRequestError, ConfigError, Conversation, LLMClient,
                        LLMConnectionError, RateLimitError, Usage, calc_cost)
from prompt_library import PromptLibrary, PromptLibraryError, load_params
from runner import Runner
import collect_answers
import run_template

ROOT = Path(__file__).resolve().parent.parent
PARAMS = ROOT / "prompt_library/examples/example_coherent/params.yaml"
DOCS = ROOT / "prompt_library/examples/example_coherent/docs"


class FakeResponse:
    def __init__(self, status, data=None, headers=None):
        self.status_code, self._data, self.headers = status, data or {}, headers or {}
        self.text = str(data)

    def json(self):
        return self._data


def ok(text="Ответ", finish="stop", model="gpt-4o-mini"):
    return FakeResponse(200, {"id": "chatcmpl-1", "model": model,
                              "choices": [{"message": {"role": "assistant", "content": text},
                                           "finish_reason": finish}],
                              "usage": {"prompt_tokens": 150, "completion_tokens": 420, "total_tokens": 570}})


class FakeSession:
    def __init__(self, *responses):
        self.responses, self.calls = list(responses), []

    def post(self, url, headers, json, timeout):
        self.calls.append({"url": url, "headers": headers, "json": json})
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def client(session, **kw):
    return LLMClient("openai", api_key="sk-test", session=session, log_path=None, **kw)


@mock.patch.object(llm_client.time, "sleep", lambda s: None)
class OpenAICompatibleTest(unittest.TestCase):
    def test_request_and_structured_response(self):
        s = FakeSession(ok())
        r = client(s).complete("Привет", system="Кратко", temperature=0.3, max_tokens=2048, top_p=0.95)
        call = s.calls[0]
        self.assertTrue(call["url"].endswith("/v1/chat/completions"))
        self.assertEqual(call["headers"]["Authorization"], "Bearer sk-test")
        self.assertEqual([m["role"] for m in call["json"]["messages"]], ["system", "user"])
        self.assertEqual((call["json"]["temperature"], call["json"]["max_tokens"], call["json"]["top_p"]),
                         (0.3, 2048, 0.95))
        self.assertEqual((r.text, r.finish_reason, r.usage.total_tokens), ("Ответ", "stop", 570))
        # (150 * 0.00015 + 420 * 0.0006) / 1000
        self.assertAlmostEqual(r.cost, 0.0002745)

    def test_reasoning_ate_max_tokens(self):
        resp = ok("", "length")
        resp._data["usage"]["completion_tokens_details"] = {"reasoning_tokens": 420}
        r = client(FakeSession(resp)).complete("x")
        self.assertEqual(r.usage.reasoning_tokens, 420)
        self.assertIn("ответ обрезан по max_tokens", r.warnings)
        self.assertTrue(any("рассуждение" in w for w in r.warnings))

    def test_auth_error_not_retried(self):
        s = FakeSession(FakeResponse(401, {"error": {"message": "bad key"}}))
        with self.assertRaises(AuthError):
            client(s).complete("x")
        self.assertEqual(len(s.calls), 1)

    def test_rate_limit_retried_then_ok(self):
        s = FakeSession(FakeResponse(429, {"error": "slow down"}, {"Retry-After": "1"}), ok())
        r = client(s).complete("x")
        self.assertEqual(r.attempts, 2)

    def test_rate_limit_gives_up(self):
        s = FakeSession(*[FakeResponse(429, {"error": "slow down"})] * 3)
        with self.assertRaises(RateLimitError):
            client(s, max_retries=2).complete("x")
        self.assertEqual(len(s.calls), 3)

    def test_bad_request(self):
        with self.assertRaises(BadRequestError):
            client(FakeSession(FakeResponse(400, {"error": {"message": "unknown model"}}))).complete("x")

    def test_connection_error(self):
        s = FakeSession(requests.ConnectionError("down"), requests.Timeout("slow"))
        with self.assertRaises(LLMConnectionError):
            client(s, max_retries=1).complete("x")

    def test_missing_key(self):
        with mock.patch.dict("os.environ", {"DEEPSEEK_API_KEY": ""}):
            with self.assertRaises(ConfigError):
                LLMClient("deepseek", log_path=None)

    def test_metadata_log(self):
        with tempfile.TemporaryDirectory() as d:
            log = Path(d) / "calls.jsonl"
            LLMClient("openai", api_key="k", session=FakeSession(ok()), log_path=log).complete("секрет")
            text = log.read_text(encoding="utf-8")
            self.assertIn('"total_tokens": 570', text)
            self.assertNotIn("секрет", text)   # в журнал пишется хеш промпта, а не текст


class CostTest(unittest.TestCase):
    def test_formula_and_free_models(self):
        prices = {"m": {"input": 0.001, "output": 0.003}}
        self.assertAlmostEqual(calc_cost(prices, "m", Usage(1000, 500, 1500)), 0.0025)
        self.assertEqual(calc_cost({}, "x/model:free", Usage(10, 10, 20)), 0.0)
        self.assertIsNone(calc_cost({}, "unknown", Usage(10, 10, 20)))


class AnthropicAdapterTest(unittest.TestCase):
    def test_messages_api_mapping(self):
        c = LLMClient("anthropic", api_key="sk-ant-test", log_path=None)
        msg = SimpleNamespace(id="msg_1", model="claude-opus-5-5", stop_reason="end_turn",
                              content=[SimpleNamespace(type="thinking", thinking=""),
                                       SimpleNamespace(type="text", text="Ответ Claude")],
                              usage=SimpleNamespace(input_tokens=100, output_tokens=50),
                              model_dump=lambda mode: {})
        create = mock.Mock(return_value=msg)
        c._anthropic = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(create=create)))
        r = c.complete("Вопрос", system="Роль", temperature=0.2, max_tokens=500)
        kwargs = create.call_args.kwargs
        self.assertEqual(kwargs["system"], "Роль")
        self.assertEqual(kwargs["messages"], [{"role": "user", "content": "Вопрос"}])
        self.assertNotIn("temperature", kwargs)
        self.assertEqual(kwargs["fallbacks"], "default")
        self.assertEqual((r.text, r.finish_reason, r.ignored_params), ("Ответ Claude", "end_turn", ["temperature"]))
        self.assertAlmostEqual(r.cost, (100 * 0.004 + 50 * 0.02) / 1000)


class ConversationTest(unittest.TestCase):
    def test_history_is_trimmed(self):
        conv = Conversation(LLMClient("mock", log_path=None), system="S", max_history=4)
        for i in range(5):
            conv.send(f"вопрос {i}")
        ctx = conv.context()
        self.assertEqual(ctx[0]["role"], "system")
        self.assertEqual(len(ctx), 5)            # system + 4 последних
        self.assertEqual(ctx[1]["role"], "user")


class PromptLibraryTest(unittest.TestCase):
    def setUp(self):
        self.lib = PromptLibrary()
        self.params = load_params(PARAMS)

    def test_list_and_load(self):
        ids = [t["id"] for t in self.lib.list_templates()]
        self.assertGreaterEqual(len(ids), 7)
        self.assertIn("doc_info", ids)
        self.assertEqual(self.lib.load("doc_info").model["temperature"], 0.3)

    def test_render(self):
        p = self.lib.render("doc_info", self.params, system="Ты технический писатель")
        self.assertEqual([m["role"] for m in p.messages], ["system", "user"])
        self.assertIn("Coherent", p.text)
        self.assertNotRegex(p.text, r"\{[A-Z_]+\}")
        self.assertEqual(p.model_params["max_tokens"], 1500)

    def test_validation(self):
        with self.assertRaises(PromptLibraryError):
            self.lib.render("doc_changelog", {**self.params, "VERSION": "1.0"})
        with self.assertRaises(PromptLibraryError):
            self.lib.render("doc_info", {k: v for k, v in self.params.items() if k != "GAME_NAME"})
        with self.assertRaises(PromptLibraryError):
            self.lib.load("doc_unknown")


class RunnerTest(unittest.TestCase):
    def test_run_saves_and_checks(self):
        answer = (DOCS / "about.md").read_text(encoding="utf-8")
        fake = LLMClient("openai", api_key="k", log_path=None, session=FakeSession(ok(answer)))
        with tempfile.TemporaryDirectory() as d:
            r = Runner(fake, output_dir=d).run("doc_info", load_params(PARAMS), max_tokens=900)
            self.assertTrue(r.passed, r.checks)
            self.assertEqual(fake.session.calls[0]["json"]["temperature"], 0.3)   # из шаблона
            self.assertEqual(fake.session.calls[0]["json"]["max_tokens"], 900)    # переопределено
            self.assertIn('"template": "doc_info"', r.output_path.read_text(encoding="utf-8"))
            self.assertRegex(r.output_path.name,
                             r"^doc_info_gpt-4o-mini_\d{4}-\d\d-\d\d_\d\d-\d\d-\d\d-\d{3}\.md$")

    def test_truncated_flag(self):
        fake = LLMClient("openai", api_key="k", log_path=None, session=FakeSession(ok("...", "length")))
        r = Runner(fake).run("doc_faq", load_params(PARAMS), save=False)
        self.assertTrue(r.truncated)
        self.assertFalse(r.passed)


if __name__ == "__main__":
    unittest.main()


class LibraryConsistencyTest(unittest.TestCase):
    """Runner оценивает ответ так же, как promptlib.py test в ЛР2."""

    def setUp(self):
        self.lib = PromptLibrary()
        spec = importlib.util.spec_from_file_location("promptlib", self.lib.path / "promptlib.py")
        self.promptlib = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.promptlib)
        self.runner = Runner(LLMClient("mock", log_path=None), self.lib)

    def test_same_verdict_as_lr2(self):
        rows = {row[0]: row[-1] for row in self.promptlib.run_tests(self.lib.path / "tests")}
        self.assertEqual(len(rows), len(self.lib.list_templates()))
        for test_path in sorted((self.lib.path / "tests").glob("test_*.yaml")):
            case = self.promptlib.load_yaml(test_path)["cases"][0]
            template_id = test_path.stem.removeprefix("test_")
            text = (test_path.parent / case["output_file"]).read_text(encoding="utf-8")
            with self.subTest(template_id):
                checks = self.runner.check(template_id, text)
                self.assertEqual("PASS" if checks["passed"] else "FAIL", rows[template_id], checks)

    def test_code_blocks_and_count(self):
        faq = (DOCS / "faq.md").read_text(encoding="utf-8")
        self.assertTrue(self.runner.check("doc_faq", faq)["blocks_ok"])
        extra = faq + "\n### Лишний вопрос?\nОтвет.\n"          # count {"### ": 8} нарушен
        self.assertFalse(self.runner.check("doc_faq", extra)["passed"])
        arch = (DOCS / "architecture.md").read_text(encoding="utf-8").replace("```mermaid", "```")
        self.assertFalse(self.runner.check("doc_architecture", arch)["blocks_ok"])

    def test_test_for_other_version_is_not_applied(self):
        with mock.patch.object(self.lib.load("doc_faq"), "version", "2.0.0"):
            checks = self.runner.check("doc_faq", "текст")
        self.assertFalse(checks["passed"])
        self.assertIn("версии 1.0.0", checks["error"])

    def test_report(self):
        answer = (DOCS / "about.md").read_text(encoding="utf-8")
        fake = LLMClient("openai", api_key="k", log_path=None, session=FakeSession(ok(answer)))
        with tempfile.TemporaryDirectory() as d:
            runner = Runner(fake, self.lib, output_dir=d)
            results = [runner.run("doc_info", load_params(PARAMS)), ("doc_faq", "RateLimitError: 429")]
            path = Path(d) / "RESULTS.md"
            run_template.write_report(path, runner, results, PARAMS)
            text = path.read_text(encoding="utf-8")
        self.assertIn("| doc_info | 1.0.0 | stop |", text)
        self.assertIn("| PASS |", text)
        self.assertIn("RateLimitError: 429 | | | | ERROR |", text)
        self.assertIn("Пройдено: 1 из 2", text)


class CollectAnswersTest(unittest.TestCase):
    def test_collect(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "doc_info_m_1.md").write_text('<!--\n{"template": "doc_info"}\n-->\n\n# Игра\n## Назначение\nТекст',
                                               encoding="utf-8")
            (d / "doc_faq_m_2.md").write_text("```python\n# не заголовок", encoding="utf-8")  # обрезан
            (d / "RESULTS.md").write_text("| таблица |", encoding="utf-8")
            out, files = collect_answers.collect(d)
            self.assertEqual([p.name for p in files], ["doc_faq_m_2.md", "doc_info_m_1.md"])
            text = out.read_text(encoding="utf-8")
            self.assertIn("# doc_info_m_1.md\n\n## Игра\n### Назначение", text)
            self.assertIn("```python\n# не заголовок\n```", text)   # блок закрыт, строка не сдвинута
            self.assertNotIn("template", text)                        # метаданные убраны
            self.assertNotIn("таблица", text)
            _, again = collect_answers.collect(d)                      # ALL_ANSWERS.md не попадает в сборку
            self.assertEqual(len(again), 2)
