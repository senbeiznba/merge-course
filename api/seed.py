"""Демо-данные (FR-08). Запускается при каждом старте контейнера и ничего не дублирует.

В development создаются демо-пользователи из README. В production (SEC-11) демо-пользователей
нет: администратор создаётся из ADMIN_EMAIL и ADMIN_PASSWORD, если его ещё нет.
"""

import logging
import shutil
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert

import ai
import videos
from config import settings
from db import SessionLocal
from errors import ServiceError
from models import Course, Enrollment, Lesson, LessonProgress, Student, User
from security import hash_password

logging.basicConfig(level=logging.INFO, format="%(levelname)s seed: %(message)s")
log = logging.getLogger("seed")

SAMPLE = Path(__file__).parent / "seed" / "sample.mp4"
DEMO_PASSWORD = "demo-password-2026"

COURSES = [
    ("python-basics", "Основы Python", "Синтаксис Python, переменные, условия, циклы, функции и работа со списками. Первые программы и отладка.", 4, "beginner", False),
    ("web-development", "Веб-разработка: HTML, CSS и JavaScript", "Вёрстка страниц, адаптивный дизайн, основы JavaScript и работа с DOM в браузере.", 5, "beginner", False),
    ("databases-sql", "Базы данных и SQL", "Реляционная модель, нормализация, запросы SELECT и JOIN, индексы и транзакции в PostgreSQL.", 5, "intermediate", False),
    ("algorithms", "Алгоритмы и структуры данных", "Сортировки, деревья, графы, хеш-таблицы, динамическое программирование и оценка сложности.", 6, "intermediate", False),
    ("machine-learning", "Машинное обучение", "Регрессия, классификация, деревья решений, нейронные сети и оценка моделей на реальных данных.", 6, "advanced", True),
    ("data-analysis", "Анализ данных с pandas", "Загрузка таблиц, очистка данных, группировки, визуализация и статистика для аналитики.", 4, "intermediate", True),
    ("network-security", "Сетевая безопасность", "Угрозы и атаки, шифрование, TLS, межсетевые экраны, OWASP Top 10 и защита веб-приложений.", 5, "advanced", True),
    ("mobile-apps", "Мобильные приложения", "Создание приложений для смартфонов: интерфейсы, навигация, хранение данных и публикация в магазине.", 4, "intermediate", True),
    ("devops-docker", "DevOps: Docker и CI/CD", "Контейнеры, образы, Docker Compose, непрерывная интеграция и развёртывание сервисов.", 4, "advanced", True),
    ("english-it", "Английский для IT", "Техническая лексика, чтение документации, деловая переписка и собеседования на английском языке.", 3, "beginner", True),
    ("discrete-math", "Дискретная математика", "Логика, множества, комбинаторика, теория графов и доказательства для программистов.", 5, "beginner", False),
    ("project-management", "Управление IT-проектами", "Agile и Scrum, планирование спринтов, оценка задач, работа в команде и коммуникация с заказчиком.", 3, "beginner", True),
    ("computer-graphics", "Компьютерная графика", "Растровая и векторная графика, 3D-преобразования, шейдеры и рендеринг сцен.", 4, "advanced", True),
]

# курс -> уроки (название, описание, длительность в секундах); первый урок - превью
LESSONS = {
    "python-basics": [
        ("Установка Python и первая программа", "Ставим интерпретатор и запускаем print.", 300),
        ("Переменные и типы данных", "Числа, строки, логические значения.", 420),
        ("Условия и циклы", "if, for, while и типичные ошибки.", 540),
        ("Функции", "Параметры, возвращаемые значения, область видимости.", 480),
    ],
    "web-development": [
        ("Как устроена веб-страница", "HTML-документ и его структура.", 360),
        ("Стили CSS", "Селекторы, блочная модель, flexbox.", 480),
        ("JavaScript в браузере", "События и работа с DOM.", 600),
    ],
    "databases-sql": [
        ("Реляционная модель", "Таблицы, ключи, связи.", 400),
        ("SELECT и фильтрация", "WHERE, ORDER BY, LIMIT.", 450),
        ("Соединения таблиц", "INNER и LEFT JOIN на примерах.", 520),
        ("Индексы", "Когда индекс ускоряет запрос.", 380),
        ("Транзакции", "ACID и уровни изоляции.", 500),
    ],
}

