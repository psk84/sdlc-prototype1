"""푸시 등록 입력 검사 (KAN-54 spec 3.2, POL-66, W-1)."""

from __future__ import annotations

import base64

import pytest

from app.application.push_rules import (
    AUTH_MESSAGE,
    ENDPOINT_MESSAGE,
    HOST_MESSAGE,
    P256DH_MESSAGE,
    parse_subscription,
)
from app.domain.errors import InvalidRequestError

P256DH_RAW = b"\x04" + bytes(range(64))
AUTH_RAW = bytes(range(16))


def b64(raw: bytes, pad: bool = False) -> str:
    text = base64.urlsafe_b64encode(raw).decode()
    return text if pad else text.rstrip("=")


P256DH = b64(P256DH_RAW)
AUTH = b64(AUTH_RAW)
FCM = "https://fcm.googleapis.com/fcm/send/t-1"


def _message(endpoint=FCM, p256dh=P256DH, auth=AUTH) -> str:
    with pytest.raises(InvalidRequestError) as info:
        parse_subscription(endpoint, p256dh, auth)
    return info.value.message


@pytest.mark.parametrize(
    "endpoint",
    [
        FCM,
        "https://updates.push.services.mozilla.com/wpush/v2/abc",
        "https://web.push.apple.com/QGx",
        "https://wns2-par02p.notify.windows.com/w/?token=x",
        "https://FCM.GoogleAPIs.com/fcm/send/t-1",  # 대소문자 무시
        "https://fcm.googleapis.com:443/fcm/send/t-1",
        "https://fcm.googleapis.com/" + "a" * (2048 - len("https://fcm.googleapis.com/")),
    ],
)
def test_allowed_endpoints_pass_unchanged(endpoint):
    parsed = parse_subscription(endpoint, P256DH, AUTH)
    assert parsed.endpoint == endpoint
    assert (parsed.p256dh, parsed.auth) == (P256DH, AUTH)


@pytest.mark.parametrize(
    "endpoint",
    [
        None,
        123,
        "",
        " " + FCM,
        FCM + "\n",
        "https://fcm.googleapis.com/" + "a" * (2049 - len("https://fcm.googleapis.com/")),
    ],
)
def test_order_1_endpoint_type_length_and_outer_spaces(endpoint):
    assert _message(endpoint=endpoint) == ENDPOINT_MESSAGE


@pytest.mark.parametrize(
    "endpoint",
    [
        "http://fcm.googleapis.com/fcm/send/t-1",
        "ftp://fcm.googleapis.com/x",
        "fcm.googleapis.com/fcm/send/t-1",
        "https://user@fcm.googleapis.com/x",
        "https://user:pw@fcm.googleapis.com/x",
        "https://fcm.googleapis.com:8443/x",
        "https://fcm.googleapis.com:0/x",
        "https://fcm.googleapis.com:99999/x",
        "https://fcm.googleapis.com:abc/x",
        "https://fcm.googleapis.com/x#frag",
        "https://fcm.googleapis.com/x#",
        "https:///x",
        "https://fcm.googleapis.com/a\tb",  # 안쪽 제어 문자: urlsplit이 지워 검사와 저장이 달라짐
        "https://fcm.googleapis.com/a b",
    ],
)
def test_order_2_url_shape(endpoint):
    assert _message(endpoint=endpoint) == ENDPOINT_MESSAGE


@pytest.mark.parametrize(
    "endpoint",
    [
        "https://[fcm.googleapis.com/x",  # urlsplit: Invalid IPv6 URL
        "https://fcm.googleapis.com]/x",  # urlsplit: Invalid IPv6 URL
        "https://[fcm.googleapis.com]/x",  # 대괄호 안이 IP 주소가 아님
        "https://[::1/x",
        "https://evil.com\uff03@fcm.googleapis.com/x",  # 전각 ＃ → NFKC #
        "https://evil.com\uff20fcm.googleapis.com/x",  # 전각 ＠ → NFKC @
        "https://\uff46cm.googleapis.com/x",  # 전각 ｆ → NFKC f
        "https://fcm.googleapis.com:\uff14\uff14\uff13/x",  # 전각 숫자 포트
        "https://fcm.googleapis.com\uff0eevil.com/x",  # 전각 마침표 → NFKC .
        "https://fcm.googleapis.com/x\u00b9",  # 위 첨자 1 → NFKC 1
    ],
)
def test_order_2_parse_errors_and_nfkc_changes_are_400_not_500(endpoint):
    """QA D-1: urlsplit·port·hostname의 ValueError와 NFKC로 바뀌는 주소는 500이 아니라 400."""
    message = _message(endpoint=endpoint)
    assert message == ENDPOINT_MESSAGE
    assert "fcm" not in message and "evil" not in message


