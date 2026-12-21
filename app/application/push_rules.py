"""푸시 등록 입력 검사 (POL-66, KAN-54 spec 3.2).

순서대로 보고 처음 걸린 곳에서 `INVALID_REQUEST`(400). 메시지는 칸 이름만 말하고 값을 되풀이하지
않는다. 허용 호스트 목록(W-1)은 서버가 사용자가 준 주소로 요청을 보내므로 내부망 주소로 보내게
만드는 길(SSRF)을 막는다.
"""

from __future__ import annotations

import base64
import binascii
import re
import unicodedata
from dataclasses import dataclass
from urllib.parse import urlsplit

from app.domain.errors import InvalidRequestError

ENDPOINT_MAX = 2048
# 크롬·안드로이드, 파이어폭스, 사파리, 엣지 (SQ-3: 실제 브라우저 주소로 확인 필요)
PUSH_SERVICE_HOSTS = (
    "fcm.googleapis.com",
    "push.services.mozilla.com",
    "push.apple.com",
    "notify.windows.com",
)
P256DH_BYTES = 65
AUTH_BYTES = 16
_B64URL = re.compile(r"[A-Za-z0-9_-]*={0,2}")
# 공백·제어 문자. urlsplit은 탭·줄바꿈을 말없이 지우므로 검사한 주소와 저장한 주소가 달라질 수 있다
_SPACE_OR_CONTROL = re.compile(r"[\x00-\x20\x7f]")
# 호스트 글자는 영문자·숫자·하이픈·마침표만 (7a 리뷰 R-2). urlsplit이 소문자로 준다
_HOST_CHARS = re.compile(r"[a-z0-9.-]+")

ENDPOINT_MESSAGE = "endpoint를 확인해 주세요."
HOST_MESSAGE = "지원하지 않는 푸시 서비스예요."
P256DH_MESSAGE = "keys.p256dh를 확인해 주세요."
AUTH_MESSAGE = "keys.auth를 확인해 주세요."


@dataclass(frozen=True)
class SubscriptionInput:
    """검사를 통과한 등록. 키는 끝 `=`를 뗀 base64url."""

    endpoint: str
    p256dh: str
    auth: str


def check_endpoint(endpoint: object) -> str:
    """등록 때와 보내기 직전에 같이 쓴다(spec KAN-62 5.1)."""
    # 순서 1: 문자열, 앞뒤 공백 없음, 1~2,048자
    if not isinstance(endpoint, str) or not 1 <= len(endpoint) <= ENDPOINT_MAX:
        raise InvalidRequestError(ENDPOINT_MESSAGE)
    if endpoint != endpoint.strip():
        raise InvalidRequestError(ENDPOINT_MESSAGE)
    # 순서 2: https, 사용자 정보 없음, 포트 없음 또는 443, 조각 없음
    if _SPACE_OR_CONTROL.search(endpoint) or "#" in endpoint:
        raise InvalidRequestError(ENDPOINT_MESSAGE)
    # NFKC로 바뀌는 주소(전각 `＃`·`＠` 등)는 검사한 꼴과 다른 곳을 가리킬 수 있어 받지 않는다
    if unicodedata.normalize("NFKC", endpoint) != endpoint:
        raise InvalidRequestError(ENDPOINT_MESSAGE)
    # urlsplit·port·hostname은 짝 없는 대괄호, 범위 밖 포트 등에서 ValueError를 낸다 (QA D-1)
    try:
        parts = urlsplit(endpoint)
        port = parts.port
        host = parts.hostname
    except ValueError:
        raise InvalidRequestError(ENDPOINT_MESSAGE) from None
    if parts.scheme != "https" or "@" in parts.netloc or port not in (None, 443) or not host:
        raise InvalidRequestError(ENDPOINT_MESSAGE)
    # 순서 3: 허용 목록의 이름과 같거나 그 하위 이름 (대소문자 무시, urlsplit이 소문자로 줌)
    if not _HOST_CHARS.fullmatch(host):
        raise InvalidRequestError(HOST_MESSAGE)
    if not any(host == name or host.endswith("." + name) for name in PUSH_SERVICE_HOSTS):
        raise InvalidRequestError(HOST_MESSAGE)
    return endpoint


def _decode_key(value: object, size: int, message: str) -> str:
    """base64url(끝 `=` 허용)로 풀려 `size`바이트인지 본다. 끝 `=`를 뗀 글자를 돌려준다."""
    if not isinstance(value, str) or not _B64URL.fullmatch(value):
        raise InvalidRequestError(message)
    bare = value.rstrip("=")
    try:
        raw = base64.urlsafe_b64decode(bare + "=" * (-len(bare) % 4))
    except (binascii.Error, ValueError):
        raise InvalidRequestError(message) from None
    if len(raw) != size:
        raise InvalidRequestError(message)
    return bare


def parse_subscription(endpoint: object, p256dh: object, auth: object) -> SubscriptionInput:
    """spec 3.2 순서 1~5. 첫 실패에서 `InvalidRequestError`."""
    checked = check_endpoint(endpoint)
    key = _decode_key(p256dh, P256DH_BYTES, P256DH_MESSAGE)
    if base64.urlsafe_b64decode(key + "=" * (-len(key) % 4))[0] != 0x04:
        raise InvalidRequestError(P256DH_MESSAGE)
    secret = _decode_key(auth, AUTH_BYTES, AUTH_MESSAGE)
    return SubscriptionInput(endpoint=checked, p256dh=key, auth=secret)
