# Drive Memory for Claude & Gemini

Claude와 Gemini에서 나눈 대화를 **내 Google Drive**에 모아 두고, 어느 쪽에서든 다시 꺼내 쓰는 개인 기억 저장소.
(Claude Code, Claude 채팅, Gemini 앱, Antigravity 지원. 설치하면 Drive에 `1_AI_Brain` 폴더가 생긴다.)

- **자동 저장**: Claude Code와 Antigravity 대화는 끝나면 저절로 저장된다
- **자동 회상**: Claude Code에서 질문하면 관련 기억이 함께 전달된다
- `/sss` 지금 대화를 바로 저장한다 (Claude Code, Claude 채팅, Gemini, Antigravity)
- `/hhh 질문` 저장된 기록에서 찾아 답한다
- 매주 한 번 클라우드 예약 작업이 저장분을 주제별 문서로 정리한다

서버, 데이터베이스, 벡터 검색, 추가 요금이 없다. 저장소는 Google Drive의 일반 텍스트 파일이다. 자동 저장과 자동 회상은 LLM을 부르지 않는 파이썬 파일 하나(`brain.py`, 외부 패키지 없음)가 맡는다.

## 구조

### 저장에서 정리까지

```mermaid
flowchart TD
    CC["Claude Code"] --> SYNC
    AG["Antigravity"] --> SYNC
    GC["Gemini 챗"] -->|"Google Takeout 신청"| ZIP["Drive의 Takeout zip"] --> SYNC
    GT["Gemini 태스크"] -->|"Gemini 예약, 매일"| INBOX
    ANY["모든 앱"] -->|"/sss 직접 저장"| INBOX
    SYNC["brain.py sync, 15분마다<br/>새 대화만 고르기 · 비밀 정보 지우기"] --> INBOX["inbox/<br/>새 대화"]
    INBOX --> INGEST["주간 정제<br/>Claude Code 클라우드 예약 작업"]
    INGEST --> CHECK{"verify.sh<br/>빠진 내용 없음?"}
    CHECK -->|"통과"| MEM["mem/ 주제별 결론과 기록<br/>index.md · me.md"]
    CHECK -->|"실패"| HOLD["쓰기 거부, _status.md에 기록"]
    INGEST --> ARC["archive/<br/>원본 그대로"]
```

### 다시 꺼내기

```mermaid
flowchart LR
    Q["Claude Code에 질문"] --> HOOK["brain.py recall<br/>UserPromptSubmit 훅"]
    IDX["로컬 색인 (index.json + recent.json)<br/>mem/ · 미정제 inbox/ 15분마다 갱신"] --> HOOK
    HOOK -->|"확신 높음"| ADD["관련 주제 최대 2개 +<br/>저확신 한 줄 힌트 · 후보 목록"] --> ANS["답변"]
    HOOK -->|"기준 미만"| ANS
    H["/hhh 질문"] --> F["brain.py find (명령 1번, ~1초)<br/>주제 결론 + 미정제 최근 대화"] --> ANS
```

| 폴더·파일 | 내용 |
|---|---|
| `inbox/MEM_<key>.md` | 아직 정리하지 않은 대화 |
| `mem/<topic>.md` | STATE(현재 결론) + LOG(날짜\|키\|유형\|내용, 30줄) |
| `mem/old/` | 넘친 LOG 봉인본 |
| `index.md` | 주제당 한 줄: topic\|updated\|aliases\|결론 |
| `me.md` | 반복해서 확인된 사용자 성향 |
| `archive/<key>.*` | 원본 입력 파일 (수정하지 않음) |

