"""식별자 생성."""

import uuid


def new_id() -> str:
    return str(uuid.uuid4())
