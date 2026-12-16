"""웹 푸시 VAPID 키 한 쌍 만들기 (KAN-54 spec 7.6, Q-39). 사람이 한 번 돌린다.

    uv run python scripts/make_vapid_keys.py

표준 출력에 두 줄만 쓴다: `WEB_PUSH_VAPID_PUBLIC_KEY=…`(65바이트), `WEB_PUSH_VAPID_PRIVATE_KEY=…`
(32바이트), 둘 다 끝 `=` 없는 base64url. 파일을 쓰지 않는다. 두 값과 `WEB_PUSH_SUBJECT`(`mailto:`
연락 주소)는 배포 비밀값에만 넣고 repo·채팅·Jira에 붙여 넣지 않는다. 키를 바꾸면 예전 등록은
맞지 않아 사용자가 끄고 다시 켜야 한다(SQ-6).
"""

from __future__ import annotations

import base64
import sys
from typing import TextIO

from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat


def _b64url(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def main(out: TextIO = sys.stdout) -> int:
    key = ec.generate_private_key(ec.SECP256R1())
    public = key.public_key().public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)
    private = key.private_numbers().private_value.to_bytes(32, "big")
    out.write(f"WEB_PUSH_VAPID_PUBLIC_KEY={_b64url(public)}\n")
    out.write(f"WEB_PUSH_VAPID_PRIVATE_KEY={_b64url(private)}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