- **원본은 지우지 않는다.** 정제된 문서가 틀려도 archive의 원래 대화로 돌아갈 수 있다.
- **LOG 한 줄 = 사실 하나, 날짜 포함.** 파이프로 구분해서 XML이나 JSON보다 토큰이 적다. `D`는 결정, `L`은 시행착오에서 얻은 교훈.
- **쓰기 전에 검사한다.** 정제 작업은 모든 쓰기를 `verify.sh`로 확인한다. 기존 LOG 줄이나 별칭, index 주제가 빠지면 그 쓰기를 거부한다.
- **스킬 하나에 호출 최소.** 규칙을 스킬 파일 안에 넣어서 `/sss`는 저장 1번, `/hhh`는 `brain.py find` 명령 1번(약 1초)에 끝난다. 긴 대화에서는 도구를 한 번 부를 때마다 대화 전체가 다시 읽히기 때문이다.

## 자동 저장과 회상

| 어디서 나눈 대화 | 저장 방법 |
|---|---|
| Claude Code, Antigravity | 자동. 30분 동안 조용하면 저장하고, 이어서 하면 그날 파일 뒤에 붙인다 |
| Gemini 태스크 모드 | Gemini 예약으로 매일 (선택) |
| Gemini 일반 챗 | Google Takeout을 신청하면 도착한 파일을 자동 처리, 급하면 `@sss` |
| Claude 채팅 | `/sss` |

- 한 대화는 하루에 파일 하나다. 하루는 새벽 4시(한국 시간)에 바뀐다. 화요일 5시 정제가 읽는 파일이 도중에 바뀌지 않도록 4~6시에 한 작업은 파일을 따로 만든다.
- 이어하기나 포크로 복사된 대화, `/sss`로 이미 저장한 구간은 다시 저장하지 않는다.
- 회상은 단어 일치 점수(BM25)와 별칭으로 주제를 고른다. 개발자의 실제 기록 197건으로 채점했을 때 92%에서 작동했고, 그중 91%에서 상위 2개 안에 맞는 주제가 있었다. 질문이 나온 기록 자신은 빼고 채점했지만 별칭은 남아 있어서 실제보다 조금 높을 수 있다.
- 확신이 낮은 주제는 전문 대신 한 줄 힌트로만 붙고, 아직 정리되지 않은 최근 대화(`recent.json`)도 따로 찾아 알려 준다. 두 창이 동시에 저장해도 안전하도록 PID별 임시 파일과 재시도를 쓴다.
- 질문 하나에 0.4초쯤 걸리고 도구 호출은 없다. 한 세션에 같은 주제는 한 번만 넣는다.

### Gemini 대화 모으기

Gemini 예약 작업은 태스크 모드 대화만 볼 수 있고 일반 챗은 보지 못한다. 일반 챗은 Google의 공식 내보내기로 모은다.

