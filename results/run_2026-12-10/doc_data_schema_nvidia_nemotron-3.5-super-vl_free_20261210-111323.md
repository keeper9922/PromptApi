<!--
{
  "template": "doc_data_schema",
  "template_version": "1.0.0",
  "provider": "openrouter",
  "model": "nvidia/nemotron-3.5-super-vl:free",
  "generation": {
    "temperature": 0.1,
    "max_tokens": 2500
  },
  "finish_reason": "stop",
  "usage": {
    "prompt_tokens": 628,
    "completion_tokens": 1058,
    "total_tokens": 1686,
    "reasoning_tokens": 0
  },
  "cost_usd": 0.0,
  "latency_s": 18.396,
  "request_id": "gen-1796890381-XnIGRWjJg7cD6v73vU6d",
  "checks": {
    "headings": "4/4",
    "coverage": "7/7",
    "hallucinations": [],
    "words": 313,
    "max_words": 1200,
    "passed": true
  }
}
-->

## Назначение файла
Файл уровня описывает статическую конфигурацию игрового поля: размер сетки, положение и параметры излучателя, список объектов (зеркала, сплиттеры, приёмники, стены) с их координатами, поворотами и флагом блокировки, а также эталонное число ходов для получения трёх звёзд. Используется дизайнером уровней для настройки и загрузки сценария.

## Поля

| Поле | Тип | Обязательное | Описание |
|------|-----|--------------|----------|
| id | string | Да | Уникальный идентификатор уровня, формат level_NN |
| title | string | Да | Название уровня |
| order | integer | Да | Порядковый номер уровня, от 1 |
| grid | object | Да | Размер поля в клетках: width, height (integer, 3–20) |
| emitter | object | Да | Излучатель: x, z (integer), direction (enum) |
| objects | array | Да | Список объектов на поле |
| par_moves | integer | Да | Эталонное число поворотов для трёх звёзд |

## JSON Schema
```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "$id": "https://example.com/schemas/level.schema.json",
  "title": "Level",
  "type": "object",
  "additionalProperties": false,
  "required": ["id", "title", "order", "grid", "emitter", "objects", "par_moves"],
  "properties": {
    "id": {
      "type": "string",
      "pattern": "^level_\\d{2}$"
    },
    "title": {
      "type": "string"
    },
    "order": {
      "type": "integer",
      "minimum": 1
    },
    "grid": {
      "type": "object",
      "additionalProperties": false,
      "required": ["width", "height"],
      "properties": {
        "width": {
          "type": "integer",
          "minimum": 3,
          "maximum": 20
        },
        "height": {
          "type": "integer",
          "minimum": 3,
          "maximum": 20
        }
      }
    },
    "emitter": {
      "type": "object",
      "additionalProperties": false,
      "required": ["x", "z", "direction"],
      "properties": {
        "x": {
          "type": "integer"
        },
        "z": {
          "type": "integer"
        },
        "direction": {
          "type": "string",
          "enum": ["north", "east", "south", "west"]
        }
      }
    },
    "objects": {
      "type": "array",
      "items": {
        "type": "object",
        "additionalProperties": false,
        "required": ["type", "x", "z", "angle", "locked"],
        "properties": {
          "type": {
            "type": "string",
            "enum": ["mirror", "splitter", "receiver", "wall"]
          },
          "x": {
            "type": "integer"
          },
          "z": {
            "type": "integer"
          },
          "angle": {
            "type": "integer",
            "minimum": 0,
            "maximum": 345,
            "multipleOf": 15
          },
          "locked": {
            "type": "boolean"
          }
        }
      }
    },
    "par_moves": {
      "type": "integer"
    }
  }
}
```

## Пример
```json
{
  "id": "level_03",
  "title": "Двойной поворот",
  "order": 3,
  "grid": {"width": 7, "height": 7},
  "emitter": {"x": 0, "z": 3, "direction": "east"},
  "objects": [
    {"type": "mirror", "x": 3, "z": 3, "angle": 45, "locked": false},
    {"type": "mirror", "x": 3, "z": 6, "angle": 0, "locked": false},
    {"type": "wall", "x": 5, "z": 3, "angle": 0, "locked": true},
    {"type": "receiver", "x": 6, "z": 6, "angle": 270, "locked": true}
  ],
  "par_moves": 4
}
```
