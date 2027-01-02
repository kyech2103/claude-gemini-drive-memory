# Drive Memory for Gemini & Antigravity (v2.0)

**Gemini 유료 구독(Google AI Pro / Ultra)과 Antigravity 클라우드 자동화만으로 완전 자립 운영되는** 개인 AI 기억 저장소.
대화 기록을 내 Google Drive(`1_AI_Brain`)에 일반 텍스트 마크다운으로 모아 두고, 컴퓨터를 꺼 놓아도 매주 클라우드에서 자동 정제해 어느 앱에서든 다시 꺼내 쓴다.

(Antigravity, Gemini 앱 기본 지원. Claude Code · Claude 채팅을 함께 쓰는 경우에도 `/sss`, `/hhh` 및 자동 저장 수집 대상으로 그대로 연동된다.)

- **클라우드 자동 정제**: PC가 꺼져 있어도 매주 한 번 Antigravity 클라우드 자동화(Remote Agents)가 `inbox/`를 주제별 문서(`mem/`)로 정리한다.
- **결정론적 4단계 엔진 (`ops.py` + `verify.sh`)**: 목록화·중복 정리·날짜 정렬·30줄 `mem/old/` 봉인·`index.md` 재구성·검증·아카이빙은 100% Python 코드가 맡고, LLM은 의미 판단(사실 추출·주제 매핑·STATE 합성·성향 근거 판정)만 수행한다.
- **폴더 격리형 보안 브리지 (`brain-bridge.gs`)**: Apps Script 웹 앱으로 `1_AI_Brain` 내부만 접근 가능하게 격리해, 공용 Drive OAuth 쿼터 제한(403)과 무인 실행 권한 차단 문제를 없애고 외부 폴더 접근·영구 삭제를 원천 차단한다.
- **자동 저장 & 최소 호출 회상**: `brain.py` (LLM 호출 없음, 표준 라이브러리만 사용)가 대화를 자동 저장하고 `/hhh` 검색을 명령 1번(약 1초)으로 끝낸다.

## 구조

### 저장에서 정제까지

```mermaid
flowchart TD
    AG["Antigravity"] --> SYNC
    CC["Claude Code (선택)"] --> SYNC
    GC["Gemini 일반 챗"] -->|"Google Takeout 신청"| ZIP["Drive의 Takeout zip"] --> SYNC
    GT["Gemini 태스크"] -->|"Gemini 예약, 매일"| INBOX
    ANY["모든 앱"] -->|"/sss 또는 @sss"| INBOX
    SYNC["brain.py sync (15분마다)<br/>새 대화만 고르기 · 비밀 정보 지우기"] --> INBOX["inbox/<br/>새 대화"]
    INBOX --> BRIDGE["brain-bridge.gs<br/>1_AI_Brain 폴더 격리형 웹 앱"]
    BRIDGE --> S1["1단계: Prepare (ops.py)<br/>중복/임시 정리 · 다운로드 · 헤더 파싱 · 배치 분할"]
    S1 --> S2["2단계: Semantic Merge (Antigravity Pro)<br/>사실 추출 · 주제 매핑 · STATE 합성 · me 근거 판정"]
    S2 --> S3["3단계: Build & Verify (ops.py + verify.sh)<br/>LOG 정렬 · 30줄 봉인 · index 재생성 · 무결성 검증"]
    S3 -->|"통과"| S4["4단계: Atomic Commit (ops.py → Bridge)<br/>제자리 갱신 · inbox→archive 이동 · _status 집계"]
    S3 -->|"실패 키만 격리"| HOLD["held 기록 후 다음 실행에서 재시도"]
```

### 다시 꺼내기

```mermaid
flowchart LR
    H["/hhh 질문"] --> F["brain.py find (명령 1번, ~1초)<br/>주제 결론 + 최근 대화 + 지난 대화 원문"] --> ANS["답변"]
    Q["그냥 질문"] -->|"기억을 넣지 않음"| ANS
```

| 폴더·파일 | 내용 |
|---|---|
| `inbox/MEM_<key>.md` | 아직 정리하지 않은 대화 |
| `mem/<topic>.md` | `STATE`(현재 결론) + `LOG`(`날짜\|키\|유형\|내용`, 최대 30줄) |
| `mem/old/` | 30줄을 넘긴 오래된 `LOG` 봉인본 |
| `index.md` | 주제당 한 줄: `topic\|updated\|aliases\|결론` (`ops.py`가 100% 자동 재생성) |
| `me.md` | 반복해서 확인된 사용자 성향 (최대 100줄, 근거 3회 미만은 `?` 접두사) |
| `archive/<key>.*` | 원본 입력 파일 (수정하지 않음). 이동이 막힌 파일은 사본으로 보존 |
| `_sys/contract.md`, `_sys/ingest.md` | 파일 형식 정본(v1 호환) 및 v2 주간 정제 절차 |

## 기존 v1 (Claude Code 예약) 대비 바뀐 점

