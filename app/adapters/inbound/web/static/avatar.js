// 아바타 상태와 상태 글자 (KAN-48 spec 3.7, 5.2, 5.4). 모양과 움직임은 styles.css가 data-state로 정한다.
import { el } from "./dom.js";
import { AVATAR_LABELS } from "./messages.js";

// 모르는 상태 이름은 무시한다. 같은 글자가 연달아 오면 다시 넣지 않아 role=status가 한 번만 읽는다(W-10).
export function setAvatarState(name) {
  if (!Object.hasOwn(AVATAR_LABELS, name)) return;
  el.avatar.setAttribute("data-state", name);
  if (el.avatarStatus.textContent !== AVATAR_LABELS[name]) el.avatarStatus.textContent = AVATAR_LABELS[name];
}