STUDENTS = [
    ("Айгерим Нурланова", "aigerim@example.test", 19),
    ("Данияр Сапаров", "daniyar@example.test", 20),
    ("Мария Ким", "maria@example.test", 21),
    ("Ержан Ахметов", "erzhan@example.test", 22),
    ("Алия Бекова", "aliya@example.test", 19),
    ("Тимур Каримов", "timur@example.test", 23),
    ("Светлана Ли", "svetlana@example.test", 20),
    ("Арман Омаров", "arman@example.test", 21),
]
# первые три студента получают учётные записи в development
STUDENT_ACCOUNTS = 3
ADMIN_DEMO_EMAIL = "admin@example.test"


def seed_courses(db) -> None:
    for cid, title, description, credits, level, elective in COURSES:
        db.execute(
            pg_insert(Course)
            .values(id=cid, title=title, description=description, credits=credits, level=level, is_elective=elective)
            .on_conflict_do_nothing(index_elements=["id"])
        )
    db.commit()


def seed_lessons(db) -> None:
    for course_id, items in LESSONS.items():
        existing = {lesson.position: lesson for lesson in db.scalars(select(Lesson).where(Lesson.course_id == course_id))}
        for position, (title, description, duration) in enumerate(items, start=1):
            lesson = existing.get(position)
            if lesson is None:
                lesson = Lesson(
                    course_id=course_id,
                    position=position,
                    title=title,
                    description=description,
                    duration_seconds=duration,
                    is_preview=position == 1,
                )
                db.add(lesson)
            if lesson.video_key is None:
                lesson.video_key = videos.new_key("mp4")
                lesson.video_type = "mp4"
                lesson.video_size = SAMPLE.stat().st_size
            # файл копируется, только если его нет: повторный старт ничего не дублирует
            target = videos.path_for(lesson.video_key)
            if not target.exists():
                shutil.copyfile(SAMPLE, target)
        db.commit()


def seed_students(db) -> list[Student]:
    result = []
    for name, email, age in STUDENTS:
        db.execute(
            pg_insert(Student).values(name=name, email=email, age=age).on_conflict_do_nothing(index_elements=["email"])
        )
    db.commit()
    for _, email, _ in STUDENTS:
        result.append(db.scalar(select(Student).where(Student.email == email)))
    return result


def ensure_user(db, email: str, password: str, role: str, student_id: int | None) -> None:
    if db.scalar(select(User.id).where(User.email == email)) is not None:
        return
    db.add(User(email=email, password_hash=hash_password(password), role=role, student_id=student_id))
    db.commit()
    log.info("created %s account %s", role, email)


def seed_demo_activity(db, students: list[Student]) -> None:
    pairs = [
        (students[0].id, "python-basics"),
        (students[0].id, "databases-sql"),
        (students[0].id, "algorithms"),
        (students[1].id, "web-development"),
        (students[1].id, "python-basics"),
        (students[3].id, "machine-learning"),
        (students[4].id, "english-it"),
    ]
    for sid, cid in pairs:
        db.execute(
            pg_insert(Enrollment)
            .values(student_id=sid, course_id=cid)
            .on_conflict_do_nothing(index_elements=["course_id", "student_id"])
        )
    # частичный прогресс у первого студента: 2 из 4 уроков python-basics
    first_two = db.scalars(
        select(Lesson.id).where(Lesson.course_id == "python-basics").order_by(Lesson.position).limit(2)
    ).all()
    for lesson_id in first_two:
        db.execute(
            pg_insert(LessonProgress)
            .values(student_id=students[0].id, lesson_id=lesson_id)
            .on_conflict_do_nothing(index_elements=["student_id", "lesson_id"])
        )
    db.commit()


def main() -> None:
    videos.video_dir()
    with SessionLocal() as db:
        seed_courses(db)
        seed_lessons(db)
        students = seed_students(db)
        if settings.is_production:
            if settings.admin_email and settings.admin_password:
                if len(settings.admin_password) < 15:
                    raise SystemExit("ADMIN_PASSWORD должен быть не короче 15 знаков")
                ensure_user(db, settings.admin_email.strip().lower(), settings.admin_password, "admin", None)
            else:
                log.warning("ENV=production, но ADMIN_EMAIL/ADMIN_PASSWORD не заданы: администратор не создан")
        else:
            ensure_user(db, ADMIN_DEMO_EMAIL, DEMO_PASSWORD, "admin", None)
            for student in students[:STUDENT_ACCOUNTS]:
                ensure_user(db, student.email, DEMO_PASSWORD, "student", student.id)
            seed_demo_activity(db, students)
        try:
            count = ai.reindex(db)
            log.info("embeddings updated: %d", count)
        except ServiceError:
            db.rollback()
            log.warning("embeddings not computed: AI unavailable (run python reindex.py later)")
    log.info("seed done")


if __name__ == "__main__":
    main()
