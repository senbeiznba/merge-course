"""Пересчёт эмбеддингов курсов (AI-05): досчитывает недостающие и устаревшие.

Устаревший - другой content_hash (поменялся текст курса) или другая модель (например,
после перехода AI_MODE=mock -> live). Запуск: python reindex.py
"""

import sys

import ai
from db import SessionLocal
from errors import ServiceError


def main() -> int:
    with SessionLocal() as db:
        try:
            count = ai.reindex(db)
        except ServiceError as exc:
            print(f"Ошибка: {exc.message}", file=sys.stderr)
            return 1
    print(f"Эмбеддингов пересчитано: {count} (модель {ai.embedding_model()})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
