// 이용 안내 대화 상자 (KAN-48 spec 2.1). app.js에서 옮김.
import { el, textElement } from "./dom.js";
import { GUIDE_SECTIONS } from "./messages.js";
import { hooks } from "./state.js";

// 이용 안내 내용은 정적 문구라 한 번만 만든다 (KAN-42 spec 5.2).
export function renderGuide() {
  const sections = GUIDE_SECTIONS.map((section) => {
    const node = document.createElement("section");
    const list = document.createElement("ul");
    list.append(...section.items.map((text) => textElement("li", "", text)));
    node.append(textElement("h3", "", section.title), list);
    return node;
  });
  el.guideContent.replaceChildren(...sections);
}

// ---- 이용 안내·활동 기록 대화 상자 (KAN-42 spec 5.1, 5.2, 5.4) ----
// 상단 바 고지를 가리지 않도록 show()로 연다(W-4). 사용자 ID 대화 상자(모달) 위에서 열 때만
// showModal()을 쓴다. 모달 뒤의 요소는 누를 수 없기 때문이다. 둘은 한 번에 하나만 연다.
export function openGuide() {
  hooks.closeActivity();
  if (!el.guideDialog.open) {
    if (el.userDialog.open) el.guideDialog.showModal();
    else el.guideDialog.show();
  }
  el.closeGuide.focus();
}

export function closeGuide() {
  if (el.guideDialog.open) el.guideDialog.close();
}
