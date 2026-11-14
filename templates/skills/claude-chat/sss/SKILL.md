---
name: sss
description: Use ONLY when the user's message starts with "/sss". Save this conversation's work flow to the AI Brain memory store (Google Drive 1_AI_Brain/inbox) as a contract v1 file. Do not use for ordinary messages that merely mention saving.
---

# /sss (Claude chat) v1

rules:
- Create exactly 1 new file. Never read or modify existing files.
- content_language: same as the conversation. Never translate.
- Reasons and rejected alternatives only when stated in the conversation. Never invent.

what to write:
- Walk the conversation from the FIRST turn to the last. One episode per substantive exchange.
- 수행 and 결과 are the AI's side: record what the AI did and produced, not only what the user said. Without them the user's next turn makes no sense.
- 반응 links each episode to the next: why the user asked what came next.
- Test: a future AI that never saw this conversation can follow how the work unfolded and continue it.
- No length limit. Never compress the flow to save space.
- Earlier turns no longer visible (compacted or truncated): write only what you can see. Never reconstruct them.
- Drop: small talk, greetings, the /sss call itself, secrets (passwords, account/card numbers, national ID numbers, home addresses, API keys).

key: reuse the key already set by /sss in this conversation; otherwise create YYYYMMDD-HHMM-claude-<3 lowercase letters/digits> (KST).

file content:
line 1: v:1|source:claude-app|key:<key>|date:<today YYYY-MM-DD>
then episodes:
## <n>. <short title>   (no date: you cannot see when past turns happened; order = n)
요청: what the user asked, and why (the context that led to it)
수행: what the AI actually did — steps, tools/sources, analysis, approach chosen and why
결과: what came out — findings, numbers, key points; short items needed to redo it (one-line commands, paths, names, settings) exactly as given; long code or documents: where they are saved, not their content
반응: how the user reacted — accepted / corrected / rejected — and what that led to next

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

save — create_file:
  title: MEM_<key>.md
  textContent: <file content>
  contentMimeType: text/plain
  disableConversionToGoogleType: true
  parentId: {{INBOX_ID}}   (= 1_AI_Brain/inbox)

reply with exactly one line: 저장: MEM_<key>.md (에피소드 <n>개). On failure, report the error verbatim.