1. [Google Takeout의 내 활동](https://takeout.google.com/settings/takeout/custom/my_activity)을 연다.
2. "모든 활동 데이터 포함됨"에서 **Gemini 앱**만 남기고, "여러 형식"에서 활동 기록을 **JSON**으로 바꾼다.
3. 다음 단계에서 대상을 **드라이브에 추가**로 고르고 내보내기를 만든다. 1년 동안 매달 자동으로 내보내게 할 수도 있다.
4. zip이 Drive의 `Takeout` 폴더에 도착하면 `brain.py`가 새 대화만 골라 inbox에 넣는다.

> Takeout 처리는 예시 데이터로만 시험했다. 실제 내보내기 파일로는 아직 확인하지 않았다.

## 준비물

- Claude 유료 요금제와 Claude Code (데스크톱 앱 또는 터미널)
- claude.ai에 연결된 Google Drive 커넥터
- 자동 저장·회상을 쓰려면 Python 3.12 이상과 PC용 Google Drive (없으면 `/sss`, `/hhh`만 쓴다)
- GitHub 계정과 gh CLI 로그인 (정제 작업이 쓰는 검사 스크립트를 비공개 저장소에 둔다)

## 설치

1. 이 저장소를 내려받는다 (`git clone` 또는 Code > Download ZIP).
2. 그 폴더를 Claude Code로 열고 이렇게 입력한다: `INSTALL.md 읽고 그대로 설치해줘`
3. AI가 무엇을 만들지 먼저 보여 준다. 확인하고 승인한다.
4. 마지막에 AI가 알려 주는 zip을 Claude 채팅, Gemini 스킬 화면에 직접 올린다. 쓰지 않는 앱은 건너뛴다.

Gemini를 다른 Google 계정에서도 쓰면 설치 중에 말한다. Gemini는 다른 계정과 공유된 폴더에 저장하지 못하므로, 그 계정의 비공개 폴더에 저장하고 Apps Script 두 개(`templates/secondary/`)가 매일 새벽 본계정 inbox로 옮긴다.

## 새 버전 알림

자동 저장을 쓰면 `brain.py`가 하루 한 번 GitHub에 새 정식 버전이 있는지 묻는다. 있으면 Claude Code가 그날 첫 답변 끝에 한 줄로 알려 준다. 저절로 바뀌지는 않는다.

받는 방법: 설치할 때 쓴 폴더를 Claude Code로 열고 `UPDATE.md 읽고 업데이트해줘`라고 입력한다. 바뀐 부분만 골라 백업하고 바꾸며, 저장된 기록과 직접 고친 파일은 덮어쓰지 않는다. 폴더에 있는 `ids.env`가 필요하므로 설치 뒤에도 폴더를 지우지 않는다.

- GitHub에는 버전 번호만 묻고 대화 내용은 보내지 않는다. 끄려면 환경 변수 `NO_UPDATE_NOTIFIER=1`을 설정한다.
- 자동 저장 없이 `/sss`, `/hhh`만 쓰면 알림이 없다. GitHub에서 이 저장소의 **Watch > Custom > Releases**를 켜면 메일로 받을 수 있다.
- v1.0.0 전에 설치했다면 알림 기능이 없다. 폴더에서 `git pull`을 한 번 하고 위와 같이 업데이트한다.
- `UPDATE.md` 절차는 문서로만 써 두었고, 실제 설치본을 처음부터 끝까지 업데이트해 본 적은 아직 없다.

새 버전을 낼 때는 `templates/local/brain.py`의 `VERSION`을 올려 푸시한 뒤, 같은 숫자의 태그(예: `v1.1.0`)로 GitHub Release를 만든다. Release를 만들어야 알림이 간다.

## 파일

| 경로 | 내용 |
|---|---|
| `INSTALL.md` | 설치를 맡는 AI가 읽는 절차 |
| `UPDATE.md` | 업데이트를 맡는 AI가 읽는 절차 |
| `fill.sh` | `templates/`의 `{{ID}}` 칸을 내 폴더 ID로 채운다 |
| `templates/drive/_sys/` | `contract.md`(파일 형식), `ingest.md`(주간 정제 절차) |
| `templates/skills/` | 앱별 `/sss`, `/hhh` 스킬 |
| `templates/local/` | 자동 저장·회상 `brain.py`와 테스트, Gemini 예약에 붙여 넣을 지시문 |
| `templates/secondary/` | 보조 계정용 Apps Script와 sss |
| `repo/` | 정제 작업용 비공개 저장소에 들어갈 `verify.sh`와 테스트 |

## 알아 둘 것

- 대화 내용이 내 Google Drive에 저장된다. `1_AI_Brain` 폴더는 공유하지 않는다.
- `/sss`는 비밀번호, 계좌·카드 번호, 주민등록번호, 집 주소, API 키를 적지 않는다. 그래도 저장 전에 대화에 민감한 내용이 없는지 스스로 확인한다.
- 자동 저장은 비밀번호, API 키, 주민등록번호, 카드·계좌번호, 도로명 주소를 정규식으로 지운다. 모든 형태를 잡지는 못한다. 끄려면 예약 작업 `AI-Brain-sync`와 `settings.json`의 `UserPromptSubmit` 훅을 지운다.
- 주간 정제는 Claude 요금제 사용량을 쓴다. 추가 요금이 나가지 않게 claude.ai 설정에서 사용량 크레딧(종량 과금)이 꺼져 있는지 확인한다.
- 규칙을 바꾸면 Claude 채팅과 Gemini 스킬은 zip을 다시 올려야 한다.

## 라이선스

[Apache License 2.0](LICENSE)