@pytest.mark.parametrize(
    "endpoint",
    [
        "https://evil-fcm.googleapis.com.example/x",
        "https://googleapis.com/x",
        "https://xfcm.googleapis.com/x",
        "https://fcm.googleapis.com.evil.test/x",
        "https://127.0.0.1/x",
        "https://localhost/x",
        "https://fcm.googleapis.com./x",
    ],
)
def test_order_3_host_must_be_known_push_service(endpoint):
    assert _message(endpoint=endpoint) == HOST_MESSAGE


@pytest.mark.parametrize(
    "endpoint",
    [
        "https://x\\.fcm.googleapis.com/x",  # 백슬래시
        "https://evil.com;.fcm.googleapis.com/x",  # 쌍반점
        "https://a%2f.fcm.googleapis.com/x",  # 퍼센트 부호화
        "https://a_b.fcm.googleapis.com/x",  # 밑줄
        "https://a!b.fcm.googleapis.com/x",
        "https://a$b.push.apple.com/x",
    ],
)
def test_r2_host_allows_only_letters_digits_hyphen_and_dot(endpoint):
    """7a 리뷰 R-2: 허용 이름으로 끝나도 호스트에 그 밖 글자가 있으면 400."""
    assert _message(endpoint=endpoint) == HOST_MESSAGE


def test_r2_ldh_hosts_still_accepted():
    for endpoint in (
        "https://wns2-par02p.notify.windows.com/w/?token=a%2Fb",
        "https://FCM.GoogleApis.COM/fcm/send/t-1",
        "https://web.push.apple.com/QAbc",
    ):
        assert parse_subscription(endpoint, P256DH, AUTH).endpoint == endpoint


@pytest.mark.parametrize(
    "p256dh",
    [
        None,
        b64(P256DH_RAW[:64]),  # 64바이트
        b64(P256DH_RAW + b"\x00"),  # 66바이트
        b64(b"\x05" + P256DH_RAW[1:]),  # 첫 바이트가 0x04가 아님
        base64.b64encode(b"\x04" + b"\xff" * 64).decode(),  # 표준 base64(+, /)
        P256DH + "===",
        P256DH[:-1] + "!",
        "",
    ],
)
def test_order_4_p256dh(p256dh):
    assert _message(p256dh=p256dh) == P256DH_MESSAGE


@pytest.mark.parametrize("auth", [None, b64(AUTH_RAW[:15]), b64(AUTH_RAW + b"\x00"), "A", "a b"])
def test_order_5_auth(auth):
    assert _message(auth=auth) == AUTH_MESSAGE


def test_padded_base64url_is_accepted_and_stored_without_padding():
    parsed = parse_subscription(FCM, b64(P256DH_RAW, pad=True), b64(AUTH_RAW, pad=True))
    assert b64(P256DH_RAW, pad=True).endswith("=") and b64(AUTH_RAW, pad=True).endswith("=")
    assert (parsed.p256dh, parsed.auth) == (P256DH, AUTH)


def test_first_failure_wins_and_message_has_no_value():
    endpoint = "http://10.0.0.1/secret-path"
    message = _message(endpoint=endpoint, p256dh="x", auth="y")
    assert message == ENDPOINT_MESSAGE
    assert "10.0.0.1" not in message and "secret" not in message
    # 호스트가 틀리면 키 검사 전에 멈춘다
    assert _message(endpoint="https://example.com/x", p256dh="x") == HOST_MESSAGE
    assert _message(p256dh="x", auth="y") == P256DH_MESSAGE
