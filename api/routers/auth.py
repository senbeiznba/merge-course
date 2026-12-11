from fastapi import APIRouter

import services
from deps import DB, User, errors
from schemas import LoginIn, MeOut, RegisterIn, TokenOut

router = APIRouter(tags=["auth"])


@router.post(
    "/auth/register",
    status_code=201,
    response_model=TokenOut,
    summary="Регистрация студента; сразу возвращает токен",
    responses=errors(409, 422),
)
def register(data: RegisterIn, db: DB):
    user, token, expires_in = services.register(db, data.email, data.name, data.password)
    return TokenOut(access_token=token, expires_in=expires_in, role=user.role)


@router.post(
    "/auth/login",
    response_model=TokenOut,
    summary="Вход по e-mail и паролю (JWT на ACCESS_TOKEN_MINUTES минут)",
    responses=errors(401, 422, 429),
)
def login(data: LoginIn, db: DB):
    user, token, expires_in = services.login(db, data.email, data.password)
    return TokenOut(access_token=token, expires_in=expires_in, role=user.role)


@router.get("/me", response_model=MeOut, summary="Текущий пользователь", responses=errors(401))
def me(user: User, db: DB):
    account, student = services.get_me(db, user)
    return MeOut(
        id=account.id,
        email=account.email,
        role=account.role,
        student_id=account.student_id,
        name=student.name if student else None,
    )
