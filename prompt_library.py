"""Загрузка и управление библиотекой шаблонов промптов (формат ЛР2).

Библиотека — каталог с манифестом registry.yaml и шаблонами templates/*.yaml.
Модуль получает список шаблонов, загружает шаблон по ID и рендерит его:
подставляет параметры в плейсхолдеры {VARIABLE_NAME} с проверкой типов
и ограничений и возвращает готовые сообщения для Chat Completions API.

Пример:
    lib = PromptLibrary()
    lib.list_templates()
    prompt = lib.render("doc_info", load_params("params.yaml"))
    prompt.messages, prompt.model_params
"""
from __future__ import annotations

import importlib.util
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")

PLACEHOLDER = re.compile(r"\{([A-Z][A-Z0-9_]*)\}")


class PromptLibraryError(Exception):
    """Ошибка библиотеки, шаблона или параметров."""


@dataclass
class PromptTemplate:
    id: str
    version: str
    description: str
    params: list[dict]
    role: str
    content: str
    model: dict = field(default_factory=dict)   # рекомендуемые temperature, max_tokens
    tags: list[str] = field(default_factory=list)
    path: Path | None = None

    @property
    def placeholders(self):
        return sorted(set(PLACEHOLDER.findall(self.content)))


@dataclass
class RenderedPrompt:
    template_id: str
    template_version: str
    messages: list[dict]
    model_params: dict
    values: dict

    @property
    def text(self):
        return "\n\n".join(m["content"] for m in self.messages)


def load_yaml(path):
    try:
        with open(path, encoding="utf-8") as f:
            return yaml.safe_load(f)
    except (OSError, yaml.YAMLError) as e:
        raise PromptLibraryError(f"Не удалось прочитать {path}: {e}") from e


def load_params(path):
    """Загружает YAML-файл параметров проекта."""
    data = load_yaml(path)
    if not isinstance(data, dict):
        raise PromptLibraryError(f"{path}: ожидается словарь параметров")
    return data


class PromptLibrary:
    def __init__(self, path=None):
        self.path = Path(path or os.getenv("PROMPT_LIBRARY_PATH") or ROOT / "prompt_library")
        if not self.path.is_absolute():
            self.path = ROOT / self.path
        registry_path = self.path / "registry.yaml"
        if not registry_path.is_file():
            raise PromptLibraryError(
                f"Не найден {registry_path}. Выполните: git submodule update --init")
        self.registry = load_yaml(registry_path)
        self._cache: dict[str, PromptTemplate] = {}

    @property
    def info(self):
        return self.registry["library"]

    def list_templates(self):
        """Список всех шаблонов из манифеста: id, version, path, description."""
        return list(self.registry["templates"])

    def load(self, template_id):
        """Загружает шаблон по ID и сверяет его версию с манифестом."""
        if template_id in self._cache:
            return self._cache[template_id]
        entry = next((t for t in self.registry["templates"] if t["id"] == template_id), None)
        if entry is None:
            ids = ", ".join(t["id"] for t in self.registry["templates"])
            raise PromptLibraryError(f"Шаблон {template_id!r} не найден. Доступны: {ids}")
        data = load_yaml(self.path / entry["path"])
        if str(data["version"]) != str(entry["version"]):
            raise PromptLibraryError(f"{template_id}: версия в манифесте {entry['version']}, "
                                     f"в шаблоне {data['version']}")
        template = PromptTemplate(
            id=data["id"], version=str(data["version"]), description=data.get("description", ""),
            params=data.get("params", []), role=data["template"].get("role", "user"),
            content=data["template"]["content"], model=data.get("model", {}),
            tags=data.get("tags", []), path=self.path / entry["path"])
        undeclared = set(template.placeholders) - {p["name"] for p in template.params}
        if undeclared:
            raise PromptLibraryError(f"{template_id}: плейсхолдеры без описания: {sorted(undeclared)}")
        self._cache[template_id] = template
        return template

    def checker(self):
        """Функция check_output из promptlib.py библиотеки ЛР2 (метрики ответа)."""
        if not hasattr(self, "_checker"):
            path = self.path / "promptlib.py"
            if not path.is_file():
                raise PromptLibraryError(f"Не найден {path}: нечем проверять ответы")
            spec = importlib.util.spec_from_file_location("promptlib", path)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            self._checker = module.check_output
        return self._checker

    def render(self, template_id, params, system=None):
        """Подставляет параметры и возвращает сообщения для API и параметры модели."""
        template = self.load(template_id)
        values = {}
        for spec in template.params:
            name = spec["name"]
            value = params.get(name, spec.get("default"))
            if value is None or value == "":
                if spec.get("required"):
                    raise PromptLibraryError(f"{template_id}: не задан обязательный параметр {name}")
                value = ""
            else:
                validate(spec, value)
            values[name] = to_text(value)

        content = PLACEHOLDER.sub(lambda m: values[m.group(1)], template.content).rstrip()
        messages = [{"role": "system", "content": system}] if system else []
        messages.append({"role": template.role, "content": content})
        return RenderedPrompt(template.id, template.version, messages, dict(template.model), values)


def to_text(value):
    if isinstance(value, list):
        return "\n".join(f"- {item}" for item in value) if value else "[нет данных]"
    return str(value).strip()


def validate(spec, value):
    """Проверяет значение по type, options, format и constraints."""
    name, kind, rules = spec["name"], spec.get("type", "string"), spec.get("constraints", {})
    if kind == "list":
        if not isinstance(value, list) or not all(isinstance(i, str) for i in value):
            raise PromptLibraryError(f"{name}: ожидается список строк")
        if len(value) < rules.get("min_items", 0):
            raise PromptLibraryError(f"{name}: нужно не меньше {rules['min_items']} элементов")
        return
    if kind == "integer":
        if not isinstance(value, int) or isinstance(value, bool):
            raise PromptLibraryError(f"{name}: ожидается целое число")
        if not rules.get("min", value) <= value <= rules.get("max", value):
            raise PromptLibraryError(f"{name}: значение вне диапазона {rules.get('min')}–{rules.get('max')}")
        return
    if kind == "boolean":
        if not isinstance(value, bool):
            raise PromptLibraryError(f"{name}: ожидается true/false")
        return
    value = str(value)
    if kind == "enum" and value not in [str(o) for o in spec.get("options", [])]:
        raise PromptLibraryError(f"{name}: допустимые значения {spec.get('options')}")
    if "format" in spec and not re.fullmatch(spec["format"], value):
        raise PromptLibraryError(f"{name}: {value!r} не соответствует формату {spec['format']}")
    if len(value) < rules.get("min_length", 0):
        raise PromptLibraryError(f"{name}: длина меньше {rules['min_length']}")
    if len(value) > rules.get("max_length", len(value)):
        raise PromptLibraryError(f"{name}: длина больше {rules['max_length']}")
