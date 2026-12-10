"""Тестовый запуск шаблонов из библиотеки промптов (ЛР2) через API LLM.

    python run_template.py --list
    python run_template.py doc_info
    python run_template.py doc_info doc_faq --provider openrouter --model <id>
    python run_template.py --all --provider mock
    python run_template.py doc_info --dry-run          # только показать промпт
"""
import argparse
import sys

from llm_client import LLMClient, LLMError
from prompt_library import PromptLibrary, PromptLibraryError, load_params
from runner import Runner

DEFAULT_PARAMS = "prompt_library/examples/example_laser_maze/params.yaml"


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

        runner = Runner(LLMClient(provider=args.provider, model=args.model), library)
        print(f"Провайдер: {runner.client.provider}, модель: {runner.client.model}\n")
        print(f"{'шаблон':<18} {'finish':<10} {'in':>6} {'out':>6} {'cost $':>10} {'сек':>6}  проверка")
        total_cost, ok = 0.0, 0
        for template_id in ids:
            r = runner.run(template_id, params, temperature=args.temperature,
                           max_tokens=args.max_tokens, top_p=args.top_p)
            resp, c = r.response, r.checks
            total_cost += resp.cost or 0
            ok += r.passed
            check = (f"{'PASS' if r.passed else 'FAIL'} заголовки {c['headings']}, полнота {c['coverage']}, "
                     f"галлюцинации {len(c['hallucinations'])}" if c else "нет сценария")
            cost = f"{resp.cost:.6f}" if resp.cost is not None else "—"
            print(f"{template_id:<18} {str(resp.finish_reason):<10} {resp.usage.prompt_tokens:>6} "
                  f"{resp.usage.completion_tokens:>6} {cost:>10} {resp.latency_s:>6}  {check}")
            if r.truncated:
                print(f"{'':<18} ответ обрезан по max_tokens — увеличьте --max-tokens")
            if c.get("hallucinations"):
                print(f"{'':<18} лишнее: {', '.join(c['hallucinations'])}")
        print(f"\nИтого: {len(ids)} запусков, проверку прошли {ok}, стоимость {total_cost:.6f} $")
        print(f"Ответы: {runner.output_dir}, журнал: {runner.client.log_path}")
    except (LLMError, PromptLibraryError) as e:
        print(f"Ошибка {type(e).__name__}: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
