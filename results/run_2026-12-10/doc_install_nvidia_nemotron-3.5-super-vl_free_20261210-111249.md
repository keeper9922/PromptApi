<!--
{
  "template": "doc_install",
  "template_version": "1.0.0",
  "provider": "openrouter",
  "model": "nvidia/nemotron-3.5-super-vl:free",
  "generation": {
    "temperature": 0.2,
    "max_tokens": 1800
  },
  "finish_reason": "stop",
  "usage": {
    "prompt_tokens": 620,
    "completion_tokens": 385,
    "total_tokens": 1005,
    "reasoning_tokens": 0
  },
  "cost_usd": 0.0,
  "latency_s": 11.708,
  "request_id": "gen-1796890354-BYlKLdWKMfWjkvf0PAg2",
  "checks": {
    "headings": "5/5",
    "coverage": "7/7",
    "hallucinations": [],
    "words": 163,
    "max_words": 600,
    "passed": true
  }
}
-->

## Системные требования

- ОС: Windows 10/11 x64
- ОЗУ: 8 ГБ
- Видеокарта: с поддержкой DirectX 11
- Unity Hub 3.x
- Unity 6000.0.32f1 с модулем Windows Build Support (IL2CPP)
- Git 2.40 или новее

## Получение проекта

1. Установить Unity Hub и через него Unity 6000.0.32f1 с модулем Windows Build Support (IL2CPP)
2. Клонировать репозиторий: `git clone https://github.com/<owner>/laser-maze.git`

## Запуск в редакторе

1. В Unity Hub нажать Add → Add project from disk и выбрать папку laser-maze
2. Открыть проект и дождаться импорта ассетов и пакетов
3. Открыть сцену `Assets/Scenes/Boot.unity`
4. Нажать Play

## Сборка

- Build Profile — Windows, архитектура x86_64
- Scripting Backend — IL2CPP
- Scenes In Build — Boot, MainMenu, Game
- Разрешение по умолчанию — 1920x1080, Fullscreen Window

Результат сборки: `Builds/Windows/LaserMaze.exe`

## Типичные проблемы

- Розовые материалы после открытия — в Project Settings → Graphics не назначен URP Asset; назначить `Assets/Settings/URP-Default.asset`
- Ошибки Input System при первом запуске — согласиться на перезапуск редактора с новым бэкендом ввода
