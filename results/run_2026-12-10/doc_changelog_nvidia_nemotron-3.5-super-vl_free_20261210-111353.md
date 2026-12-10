<!--
{
  "template": "doc_changelog",
  "template_version": "1.0.0",
  "provider": "openrouter",
  "model": "nvidia/nemotron-3.5-super-vl:free",
  "generation": {
    "temperature": 0.1,
    "max_tokens": 2000
  },
  "finish_reason": "stop",
  "usage": {
    "prompt_tokens": 448,
    "completion_tokens": 176,
    "total_tokens": 624,
    "reasoning_tokens": 0
  },
  "cost_usd": 0.0,
  "latency_s": 2.07,
  "request_id": "gen-1796890427-ciiqWKUKJZ3Wx9CgEsTX",
  "checks": {
    "headings": "5/5",
    "coverage": "4/4",
    "hallucinations": [],
    "words": 65,
    "max_words": 400,
    "passed": true
  }
}
-->

# Журнал изменений

## [0.1.0] - 2026-12-10

### Добавлено
- Сохранение прогресса в save.json
- Звёзды за количество ходов на экране победы
- Отмена последнего поворота через Ctrl+Z
- Разделитель луча
- Экран выбора уровней
- Загрузка уровней из JSON в StreamingAssets
- Поворотные плоские зеркала (Q/E, 15 градусов)
- Лазерный излучатель и трассировка луча

### Изменено
- Пересчёт луча только после поворота

### Исправлено
- Луч проходил сквозь край зеркала под 45 градусами
