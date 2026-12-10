<!--
{
  "template": "doc_architecture",
  "template_version": "1.0.0",
  "provider": "openrouter",
  "model": "nvidia/nemotron-3.5-super-vl:free",
  "generation": {
    "temperature": 0.2,
    "max_tokens": 2500
  },
  "finish_reason": "stop",
  "usage": {
    "prompt_tokens": 852,
    "completion_tokens": 1184,
    "total_tokens": 2036,
    "reasoning_tokens": 0
  },
  "cost_usd": 0.0,
  "latency_s": 15.182,
  "request_id": "gen-1796890366-d2mR4H33C0AOQU32vF1y",
  "checks": {
    "headings": "4/4",
    "coverage": "8/8",
    "hallucinations": [
      "сервер"
    ],
    "words": 438,
    "max_words": 900,
    "passed": false
  }
}
-->

## Общая схема

```mermaid
flowchart TD
    Boot[Boot]
    MainMenu[MainMenu]
    Game[Game]
    GameBootstrap[GameBootstrap]
    LevelLoader[LevelLoader]
    LevelData[LevelData]
    LaserEmitter[LaserEmitter]
    BeamTracer[BeamTracer]
    IBeamInteractable[IBeamInteractable]
    Mirror[Mirror]
    BeamSplitter[BeamSplitter]
    Receiver[Receiver]
    BeamRenderer[BeamRenderer]
    MirrorSelector[MirrorSelector]
    UndoStack[UndoStack]
    LevelGoal[LevelGoal]
    SaveService[SaveService]
    UIManager[UIManager]
    LevelsJSON[Assets/StreamingAssets/Levels/*.json]
    SaveJSON[save.json]

    Boot --> GameBootstrap
    GameBootstrap --> SaveService
    MainMenu --> LevelLoader
    Game --> LevelLoader
    LevelLoader --> LevelData
    LevelLoader --> LevelsJSON
    LevelLoader --> LaserEmitter
    LevelLoader --> Mirror
    LevelLoader --> BeamSplitter
    LevelLoader --> Receiver
    LaserEmitter --> BeamTracer
    BeamTracer --> IBeamInteractable
    Mirror --> IBeamInteractable
    BeamSplitter --> IBeamInteractable
    Receiver --> IBeamInteractable
    BeamRenderer --> LaserEmitter
    MirrorSelector --> Mirror
    MirrorSelector --> UndoStack
    LevelGoal --> Receiver
    UIManager --> LevelGoal
    UIManager --> SaveService
    SaveService --> SaveJSON
```

## Модули

| Модуль | Назначение | Зависит от |
|--------|------------|------------|
| GameBootstrap | инициализация сервисов при старте | SaveService |
| LevelLoader | чтение JSON уровня и создание объектов из префабов | LevelData |
| LevelData | сериализуемая модель уровня | — |
| LaserEmitter | испускает луч и строит его путь | BeamTracer |
| BeamTracer | трассировка луча через Physics.Raycast и Vector3.Reflect с ограничением числа отражений | IBeamInteractable |
| IBeamInteractable | интерфейс объектов, реагирующих на луч | — |
| Mirror | плоское зеркало, реализует IBeamInteractable | — |
| BeamSplitter | делитель луча, реализует IBeamInteractable | — |
| Receiver | приёмник, сообщает об освещении; реализует IBeamInteractable | — |
| BeamRenderer | отрисовка пути луча через LineRenderer | LaserEmitter |
| MirrorSelector | выбор зеркала мышью и поворот клавишами | Mirror, UndoStack |
| UndoStack | история поворотов для Ctrl+Z | — |
| LevelGoal | проверяет, что освещены все приёмники | Receiver |
| SaveService | чтение и запись save.json | — |
| UIManager | меню, пауза, экран победы | LevelGoal, SaveService |

## Поток данных

1. Boot запускает GameBootstrap, который инициализирует SaveService и загружает save.json.
2. Игрок переходит в MainMenu и выбирает уровень.
3. LevelLoader читает соответствующий JSON-файл из Assets/StreamingAssets/Levels/, десериализует его в LevelData и создаёт объекты уровня (LaserEmitter, Mirror, BeamSplitter, Receiver) из префабов.
4. LaserEmitter вызывает BeamTracer для расчёта пути луча с ограничением до 32 отражений.
5. BeamTracer использует Physics.Raycast и Vector3.Reflect, взаимодействуя с объектами через IBeamInteractable.
6. BeamRenderer отрисовывает итоговый путь луча через LineRenderer на основе данных от LaserEmitter.
7. Игрок через MirrorSelector выбирает зеркало и поворачивает его мышью или клавишами с шагом 15 градусов вокруг вертикальной оси; действие записывается в UndoStack.
8. После каждого поворота зеркала луч пересчитывается повторно (не каждый кадр).
9. Receiver фиксирует освещение и передаёт состояние в LevelGoal.
10. LevelGoal проверяет, что все приёмники освещены, и сообщает об этом UIManager.
11. UIManager отображает экран победы и через SaveService сохраняет прогресс в save.json.

## Ограничения и принятые решения

- Одна сцена Game для всех уровней; уровень строится из JSON во время выполнения.
- Луч пересчитывается только после поворота зеркала, а не каждый кадр.
- Не более 32 отражений на один луч, чтобы исключить зацикливание.
- Все объекты, реагирующие на луч, реализуют IBeamInteractable.
- Зеркала поворачиваются только вокруг вертикальной оси с шагом 15 градусов.
- Серверов и баз данных нет; прогресс хранится локально в save.json.
- [нет данных] — дополнительные сведения о префабах, структуре JSON, аудио, визуальных эффектах и иных ресурсах не предоставлены.
