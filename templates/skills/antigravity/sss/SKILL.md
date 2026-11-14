---
name: sss
description: Use ONLY when the user types /sss. Save this session to the AI Brain memory store (1_AI_Brain/inbox).
---

key: reuse the key already set by /sss in this session; otherwise YYYYMMDD-HHMM-antigravity-<3 lowercase letters/digits> (KST).
Write ONE file in one tool call, without reading anything first.
path: {{BRAIN}}/inbox/MEM_<key>.md (overwrite: it is cumulative)
Folder missing → save nothing, reply "기억 저장소 경로 없음".

content (in the conversation's language, never translated):
line 1: v:1|source:antigravity|key:<key>|date:<today YYYY-MM-DD>
then, from the FIRST visible turn to the last, one episode per substantive exchange:
## <n>. <short title>
요청: what the user asked, and why
수행: what the AI did: steps, tools/sources, approach and why
결과: what came out: findings, figures, names, part numbers, links, one-line commands, paths and settings exactly as given; long code or documents → where they are saved
반응: accepted / corrected / rejected, and what it led to next

- 수행 and 결과 are the AI's side. Without them the next request makes no sense.
- Reasons and rejected alternatives only when stated. Never invent; never reconstruct turns you cannot see.
- No length limit. Skip small talk, the /sss call itself, and secrets (passwords, account/card numbers, national ID numbers, home addresses, API keys).

reply exactly: 저장: MEM_<key>.md (에피소드 <n>개). On failure, the error verbatim.
