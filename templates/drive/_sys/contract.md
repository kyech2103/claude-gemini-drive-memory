# contract v1 — the only definition of file formats

content_language (all files): same as the conversation. Never translate.

## Session key
- Local tool with a session ID: use it (Claude Code: ${CLAUDE_SESSION_ID}).
- Otherwise create it on the first /sss: YYYYMMDD-HHMM-<tool>-<3 lowercase letters/digits> (KST). Reuse it for the rest of the conversation.

## A. Capture file: inbox/MEM_<key>[.md]  — the work FLOW, not a list of facts
line 1: v:1|source:<tool>|key:<key>|date:<the day /sss ran, YYYY-MM-DD>
then one episode per substantive exchange, first to last:

## <n>. <short title>   (no date: the AI cannot see when past turns happened; order = n)
요청: what the user asked, and why (the context that led to it)
수행: what the AI actually did — steps, tools/sources used, analysis, approach chosen and why
결과: what came out — findings, numbers, key points; short items needed to redo it (one-line commands, paths, names, settings) exactly as given; long code or documents: where they are saved, not their content
반응: how the user reacted — accepted / corrected / rejected — and what that led to next

- No length limit. Completeness of the flow beats brevity.
- Reasons and rejected alternatives only when stated in the conversation. Never invent.
- Automatic capture (key <YYYYMMDD-HHMM>-auto-<conversation id>, written by brain.py): 요청 and 결과 only, verbatim, new turns only.
- Any format (txt/md/Google Doc), several files per key, empty files: all allowed. Ingest reads only inbox and absorbs them.

example:
v:1|source:claude-app|key:20261102-1430-claude-k3x|date:2026-11-02
## 1. 소셜 로그인 방식 선택
요청: 앱에 구글·카카오 로그인을 붙이고 싶음. 비용이 안 드는 방법을 원함
수행: Supabase Auth와 Firebase Auth를 무료 한도·카카오 지원 여부로 비교, 카카오는 커스텀 OIDC가 필요함을 확인
결과: Supabase Auth 추천(무료, 이미 DB로 사용 중). 설정 순서 4단계 제시
반응: Supabase로 결정. 카카오 콜백 오류가 나서 2번 에피소드로 이어짐
## 2. 카카오 콜백 오류 해결
요청: 카카오 로그인 후 redirect_uri mismatch 오류
수행: 콘솔 설정과 코드의 콜백 URL을 대조
결과: 끝 슬래시 차이가 원인. 수정 후 로그인 성공
반응: 해결 확인, 다음은 애플 로그인(미착수)

## archive/<key>.<YYYYMMDDHHMMSS>.md
- The processed input file itself, moved here and renamed, or a byte copy when the move is not allowed (key = from the input's filename, timestamp = its createdTime in UTC). Never merged, never changed.
- It keeps its original type: a Google Doc stays a Google Doc (locally a .gdoc that only the Drive connector can read).

## Line grammar (mem LOG and me.md only)
<date>|<key>|<type>|<content>[ <- <reason>][ | x:<rejected alternative>]
- date: YYYY-MM-DD or YYYY-MM. key: session key (= pointer to archive/<key>.*).
- type: D = decision/choice, L = lesson from a failure or trial-and-error, empty = other fact.
- "<- reason" and "x:" ONLY when stated in the source. One line = one fact. Never put "|" inside content (use "/").

## B. Topic file: mem/<topic>.md
---
aliases: [<Korean name>, <synonyms>, <English name>]
tags: [<domain>, <context>]
updated: <newest LOG date, YYYY-MM-DD>
---
# STATE
결론: ...
미해결: ...
(optional) 방법: ... / 산출물: ... / rel: [[topic]] [[topic]]
# LOG
<line grammar, date order>
- 결론, 미해결, 방법, 산출물, rel are literal keys. Keep them as written.
- <topic>: <domain>-<subject>, lowercase ascii letters/digits/hyphens. Korean names and synonyms go in aliases.
- A topic is a subject the user will come back to (a product, project, goal or decision area), not a single question. Name it by that subject.
- domain: reuse an existing one first (code = the user's own projects and tools they build, ai = AI services, plans, subscriptions and news, career, health, money, life, ...).
- STATE ≤ 15 lines (overwrite). LOG ≤ 30 lines (append only); overflow gets sealed. The full flow stays in archive.

## mem/old/<topic>.<YYYYMMDD>.md (sealed, never changed)
line 1: v:1|topic:<topic>|sealed:YYYY-MM-DD
line 2+: sealed LOG lines

## index.md (one line per mem topic, the map /hhh reads first)
line 1: v:1|updated:YYYY-MM-DD
line 2+: <topic>|<its updated>|<aliases, comma-separated>|<STATE 결론 in one line, ≤ 80 chars>
- Sorted by topic. Every mem topic has exactly one line. Never "|" inside a field.

## me.md
line 1: v:1|updated:YYYY-MM-DD
line 2+: [?]<claim>|근거:<topic>,<topic>|n:<evidence count>|last:YYYY-MM-DD
- ≤ 100 lines. Prefix the claim with "?" (hypothesis) when n < 3.

## _status.md
line 1: v:1|run:<ISO time>|result:<ok|partial|error>
line 2: processed:<n>|held:<n>|backlog:<n>|versions:<v1=n,...>
line 3+: - <target>: <reason>   (held / error list)
