// 보기 탭 (KAN-48 spec 3.6). 탭 3개가 보기를 바꾼다(W-1). 고른 탭만 Tab 정지점(움직이는 tabindex)이고
// 왼쪽·오른쪽 화살표, Home, End로 초점을 옮기면 바로 그 보기로 바뀐다(W-21). 클릭, Enter, Space도 바꾼다.
import { el } from "./dom.js";
import { VIEW_LABELS } from "./messages.js";
import { hooks, state } from "./state.js";

// 보기를 바꿔도 다시 읽지 않는다. 무엇을 다시 읽을지는 app.js가 넣은 hooks.viewChanged 쪽에서 정한다(W-3).
export function showView(name) {
  const previous = state.view;
  state.view = name;
  for (const tab of el.viewTabs) {
    const selected = tab.dataset.view === name;
    tab.setAttribute("aria-selected", String(selected));
    tab.tabIndex = selected ? 0 : -1;
    document.getElementById(tab.getAttribute("aria-controls")).hidden = !selected;
  }
  if (previous !== name) hooks.viewChanged(previous, name);
}

function onTabKeydown(event) {
  const tabs = [...el.viewTabs];
  const index = tabs.indexOf(event.target.closest("[role=tab]"));
  const target = { ArrowLeft: index - 1, ArrowRight: index + 1, Home: 0, End: tabs.length - 1 }[event.key];
  if (index < 0 || target === undefined) return;
  event.preventDefault();
  const tab = tabs[(target + tabs.length) % tabs.length];
  tab.focus();
  showView(tab.dataset.view);
}

// 탭 글자는 messages.js의 VIEW_LABELS에서 넣는다 (spec 11장). 배지(#records-badge)보다 앞에 둬
// 탭 이름이 "알림과 기록"으로 시작하게 한다(3.6). 글자는 텍스트 노드로만 넣는다 (POL-22).
export function renderViewTabs() {
  for (const tab of el.viewTabs) tab.prepend(VIEW_LABELS[tab.dataset.view]);
}

export function bindViewNav() {
  for (const tab of el.viewTabs) tab.addEventListener("click", () => showView(tab.dataset.view));
  el.viewNav.addEventListener("keydown", onTabKeydown);
}
