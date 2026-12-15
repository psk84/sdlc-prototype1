"""통화 도구 `request_call` (KAN-56 spec 4장, POL-55·56·59·63).

늘 묻기다(`DECISIONS["request_call"] = ASK`, 사용자 없는 턴이면 거절). 묻기에서는 실행 대신
미리 보기가 요청을 검사하고(spec 3.4) 통화 카드를 돌려준다. 실행기(`run`)는 승인 분기가 생기기
전(9c)까지 걸지 않고 `CALLING_DISABLED` 결과를 낸다.
"""

from __future__ import annotations

from typing import Any

from app.application import call_rules
from app.application.call_service import CallService
from app.application.harness.registry import Risk, ToolContext, ToolDefinition, ToolResult
from app.domain.models import CallPurpose

DESCRIPTION = (
    "사용자가 이 대화에서 직접 부탁한 문의·예약·확인 전화를 걸기 위한 통화 승인 요청을 만든다. "
    "바로 걸지 않는다. 사용자가 승인해야 연습 통화가 시작된다. "
    "상대에게 말해도 되는 정보는 사용자가 말한 것만 share에 넣는다."
)


def _text(description: str, max_length: int) -> dict[str, Any]:
    return {"type": "string", "maxLength": max_length, "description": description}


# 인자 7개 (spec 4.1). 발신번호 인자는 없다(POL-63). 모르는 키는 검사에서 버린다
INPUT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "phone_number": _text("상대 전화번호. 국내 일반 번호만", call_rules.NUMBER_MAX),
        "callee_name": _text("상대 이름(가게, 병원 등)", call_rules.CALLEE_NAME_MAX),
        "purpose": {
            "type": "string",
            "enum": [p.value for p in CallPurpose],
            "description": "INQUIRY 문의, RESERVATION 예약·예약 변경, CONFIRMATION 확인",
        },
        "task": _text("용건 한 줄", call_rules.TASK_MAX),
        "share": {
            "type": "array",
            "maxItems": call_rules.SHARE_MAX,
            "description": "상대에게 말해도 되는 정보. 사용자가 말한 것만. label은 겹치지 않게",
            "items": {
                "type": "object",
                "properties": {
                    "label": _text("정보 이름", call_rules.SHARE_LABEL_MAX),
                    "value": _text("정보 값", call_rules.SHARE_VALUE_MAX),
                },
                "required": ["label", "value"],
            },
        },
        "caller_name": _text(
            "상대에게 말할 내 이름. 숫자 없이. 비우면 '고객님'", call_rules.CALLER_NAME_MAX
        ),
        "expected_minutes": {
            "type": "integer",
            "minimum": 1,
            "maximum": call_rules.EXPECTED_MINUTES_MAX,
            "description": "예상 통화 시간(분). 기본 3",
        },
    },
    "required": ["phone_number", "callee_name", "purpose", "task"],
}


def definitions(calls: CallService) -> list[ToolDefinition]:
    def preview(ctx: ToolContext, args: dict[str, Any]) -> ToolResult:
        return {"call": calls.check_request(ctx.user_id, args, calls.clock.now())}

    def run(_ctx: ToolContext, _args: dict[str, Any]) -> ToolResult:
        # 승인으로 실행돼도 9b에서는 걸지 않는다. 9c가 승인 분기(spec 6.1)로 바꾼다
        raise call_rules.reject("CALLING_DISABLED")

    return [
        ToolDefinition(
            name=call_rules.CALL_TOOL,
            description=DESCRIPTION,
            input_schema=INPUT_SCHEMA,
            risk=Risk.IRREVERSIBLE,
            run=run,
            preview=preview,
            user_turn_only=True,
        )
    ]
