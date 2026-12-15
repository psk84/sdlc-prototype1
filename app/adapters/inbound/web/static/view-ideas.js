// 해볼 만한 일 칩 (KAN-48 spec 6장, KAN-47 AC19-3). 빈 대화 화면이 보이게 될 때마다 읽는다(W-11).
import { el, textElement } from "./dom.js";
import { IDEAS_GREETING, IDEAS_GROUP_LABEL } from "./messages.js";
import { api, guarded, state } from "./state.js";

export function renderIdeaTexts() {
  el.chatEmptyTitle.textContent = IDEAS_GREETING;
  el.ideaChips.setAttribute("aria-label", IDEAS_GROUP_LABEL);
}

// 응답을 받기 전과 실패하면 칩 묶음을 숨긴다. 실패 문구는 없다(401만 guarded가 사용자 ID 입력으로).
// 그릴 때 빈 대화 화면이 아직 보이고 같은 대화이며 마지막 요청일 때만 그린다 (spec 6.2, 경합 가·라).
export async function loadIdeas() {
  const seq = ++state.ideaSeq;
  const conversationId = state.selectedId;
  el.ideaChips.replaceChildren();
  el.ideaChips.hidden = true;
  await guarded(
    async (current) => {
      const data = await api.listIdeas();
      if (!current() || seq !== state.ideaSeq || el.chatEmpty.hidden || state.selectedId !== conversationId) return;
      el.ideaChips.replaceChildren(...data.items.map(ideaChip));
      el.ideaChips.hidden = false;
    },
    () => {},
  );
}

function ideaChip(idea) {
  const button = textElement("button", "idea-chip", idea.title);
  button.type = "button";
  button.dataset.ideaId = idea.id;
  button.addEventListener("click", () => fillInput(idea.prompt));
  return button;
}

// 누르면(클릭, Enter, Space) 입력창 글을 prompt로 바꾸고 커서를 끝에 둔다. 보내지 않는다 (spec 6.3).
// input 이벤트로 글자 수 표시와 보내기 버튼을 고친다.
function fillInput(prompt) {
  el.messageInput.value = prompt;
  el.messageInput.dispatchEvent(new Event("input"));
  el.messageInput.focus();
  el.messageInput.setSelectionRange(prompt.length, prompt.length);
}
