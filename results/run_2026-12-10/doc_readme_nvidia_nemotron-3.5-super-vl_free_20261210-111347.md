<!--
{
  "template": "doc_readme",
  "template_version": "1.0.0",
  "provider": "openrouter",
  "model": "nvidia/nemotron-3.5-super-vl:free",
  "generation": {
    "temperature": 0.3,
    "max_tokens": 1800
  },
  "finish_reason": "stop",
  "usage": {
    "prompt_tokens": 641,
    "completion_tokens": 659,
    "total_tokens": 1300,
    "reasoning_tokens": 0
  },
  "cost_usd": 0.0,
  "latency_s": 6.593,
  "request_id": "gen-1796890417-jmeRHLJuLfLxf6JrlytC",
  "checks": {
    "headings": "6/6",
    "coverage": "5/5",
    "hallucinations": [],
    "words": 202,
    "max_words": 500,
    "passed": true
  }
}
-->

# Лазерный лабиринт

Логическая 3D-игра-головоломка на Unity, в которой игрок поворачивает зеркала и делители, чтобы направить лазерный луч во все приёмники уровня.

## Требования

- Windows 10/11 x64, 8 ГБ ОЗУ, видеокарта с поддержкой DirectX 11
- Unity Hub 3.x
- Unity 6000.0.32f1 с модулем Windows Build Support (IL2CPP)
- Git 2.40 или новее

## Быстрый старт

1. Клонируйте репозиторий:

```bash
git clone https://github.com/<owner>/laser-maze.git
```

2. Откройте папку `laser-maze` в Unity Hub (Unity 6000.0.32f1).
3. Откройте сцену `Assets/Scenes/Boot.unity` и нажмите Play.

## Структура репозитория

```text
laser-maze/
├── Assets/
│   ├── Scenes/
│   │   ├── Boot.unity
│   │   ├── MainMenu.unity
│   │   └── Game.unity
│   ├── Scripts/
│   │   ├── Beam/
│   │   │   ├── LaserEmitter.cs
│   │   │   ├── BeamTracer.cs
│   │   │   ├── BeamRenderer.cs
│   │   │   └── IBeamInteractable.cs
│   │   ├── Objects/
│   │   │   ├── Mirror.cs
│   │   │   ├── BeamSplitter.cs
│   │   │   └── Receiver.cs
│   │   ├── Core/
│   │   │   ├── GameBootstrap.cs
│   │   │   ├── LevelLoader.cs
│   │   │   ├── LevelData.cs
│   │   │   ├── LevelGoal.cs
│   │   │   ├── SaveService.cs
│   │   │   └── UndoStack.cs
│   │   └── UI/
│   │       ├── UIManager.cs
│   │       └── MirrorSelector.cs
│   ├── Prefabs/
│   └── StreamingAssets/
│       └── Levels/
├── docs/
│   ├── about.md
│   ├── install.md
│   ├── architecture.md
│   ├── level_format.md
│   ├── guide.md
│   └── faq.md
├── CHANGELOG.md
└── LICENSE
```

## Документация

- [docs/about.md](docs/about.md)
- [docs/install.md](docs/install.md)
- [docs/architecture.md](docs/architecture.md)
- [docs/level_format.md](docs/level_format.md)
- [docs/guide.md](docs/guide.md)
- [docs/faq.md](docs/faq.md)
- [CHANGELOG.md](CHANGELOG.md)

## Лицензия

MIT
