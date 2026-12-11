"""Ожидаемые ошибки предметной области.

Сервис поднимает ServiceError с кодом; REST превращает код в Problem Details (problem.py),
GraphQL - в userErrors. Отказ по правам (AccessDenied, NotAuthenticated) в GraphQL - ошибка
GraphQL, а не userError.
"""


class ServiceError(Exception):
    def __init__(
        self,
        code: str,
        message: str,
        *,
        errors: list[dict] | None = None,
        headers: dict[str, str] | None = None,
    ):
        super().__init__(message)
        self.code = code
        self.message = message
        self.errors = errors
        self.headers = headers


class NotAuthenticated(ServiceError):
    def __init__(self, message: str = "Нужно войти в систему"):
        super().__init__("unauthorized", message)


class AccessDenied(ServiceError):
    def __init__(self, message: str = "Недостаточно прав"):
        super().__init__("forbidden", message)


class RateLimited(ServiceError):
    def __init__(self, retry_after: int, message: str = "Слишком много запросов, попробуйте позже"):
        super().__init__("rate-limited", message, headers={"Retry-After": str(max(1, retry_after))})
        self.retry_after = max(1, retry_after)


def invalid(field: str, message: str) -> ServiceError:
    """422 с ошибкой у конкретного поля - для правил, которые проверяет сервис."""
    return ServiceError("validation-error", message, errors=[{"field": field, "message": message}])
