"""Сборка сохранённых ответов модели в один Markdown-файл.

Берёт все *.md из указанной папки (например, папки прогона
results/run_<дата>_<время>-<мс>/) и склеивает их в один документ: перед
каждым ответом стоит заголовок с именем его файла.

    python collect_answers.py results/run_2026-12-18_10-08-53-797
    python collect_answers.py results/run_2026-12-18_10-08-53-797 -o answers.md
    python collect_answers.py prompt_library/examples/example_coherent/docs --with-meta

По умолчанию результат сохраняется в ALL_ANSWERS.md внутри той же папки.
Таблица прогона RESULTS.md и сам выходной файл в сборку не попадают.
Заголовки внутри ответов сдвигаются на уровень ниже (# -> ##), чтобы
заголовок первого уровня был только у имени файла.
"""
import argparse
import re
import sys
from datetime import datetime
from pathlib import Path

DEFAULT_NAME = "ALL_ANSWERS.md"
SKIP = {"RESULTS.md", DEFAULT_NAME}
META = re.compile(r"\A\s*<!--.*?-->\s*", re.S)      # метаданные, которые пишет Runner


def demote_headings(text):
    """Сдвигает заголовки Markdown на уровень ниже, не трогая блоки кода."""
    lines, in_code = [], False
    for line in text.splitlines():
        if line.lstrip().startswith("```"):
            in_code = not in_code
        elif not in_code and re.match(r"#{1,5} ", line):
            line = "#" + line
        lines.append(line)
    return "\n".join(lines)


def collect(folder, output=None, with_meta=False):
    """Собирает ответы из folder и возвращает путь к итоговому файлу."""
    folder = Path(folder)
    if not folder.is_dir():
        raise FileNotFoundError(f"Папка не найдена: {folder}")
    output = Path(output) if output else folder / DEFAULT_NAME
    files = sorted(p for p in folder.glob("*.md")
                   if p.name not in SKIP and p.resolve() != output.resolve())
    if not files:
        raise FileNotFoundError(f"В папке {folder} нет ответов (*.md)")

    parts = [f"# Ответы из {folder.as_posix()}", "",
             f"Собрано {datetime.now():%Y-%m-%d %H:%M:%S}, файлов: {len(files)}.", ""]
    parts += [f"{i}. {p.name}" for i, p in enumerate(files, 1)]
    for path in files:
        text = path.read_text(encoding="utf-8")
        if not with_meta:
            text = META.sub("", text, count=1)
        text = demote_headings(text.strip())
        if text.count("```") % 2:              # обрезанный ответ с незакрытым блоком кода
            text += "\n```"
        parts += ["", "---", "", f"# {path.name}", "", text or "*(пустой ответ)*"]

    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("\n".join(parts) + "\n", encoding="utf-8")
    return output, files


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("folder", help="папка с ответами *.md")
    parser.add_argument("-o", "--output", help=f"итоговый файл (по умолчанию <папка>/{DEFAULT_NAME})")
    parser.add_argument("--with-meta", action="store_true",
                        help="оставить блок метаданных <!-- ... --> в начале ответов")
    args = parser.parse_args()
    try:
        output, files = collect(args.folder, args.output, args.with_meta)
    except (OSError, UnicodeDecodeError) as e:
        print(f"Ошибка: {e}", file=sys.stderr)
        return 1
    print(f"Собрано {len(files)} ответов в {output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
