"""HTTP 의존성: 사용자 식별과 컨테이너 접근 (spec 4장, POL-1)."""

from __future__ import annotations

import re
from typing import Annotated

from fastapi import Depends, Header, Request

from app.container import Container
from app.domain.errors import UnauthorizedError

USER_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def get_container(request: Request) -> Container:
    return request.app.state.container


def get_user_id(
    request: Request,
    x_user_id: Annotated[str | None, Header(alias="X-User-Id")] = None,
) -> str:
    if x_user_id is None or not USER_ID_PATTERN.fullmatch(x_user_id):
        raise UnauthorizedError()
    request.state.user_id = x_user_id
    return x_user_id


UserId = Annotated[str, Depends(get_user_id)]
ContainerDep = Annotated[Container, Depends(get_container)]
