# GitHub wiki 사본 (옮기기 대기)

2026-12-13 밤과 2026-12-14 오전 클라우드 세션은 GitHub wiki(`psk84/sdlc-prototype1.wiki`)에 push할 권한이 없었다(403, 읽기는 됨). 그래서 wiki에 올릴 페이지를 여기에 둔다. 로컬 세션이 아래처럼 wiki에 옮기고, 옮긴 뒤 이 폴더는 지워도 된다.

```bash
git clone https://github.com/psk84/sdlc-prototype1.wiki.git
cp docs/wiki/*.md sdlc-prototype1.wiki/ && rm sdlc-prototype1.wiki/README.md   # README.md는 빼고
cd sdlc-prototype1.wiki && git add -A && git commit -m "Sync from docs/wiki" && git push
```

| 파일 | wiki 페이지 | 내용 |
| --- | --- | --- |
| `작업-메모리.md` | [작업 메모리] | 스프린트 3 끝, 로컬 인계(2026-12-14), deploy 실패 함정 |
| `작업-지침.md` | [작업 지침] | 기본 브랜치 main, gates 0.8.0, 시작 프롬프트 위치 |
| `_Sidebar.md` | 사이드바 | "스프린트 3 회고" 링크 한 줄 추가 |
| `스프린트-3-회고.md` | [스프린트 3 회고] (새 페이지) | 회고 본문. HTML 브리핑은 `docs/briefs/sprint3-retro.html` |

위 파일은 wiki의 최신본(`97934b2`)에서 고친 것이라 그대로 덮어써도 된다.
