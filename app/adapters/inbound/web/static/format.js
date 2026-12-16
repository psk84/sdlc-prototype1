// 글자 형식: 한국 시간, 반복 규칙, 글자 수, 한글 조합 확인 (KAN-48 spec 2.1). app.js에서 옮김.

// ---- 시각 표시: API의 UTC → 한국 시간 MM-DD HH:mm ----
const kstFormat = new Intl.DateTimeFormat("ko-KR", {
  timeZone: "Asia/Seoul",
  month: "2-digit",
  day: "2-digit",
  hour: "2-digit",
  minute: "2-digit",
  hourCycle: "h23",
});

export function formatKst(iso) {
  if (!iso) return "";
  const parts = Object.fromEntries(kstFormat.formatToParts(new Date(iso)).map((p) => [p.type, p.value]));
  return `${parts.month}-${parts.day} ${parts.hour}:${parts.minute}`;
}

// 활동 기록·승인 영역의 시각: 한국 시간 YYYY-MM-DD HH:mm (KAN-42 spec 5.4).
const kstDateTimeFormat = new Intl.DateTimeFormat("ko-KR", {
  timeZone: "Asia/Seoul",
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
  hour: "2-digit",
  minute: "2-digit",
  hourCycle: "h23",
});

export function formatKstDateTime(iso) {
  if (!iso) return "";
  const parts = Object.fromEntries(kstDateTimeFormat.formatToParts(new Date(iso)).map((p) => [p.type, p.value]));
  return `${parts.year}-${parts.month}-${parts.day} ${parts.hour}:${parts.minute}`;
}

// 알림 시각: 한국 시간 "M월 D일 HH:mm" (KAN-48 spec 7.1, W-13). 월·일은 0을 채우지 않고 연도는 없다.
const reminderFormat = new Intl.DateTimeFormat("ko-KR", {
  timeZone: "Asia/Seoul",
  month: "numeric",
  day: "numeric",
  hour: "2-digit",
  minute: "2-digit",
  hourCycle: "h23",
});

export function formatReminderTime(iso) {
  if (!iso) return "";
  const parts = Object.fromEntries(reminderFormat.formatToParts(new Date(iso)).map((p) => [p.type, p.value]));
  return `${parts.month}월 ${parts.day}일 ${parts.hour}:${parts.minute}`;
}

// 통화 기록의 시각: 한국 시간 "12월 12일 오후 12:00" (KAN-56 spec 9.3). 월·일은 0을 채우지 않고 연도는 없다.
const callTimeFormat = new Intl.DateTimeFormat("ko-KR", {
  timeZone: "Asia/Seoul",
  month: "numeric",
  day: "numeric",
  hour: "numeric",
  minute: "2-digit",
  hour12: true,
});

export function formatCallTime(iso) {
  if (!iso) return "";
  const parts = Object.fromEntries(callTimeFormat.formatToParts(new Date(iso)).map((p) => [p.type, p.value]));
  return `${parts.month}월 ${parts.day}일 ${parts.dayPeriod} ${parts.hour}:${parts.minute}`;
}

// 반복 규칙 표시 문자열 (KAN-28 spec 3.2 label(), 6.3). "매일", "매주 월·목".
const WEEKDAY_LABELS = Object.freeze({ MON: "월", TUE: "화", WED: "수", THU: "목", FRI: "금", SAT: "토", SUN: "일" });
const WEEKDAY_ORDER = Object.keys(WEEKDAY_LABELS);

export function repeatLabel(repeat) {
  if (repeat.kind === "DAILY") return "매일";
  const days = [...repeat.weekdays].sort((a, b) => WEEKDAY_ORDER.indexOf(a) - WEEKDAY_ORDER.indexOf(b));
  return `매주 ${days.map((d) => WEEKDAY_LABELS[d] ?? d).join("·")}`;
}

// 서버와 같은 기준: 앞뒤 공백을 뺀 글자 수(코드 포인트) 1~4,000자.
export function contentLength(text) {
  return [...text.trim()].length;
}

// 한글 조합 중 누른 키인지. 조합 중 Enter는 보내기·저장으로 쓰지 않는다.
export function isComposing(event) {
  return event.isComposing || event.keyCode === 229;
}

// 본 알림 모음 정리 (KAN-55 spec 6.2, AC26-8): seen(Map key → firedMs)에서 받아들인 응답의 now보다 keepMs 넘게
// 앞선 것을 지우고 지운 수를 돌려준다. 그만큼 앞선 알림은 다음 확인(since = now − 60초)에 다시 오지 않는다.
export function pruneSeen(seen, nowIso, keepMs) {
  const limit = Date.parse(nowIso) - keepMs;
  let removed = 0;
  for (const [key, firedMs] of seen) {
    if (firedMs < limit) {
      seen.delete(key);
      removed += 1;
    }
  }
  return removed;
}
