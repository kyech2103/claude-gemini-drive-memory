# Drive Memory for Claude & Gemini

Claude와 Gemini에서 나눈 대화를 **내 Google Drive**에 모아 두고, 어느 쪽에서든 다시 꺼내 쓰는 개인 기억 저장소.
(Claude Code, Claude 채팅, Gemini 앱, Antigravity 지원. 설치하면 Drive에 `1_AI_Brain` 폴더가 생긴다.)

- `/sss` 지금 대화를 저장한다 (Claude Code, Claude 채팅, Gemini, Antigravity)
- `/hhh 질문` 저장된 기록에서 찾아 답한다
- 매주 한 번 클라우드 예약 작업이 저장분을 주제별 문서로 정리한다

서버, 데이터베이스, 벡터 검색, 추가 요금이 없다. 저장소는 Google Drive의 일반 텍스트 파일이다.

## 구조

```
대화 ──/sss──▶ 1_AI_Brain/inbox/MEM_<key>.md      대화 흐름 그대로 (요청/수행/결과/반응)
                    │ 매주 정제 (Claude Code 클라우드 예약 작업, Sonnet)
                    ▼
               mem/<topic>.md   STATE(현재 결론) + LOG(날짜|키|유형|내용, 30줄)
               mem/old/         넘친 LOG 봉인본
               index.md         주제당 한 줄: topic|updated|aliases|결론
               me.md            반복해서 확인된 사용자 성향
               archive/<key>.*  원본 입력 파일 (수정하지 않음)
                    │
질문 ──/hhh──▶ index.md에서 주제 고르기 → STATE → 필요하면 LOG → archive
```

- **원본은 지우지 않는다.** 정제된 문서가 틀려도 archive의 원래 대화로 돌아갈 수 있다.
- **LOG 한 줄 = 사실 하나, 날짜 포함.** 파이프로 구분해서 XML이나 JSON보다 토큰이 적다. `D`는 결정, `L`은 시행착오에서 얻은 교훈.
- **쓰기 전에 검사한다.** 정제 작업은 모든 쓰기를 `verify.sh`로 확인한다. 기존 LOG 줄이나 별칭, index 주제가 빠지면 그 쓰기를 거부한다.
- **스킬 하나에 호출 최소.** 규칙을 스킬 파일 안에 넣어서 `/sss`는 저장 1번, `/hhh`는 보통 읽기 2번에 끝난다. 긴 대화에서는 도구를 한 번 부를 때마다 대화 전체가 다시 읽히기 때문이다.

## 준비물

- Claude 유료 요금제와 Claude Code (데스크톱 앱 또는 터미널)
- claude.ai에 연결된 Google Drive 커넥터
- GitHub 계정과 gh CLI 로그인 (정제 작업이 쓰는 검사 스크립트를 비공개 저장소에 둔다)

## 설치

1. 이 저장소를 내려받는다 (`git clone` 또는 Code > Download ZIP).
2. 그 폴더를 Claude Code로 열고 이렇게 입력한다: `INSTALL.md 읽고 그대로 설치해줘`
3. AI가 무엇을 만들지 먼저 보여 준다. 확인하고 승인한다.
4. 마지막에 AI가 알려 주는 zip을 Claude 채팅, Gemini 스킬 화면에 직접 올린다. 쓰지 않는 앱은 건너뛴다.

Gemini를 다른 Google 계정에서도 쓰면 설치 중에 말한다. Gemini는 다른 계정과 공유된 폴더에 저장하지 못하므로, 그 계정의 비공개 폴더에 저장하고 Apps Script 두 개(`templates/secondary/`)가 매일 새벽 본계정 inbox로 옮긴다.

## 파일

| 경로 | 내용 |
|---|---|
| `INSTALL.md` | 설치를 맡는 AI가 읽는 절차 |
| `fill.sh` | `templates/`의 `{{ID}}` 칸을 내 폴더 ID로 채운다 |
| `templates/drive/_sys/` | `contract.md`(파일 형식), `ingest.md`(주간 정제 절차) |
| `templates/skills/` | 앱별 `/sss`, `/hhh` 스킬 |
| `templates/secondary/` | 보조 계정용 Apps Script와 sss |
| `repo/` | 정제 작업용 비공개 저장소에 들어갈 `verify.sh`와 테스트 |

## 알아 둘 것

- 대화 내용이 내 Google Drive에 저장된다. `1_AI_Brain` 폴더는 공유하지 않는다.
- `/sss`는 비밀번호, 계좌·카드 번호, 주민등록번호, 집 주소, API 키를 적지 않는다. 그래도 저장 전에 대화에 민감한 내용이 없는지 스스로 확인한다.
- 주간 정제는 Claude 요금제 사용량을 쓴다. 추가 요금이 나가지 않게 claude.ai 설정에서 사용량 크레딧(종량 과금)이 꺼져 있는지 확인한다.
- 규칙을 바꾸면 Claude 채팅과 Gemini 스킬은 zip을 다시 올려야 한다.

## 라이선스

MIT
