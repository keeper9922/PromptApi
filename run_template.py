"""Тестовый запуск шаблонов из библиотеки промптов (ЛР2) через API LLM.

    python run_template.py --list
    python run_template.py doc_info
    python run_template.py doc_info doc_faq --provider openrouter --model <id>
    python run_template.py --all --provider mock
    python run_template.py --all --provider openrouter

Каждый прогон сохраняется в results/run_<дата>_<время>-<мс>/: ответы,
таблица RESULTS.md и журнал вызовов calls.jsonl этого прогона.
    python run_template.py doc_info --dry-run          # только показать промпт
"""
import argparse
import sys
from datetime import datetime
from pathlib import Path

from llm_client import LLMClient, LLMError
from prompt_library import PromptLibrary, PromptLibraryError, load_params
from runner import ROOT, Runner, timestamp

DEFAULT_PARAMS = "prompt_library/examples/example_coherent/params.yaml"


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("templates", nargs="*", help="ID шаблонов")
    parser.add_argument("--params", default=DEFAULT_PARAMS, help="YAML с параметрами проекта")
    parser.add_argument("--all", action="store_true", help="запустить все шаблоны библиотеки")
    parser.add_argument("--list", action="store_true", help="список шаблонов")
    parser.add_argument("--dry-run", action="store_true", help="показать промпт без вызова API")
    parser.add_argument("--provider")
    parser.add_argument("--model")
    parser.add_argument("--temperature", type=float)
    parser.add_argument("--max-tokens", type=int)
    parser.add_argument("--top-p", type=float)
    parser.add_argument("--results-dir", default=str(ROOT / "results"),
                        help="куда складывать папки прогонов (по умолчанию results/)")
    parser.add_argument("--report", help="дополнительно сохранить таблицу в этот файл")
    args = parser.parse_args()

    try:
        library = PromptLibrary()
        if args.list:
            print(f"{library.info['name']} {library.info['version']} — {library.info['author']}")
            for t in library.list_templates():
                print(f"  {t['id']:<20} {t['version']:<7} {t['description']}")
            return 0
        ids = [t["id"] for t in library.list_templates()] if args.all else args.templates
        if not ids:
            parser.error("укажите ID шаблона, --all или --list")
        params = load_params(args.params)

        if args.dry_run:
            for template_id in ids:
                prompt = library.render(template_id, params)
                print(f"===== {template_id} {prompt.template_version} {prompt.model_params}\n{prompt.text}\n")
            return 0

        run_dir = Path(args.results_dir) / f"run_{timestamp()}"
        runner = Runner(LLMClient(provider=args.provider, model=args.model), library, output_dir=run_dir)
        log = runner.client.log_path
        log_start = log.stat().st_size if log and log.is_file() else 0
        print(f"Провайдер: {runner.client.provider}, модель: {runner.client.model}")
        print(f"Папка прогона: {run_dir}\n")
        print(f"{'шаблон':<18} {'finish':<10} {'in':>6} {'out':>6} {'cost $':>10} {'сек':>6}  проверка")
        total_cost, ok, rows = 0.0, 0, []
        for template_id in ids:
            try:
                r = runner.run(template_id, params, temperature=args.temperature,
                               max_tokens=args.max_tokens, top_p=args.top_p)
            except LLMError as e:          # один сбой не останавливает прогон
                print(f"{template_id:<18} ошибка {type(e).__name__}: {e}")
                rows.append((template_id, f"{type(e).__name__}: {e}"))
                continue
            resp, c = r.response, r.checks
            total_cost += resp.cost or 0
            ok += r.passed
            cost = f"{resp.cost:.6f}" if resp.cost is not None else "—"
            print(f"{template_id:<18} {str(resp.finish_reason):<10} {resp.usage.prompt_tokens:>6} "
                  f"{resp.usage.completion_tokens:>6} {cost:>10} {resp.latency_s:>6}  {describe(r)}")
            for w in resp.warnings:
                print(f"{'':<18} внимание: {w}")
            if c.get("hallucinations"):
                print(f"{'':<18} лишнее: {', '.join(c['hallucinations'])}")
            rows.append(r)
        for report in [run_dir / "RESULTS.md", *([args.report] if args.report else [])]:
            write_report(report, runner, rows, args.params)
        if log and log.is_file():            # записи журнала только этого прогона
            with open(log, "rb") as f:
                f.seek(log_start)
                (run_dir / "calls.jsonl").write_bytes(f.read())
        print(f"Таблица: {run_dir / 'RESULTS.md'}")
        if len(rows) > len([r for r in rows if not isinstance(r, tuple)]):
            print("Есть ошибки API: повторите эти шаблоны отдельно")
        print(f"\nИтого: {len(ids)} запусков, проверку прошли {ok}, стоимость {total_cost:.6f} $")
        print(f"Ответы: {run_dir}, общий журнал: {log}")
    except (LLMError, PromptLibraryError) as e:
        print(f"Ошибка {type(e).__name__}: {e}", file=sys.stderr)
        return 1
    return 0


def describe(r):
    c = r.checks
    if not c:
        return "нет сценария"
    if "error" in c:
        return f"FAIL {c['error']}"
    blocks = "" if c["blocks_ok"] else ", блоки ✗"
    return (f"{'PASS' if r.passed else 'FAIL'} заголовки {c['headings']}{blocks}, полнота {c['coverage']}, "
            f"галлюцинации {len(c['hallucinations'])}, слов {c['words']}/{c['max_words']}")


def write_report(path, runner, results, params_path):
    """Таблица в формате tests/RESULTS.md из ЛР2 плюс метаданные вызова API."""
    lib = runner.library.info
    lines = [
        f"# Прогон шаблонов через API ({datetime.now():%Y-%m-%d %H:%M})", "",
        f"Библиотека: {lib['name']} {lib['version']}. Параметры: `{params_path}`.",
        f"Провайдер: {runner.client.provider}, модель: {runner.client.model}.", "",
        "| Шаблон | Версия | finish | in | out | Стоимость, $ | Время, с | Заголовки | Полнота "
        "| Галлюцинации | Объём, слов | Итог |",
        "|" + "---|" * 12,
    ]
    for r in results:
        if isinstance(r, tuple):
            lines.append(f"| {r[0]} | | | | | | | {r[1]} | | | | ERROR |")
            continue
        resp, c = r.response, r.checks
        cost = f"{resp.cost:.6f}" if resp.cost is not None else "—"
        if c and "error" not in c:
            metrics = [c["headings"] + ("" if c["blocks_ok"] else ", блоки ✗"), c["coverage"],
                       ", ".join(c["hallucinations"]) or "0", f"{c['words']}/{c['max_words']}"]
        else:
            metrics = [c.get("error", "нет сценария") if c else "нет сценария", "", "", ""]
        verdict = ("PASS" if r.passed else "FAIL") + (" (обрезан)" if r.truncated else "")
        lines.append("| " + " | ".join(str(x) for x in [
            r.template_id, r.template_version, resp.finish_reason, resp.usage.prompt_tokens,
            resp.usage.completion_tokens, cost, resp.latency_s, *metrics, verdict]) + " |")
    done = [r for r in results if not isinstance(r, tuple)]
    total = sum(r.response.cost or 0 for r in done)
    lines += ["", f"Пройдено: {sum(r.passed for r in done)} из {len(results)}, "
                  f"стоимость {total:.6f} $. Ответы: `{Path(runner.output_dir).name}/`."]
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    sys.exit(main())
