"""Проверка работоспособности llm_client: тестовый вызов API LLM.

    python check_client.py                         # провайдер из .env
    python check_client.py --provider mock
    python check_client.py --provider openrouter --model <id> --prompt "..."
"""
import argparse
import sys

from llm_client import LLMClient, LLMError

DEFAULT_PROMPT = ("В двух предложениях объясни закон отражения света "
                  "и как он используется в игре-головоломке с лазером.")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider")
    parser.add_argument("--model")
    parser.add_argument("--prompt", default=DEFAULT_PROMPT)
    parser.add_argument("--temperature", type=float, default=0.3)
    parser.add_argument("--max-tokens", type=int, default=300)
    args = parser.parse_args()

    try:
        client = LLMClient(provider=args.provider, model=args.model)
        print(f"Провайдер: {client.provider}, модель: {client.model}")
        r = client.complete(args.prompt, system="Ты преподаватель физики. Отвечай по-русски.",
                            temperature=args.temperature, max_tokens=args.max_tokens)
    except LLMError as e:
        print(f"Ошибка {type(e).__name__}: {e}", file=sys.stderr)
        return 1

    print("\n--- Ответ ---\n" + r.text.strip() + "\n")
    print("--- Метаданные ---")
    for key in ("provider", "model", "request_id", "finish_reason", "latency_s", "attempts"):
        print(f"{key:<15} {getattr(r, key)}")
    print(f"{'usage':<15} prompt={r.usage.prompt_tokens}, completion={r.usage.completion_tokens}, "
          f"total={r.usage.total_tokens}, reasoning={r.usage.reasoning_tokens}")
    print(f"{'cost, USD':<15} {r.cost if r.cost is not None else 'нет тарифа в providers.yaml'}")
    for w in r.warnings:
        print(f"{'warning':<15} {w}")
    if r.ignored_params:
        print(f"{'ignored':<15} {', '.join(r.ignored_params)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
