# GitHub wiki 사본 (옮기기 대기)

2026-12-13 밤 클라우드 세션은 GitHub wiki(`psk84/sdlc-prototype1.wiki`)에 push할 권한이 없었다(403). 그래서 wiki에 올릴 페이지를 여기에 둔다. 로컬 세션이 아래처럼 wiki에 옮기고, 옮긴 뒤 이 폴더는 지워도 된다.

```bash
git clone https://github.com/psk84/sdlc-prototype1.wiki.git
cp docs/wiki/*.md sdlc-prototype1.wiki/   # README.md는 빼고
cd sdlc-prototype1.wiki && git add -A && git commit -m "Sync from docs/wiki" && git push
```

| 파일 | wiki 페이지 | 내용 |
| --- | --- | --- |
| `작업-메모리.md` | [작업 메모리] | KAN-28 완료, 회고, 세션 교체, 새 함정 2개 |
| `스프린트-3-회고.md` | [스프린트 3 회고] (새 페이지) | 회고 본문. HTML 브리핑은 `docs/briefs/sprint3-retro.html` |

wiki `_Sidebar.md`에 "스프린트 3 회고" 링크를 한 줄 더한다.
