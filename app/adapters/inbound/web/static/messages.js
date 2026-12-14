// 에러 코드별 화면 문구 (정책서 8장 "화면 문구", POL-23). 문구는 이 파일 한 곳에만 둔다.
// 서버의 message 대신 코드로 문구를 고른다. 서버 문구가 바뀌어도 화면은 정책서를 따른다.

export const ERROR_MESSAGES = Object.freeze({
  UNAUTHORIZED: "사용자 ID를 확인해 주세요. 영문, 숫자, -, _ 로 64자까지 쓸 수 있어요.",
  INVALID_REQUEST: "입력을 확인해 주세요. 메시지는 4,000자, 할 일 제목은 200자까지 쓸 수 있어요.",
  CONVERSATION_NOT_FOUND: "대화를 찾을 수 없어요. 목록을 새로 고쳤어요.",
  TODO_NOT_FOUND: "할 일을 찾을 수 없어요. 목록을 새로 고쳤어요.",
  DAILY_LIMIT_EXCEEDED: "오늘 보낼 수 있는 메시지 100개를 다 썼어요. 한국 시간 자정에 다시 쓸 수 있어요.",
  SEND_IN_PROGRESS: "앞 메시지에 답하는 중이에요. 답이 온 뒤 다시 보내 주세요.",
  LLM_UNAVAILABLE: "비서가 지금 답할 수 없어요. 잠시 뒤 다시 보내 주세요.",
  INTERNAL_ERROR: "문제가 생겼어요. 잠시 뒤 다시 시도해 주세요.",
  APPROVAL_NOT_FOUND: "승인 요청을 찾을 수 없어요. 목록을 새로 고쳤어요.",
  APPROVAL_ALREADY_DECIDED: "이미 처리했거나 시간이 지난 승인 요청이에요. 목록을 새로 고쳤어요.",
});

// 알 수 없는 코드와 네트워크 오류는 INTERNAL_ERROR 문구로 보여준다 (KAN-10 spec 3.3).
export function messageFor(code) {
  return Object.hasOwn(ERROR_MESSAGES, code) ? ERROR_MESSAGES[code] : ERROR_MESSAGES.INTERNAL_ERROR;
}