- **Claude 구독 불필요**: 주간 정제가 **Gemini 유료 구독(Google AI Pro / Ultra) + Antigravity 클라우드 자동화**로 단일 통일되었다.
- **오류 구조적 제거**: LLM이 Drive API 호출·정렬·봉인·`index.md`·카운트를 직접 하지 않고 `ops.py`가 결정론적으로 처리한다. 검증 실패 토픽은 문제 키만 격리하고 나머지 통과 토픽은 정상 커밋한다.
- **안정성·보안 강화**: Antigravity 공용 `gdrive` OAuth 쿼터(403) 대신 본인 계정의 Apps Script 브리지를 사용한다. `file.setContent()` 제자리 갱신으로 `(1).md` 중복이 생기지 않고, `file.moveTo()` 성공 뒤 이름을 바꿔 이동 실패 시 원본 이름이 깨지지 않는다.
- **데이터 포맷 100% 호환**: `contract.md` v1 형식을 그대로 유지하므로 기존 `1_AI_Brain` 데이터와 `/hhh` 검색은 변환 없이 그대로 작동한다.

## 자동 저장

| 어디서 나눈 대화 | 저장 방법 |
|---|---|
| Antigravity, Claude Code | 자동 (`brain.py sync`, 30분 이상 조용하면 저장 · 이어서 하면 그날 파일에 덧붙임) |
| Gemini 태스크 모드 | Gemini 예약으로 매일 (선택, `templates/local/gemini_daily_prompt.txt`) |
| Gemini 일반 챗 | Google Takeout 신청 시 자동 처리, 급하면 `@sss` |
| Claude 채팅 (선택) | `/sss` |

- 하루 경계는 새벽 4시(KST). 화요일 5시 정제 도중 파일이 바뀌지 않도록 4~6시 작업은 별도 파일로 만든다.
- 같은 Drive를 쓰는 PC가 여러 대면 한 대에서만 Takeout을 가져온다. 나머지 PC에는 `<BRAIN_HOME>/no-takeout` 빈 파일을 만든다.

## 준비물

- **Google AI Pro 또는 Google AI Ultra 개인 구독** (Antigravity 클라우드 자동화용)
- **GitHub 계정 및 `gh` CLI 로그인** (정제 엔진 `ops.py`·`verify.sh`를 비공개 저장소 `ai-brain-ops`에 둔다)
- **Python 3.12 이상 및 PC용 Google Drive** (로컬 자동 저장과 빠른 `/hhh`를 쓸 경우)

> Claude 구독과 `claude.ai` Google Drive 커넥터는 더 이상 필요하지 않다.

## 설치

1. 이 저장소를 내려받는다 (`git clone` 또는 Code > Download ZIP).
2. 그 폴더를 **Antigravity**로 열고 이렇게 입력한다: `INSTALL.md 읽고 그대로 설치해줘`
3. AI가 `brain-bridge.gs` 배포, `ids.env`, 비공개 저장소(`ai-brain-ops`), Antigravity 클라우드 자동화 설정을 순서대로 안내·실행한다.
4. 마지막에 알려 주는 zip을 Gemini 스킬 화면(필요 시 Claude 채팅 포함)에 직접 올린다.

기존 v1.x(Claude Code 예약) 사용자는 `UPDATE.md 읽고 업데이트해줘`로 데이터 손실 없이 v2.0으로 전환한다.

## 새 버전 알림

자동 저장을 쓰면 `brain.py`가 하루 한 번 GitHub에 새 정식 버전이 있는지 확인하고, 있으면 그날 첫 `/hhh` 답변 끝에 한 줄로 알려 준다. 저절로 바뀌지는 않는다.
끄려면 환경 변수 `NO_UPDATE_NOTIFIER=1`을 설정한다.

## 파일

| 경로 | 내용 |
|---|---|
| `INSTALL.md` | Antigravity 설치 절차 (단일 표준) |
| `UPDATE.md` | v1.x → v2.0 및 마이너 업데이트 절차 |
| `fill.sh` | `templates/`의 `{{KEY}}`를 `ids.env` 값으로 채워 `out/` 생성 |
| `templates/bridge/brain-bridge.gs` | `1_AI_Brain` 폴더 격리형 Apps Script 웹 앱 |
| `templates/drive/_sys/` | `contract.md`(파일 형식 v1), `ingest.md`(정제 절차 v2) |
| `templates/local/` | `brain.py`, `test_brain.py`, `gemini_daily_prompt.txt` |
| `templates/skills/` | 앱별 `/sss`, `/hhh` 스킬 (antigravity, gemini, claude-code, claude-chat) |
| `templates/secondary/` | 보조 계정용 중계 스크립트와 sss 스킬 |
| `repo/` | 비공개 `ai-brain-ops` 저장소에 들어갈 `ops.py`, `verify.sh`, `ingest.md`, 테스트 |

## 알아 둘 것

- 대화 내용이 내 Google Drive에 저장된다. `1_AI_Brain` 폴더는 공유하지 않는다.
- `brain-bridge.gs` 배포 시 URL은 "모든 사용자" 접근으로 열리지만, `BRIDGE_TOKEN`(256-bit 랜덤, 상수 시간 비교) 없이는 어떤 요청도 거부되며 접근 범위도 `1_AI_Brain` 내부로 물리적으로 제한된다.
- 자동 저장(`brain.py`)과 `/sss`는 비밀번호·API 키·주민번호·카드번호·계좌번호·주소를 지우지만, 모든 형태를 완벽히 잡지는 못한다.
- 주간 정제는 Antigravity 클라우드 자동화 할당량(Pro/Ultra)을 사용한다.

## 라이선스

[Apache License 2.0](LICENSE)
