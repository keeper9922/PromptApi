# PromptApi — автоматизация работы с API LLM (ЛР3)

Скрипты на Python для вызова API больших языковых моделей и запуска
шаблонов из библиотеки промптов, разработанной в ЛР2
([PromptLibraryGen](https://github.com/keeper9922/PromptLibraryGen), подключена
подмодулем `prompt_library/`).

## Структура

```text
PromptApi/
├── llm_client.py       # унифицированный клиент LLM (п. 3)
├── check_client.py     # проверка клиента: тестовый вызов API
├── providers.yaml      # статическая часть: эндпоинты, ключи, модели, цены
├── prompt_library.py   # список шаблонов, загрузка по ID, рендеринг (п. 4)
├── runner.py           # запуск шаблонов через API, сохранение и проверка ответа
├── run_template.py     # тестовый запуск шаблонов библиотеки
├── prompt_library/     # подмодуль: библиотека промптов из ЛР2
├── tests/test_api.py   # юнит-тесты без сети
├── results/            # результаты реальных запусков: таблицы, ответы, журнал
├── requirements.txt
├── .env.example        # образец .env (сам .env в git не попадает)
├── outputs/            # ответы моделей (создаётся при запуске, в git не попадает)
└── logs/calls.jsonl    # журнал метаданных вызовов (в git не попадает)
```

## Установка

```bash
git clone --recurse-submodules https://github.com/keeper9922/PromptApi.git
cd PromptApi
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env      # затем вписать ключ выбранного провайдера
```

Если репозиторий склонирован без `--recurse-submodules`:
`git submodule update --init`.

В `.env` задаются `LLM_PROVIDER` (`openai`, `deepseek`, `openrouter`, `groq`,
`anthropic` или `mock`), при необходимости `LLM_MODEL` и ключ провайдера
(`OPENROUTER_API_KEY`, `DEEPSEEK_API_KEY` и т. д.). Провайдер `mock`
работает без сети и ключа.

## llm_client.py

`LLMClient` даёт один интерфейс для разных провайдеров:

| Формат API | Провайдеры | Как вызывается |
|---|---|---|
| Chat Completions | OpenAI, DeepSeek, OpenRouter, Groq | `POST {base_url}/chat/completions`, `Authorization: Bearer <KEY>` |
| Messages API | Anthropic | официальный SDK `anthropic` |
| — | mock | локальная заглушка |

```python
from llm_client import LLMClient, Conversation

client = LLMClient()                                   # из .env
r = client.complete("Что такое закон отражения?", system="Ты физик",
                    temperature=0.3, max_tokens=300)
print(r.text, r.finish_reason, r.usage.total_tokens, r.cost, r.latency_s)

chat = Conversation(client, system="Ты физик", max_history=10)
chat.send("Что такое угол падения?")
chat.send("А угол отражения?")            # история передаётся в messages
```

- **Аутентификация.** Ключ берётся из переменной окружения, имя которой указано
  в `providers.yaml` (`key_env`). Без ключа клиент выдаёт `ConfigError`.
- **Формирование запроса.** `model`, `messages`, `temperature`, `max_tokens`,
  `top_p` и дополнительные поля. Для Anthropic системный промпт передаётся
  отдельным полем `system`. Текущие модели Claude не принимают `temperature` и
  `top_p` (запрос с ними вернёт 400), поэтому клиент их не отправляет и пишет в
  `ignored_params`. Для Claude также включён серверный резерв (`fallbacks`):
  если модель отказывается отвечать, запрос автоматически повторяется на
  резервной модели.
- **Обработка ошибок.** HTTP-коды переводятся в исключения: `AuthError`
  (401/403), `BadRequestError` (400/404/422), `RateLimitError` (429),
  `ProviderError` (5xx), `LLMConnectionError` (сеть, таймаут). При 429, 5xx и
  ошибках сети запрос повторяется с экспоненциальной задержкой и учётом
  `Retry-After`.
- **Ответ.** `LLMResponse`: `text`, `provider`, `model`, `finish_reason`,
  `usage` (prompt/completion/total/reasoning), `cost`, `latency_s`,
  `request_id`, `attempts`, `warnings` (обрезанный или пустой ответ), `raw`.
  Рассуждающие модели могут потратить весь `max_tokens` на скрытое
  рассуждение и вернуть пустой текст. Для OpenRouter рассуждение
  отключается через `extra_body` в `providers.yaml`.
- **Стоимость.** `cost = (input_tokens × price_input + output_tokens × price_output) / 1000`,
  тарифы за 1000 токенов берутся из `providers.yaml`. Если тарифа для модели
  нет, `cost = None`, а модели OpenRouter с суффиксом `:free` считаются
  бесплатными.
- **Журнал.** Каждый вызов, включая неудачные, записывается в
  `logs/calls.jsonl`: время, провайдер, модель, параметры, токены, стоимость,
  задержка, `finish_reason`, ошибка. Текст промпта в журнал не пишется —
  только его длина и SHA-256.
- **Контекст.** `Conversation` хранит историю и отправляет только последние
  `max_history` сообщений, чтобы экономить input-токены.

Проверка:

```bash
python check_client.py --provider mock
python check_client.py                       # провайдер из .env
python check_client.py --provider openrouter --model <id> --prompt "..."
```

## prompt_library.py и runner.py

```python
from prompt_library import PromptLibrary, load_params
from runner import Runner

lib = PromptLibrary()                     # prompt_library/registry.yaml
lib.list_templates()                      # id, version, path, description
tpl = lib.load("doc_info")                # шаблон по ID (версия сверяется с манифестом)
prompt = lib.render("doc_info", load_params("params.yaml"))
prompt.messages, prompt.model_params      # готово для client.chat(...)

result = Runner().run("doc_info", load_params("params.yaml"), max_tokens=1200)
result.response.text, result.checks, result.output_path
```

`PromptLibrary.render` проверяет параметры (обязательность, тип, `options`,
`format`, `constraints`) и подставляет их в плейсхолдеры `{VARIABLE_NAME}`.
`Runner` берёт `temperature` и `max_tokens` из раздела `model` шаблона
(их можно переопределить), вызывает API, сохраняет ответ с метаданными в
`outputs/` и проверяет его по тестовому сценарию библиотеки
`tests/test_<id>.yaml`: заголовки, полнота, галлюцинации, объём. Если ответ
обрезан по `max_tokens`, это отмечается отдельно.

Тестовый запуск шаблонов из ЛР2:

```bash
python run_template.py --list
python run_template.py doc_info --dry-run               # промпт без вызова API
python run_template.py doc_info doc_faq                 # провайдер из .env
python run_template.py --all --provider mock
```

Параметры проекта по умолчанию берутся из
`prompt_library/examples/example_laser_maze/params.yaml` (`--params` задаёт другой файл).

## Результаты реальных запусков

Проверочный вызов и запуск всех 9 шаблонов через OpenRouter (бесплатная
модель `nvidia/nemotron-3.5-super-vl:free`) описаны в
[results/README.md](results/README.md): 6 из 9 ответов прошли автоматическую
проверку, разбор провалов там же.

## Тесты

```bash
python -m unittest -v
```

Тесты работают без сети и ключей: HTTP-сессия и SDK подменяются заглушками.
Проверяются формирование запроса, разбор ответа, стоимость, повторы при 429,
ошибки 400/401 и ошибки сети, журнал, адаптер Anthropic, обрезка истории,
загрузка и рендеринг шаблонов, а также `Runner`.

## Контрольные вопросы

**1. Почему API-ключи нельзя хранить в исходном коде и какие практики безопасного хранения существуют?**
Код попадает в репозиторий, его историю, форки и сборки, поэтому ключ
становится доступен всем, у кого есть доступ к коду. Даже после удаления
ключ остаётся в истории git. Утёкший ключ позволяет тратить деньги владельца
и обходить его лимиты. Практики: переменные окружения; локальный `.env`,
исключённый через `.gitignore` (в репозитории хранится только `.env.example`
без значений); менеджеры секретов в рабочем окружении (Vault, AWS Secrets
Manager, секреты CI); отдельные ключи на проект с минимальными правами и
лимитами; регулярная ротация и немедленный отзыв скомпрометированного ключа.
В проекте ключ читается из `.env`, а журнал не содержит ни ключа, ни текста
промптов.

**2. Как рассчитать стоимость вызова API и какие стратегии оптимизации затрат применяются?**
`cost = (input_tokens × price_input + output_tokens × price_output) / 1000`,
где цены указаны за 1000 токенов, а число токенов берётся из `usage`
ответа. Выходные токены дороже входных в 2–4 раза. Стратегии: сокращать
промпты и убирать дублирующиеся инструкции, кэшировать повторяющийся
префикс промпта; передавать только последние N сообщений диалога
(`Conversation.max_history`); выбирать модель по сложности задачи;
ограничивать `max_tokens` (в шаблонах ЛР2 он задан для каждого типа
документа); учитывать, что русский текст разбивается на больше токенов,
чем английский.

**3. Разница между Chat Completions API и обычным Completion API?**
Completion API принимает одну строку `prompt` и продолжает её — модель
дописывает текст. Chat Completions API принимает массив сообщений `messages`
с ролями `system`, `user`, `assistant`: системные инструкции отделены от
пользовательского ввода, диалог передаётся структурно, а ответ приходит как
сообщение `assistant` с `finish_reason`. Состояние между запросами не
хранится, поэтому историю диалога клиент передаёт сам. Completion API у
большинства провайдеров устарел. Anthropic использует аналогичный по смыслу
Messages API, но системный промпт передаётся отдельным полем `system`.

**4. Как параметры temperature и top_p влияют на качество генерации?**
`temperature` масштабирует распределение вероятностей токенов. Низкие
значения (0–0,3) делают ответ детерминированным и точным, что подходит для
документации, кода и извлечения данных. Высокие (0,8 и выше) делают ответ
разнообразнее, но повышают риск ошибок и галлюцинаций. `top_p` (ядерная
выборка) оставляет только наиболее вероятные токены, суммарная вероятность
которых не превышает `p`: при малом `top_p` словарь сужается. Обычно меняют
один из двух параметров. В библиотеке ЛР2 у шаблонов changelog и JSON Schema
`temperature` 0,1, у руководства и FAQ — 0,4. У новых моделей Claude эти
параметры не настраиваются, степень рассуждения регулируется параметром
`effort`.

**5. Зачем необходимо логировать метаданные вызовов API?**
Журнал позволяет: контролировать расходы (токены и стоимость по моделям и
шаблонам); находить проблемы (`finish_reason = length` означает обрезанный
ответ, 429 — нехватку лимитов, рост задержки — перегрузку провайдера);
воспроизводить и сравнивать результаты (модель, параметры, версия шаблона,
хеш промпта) при регрессионном и A/B-тестировании промптов; проводить аудит
использования. Здесь метаданные пишутся в `logs/calls.jsonl` и в заголовок
каждого файла из `outputs/`.
