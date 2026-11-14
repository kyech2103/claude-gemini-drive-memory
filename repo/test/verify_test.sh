#!/usr/bin/env bash
# verify.sh 자체 검사 + 정제 드라이런. 입력은 실제 시험에서 관찰한 앱 출력을 재현한 것.
set -u
cd "$(dirname "$0")"
V=../verify.sh
D=$(mktemp -d); trap 'rm -rf "$D"' EXIT
K=20261102-1757-gemini-k3x
pass=0; bad=0
expect() { want=$1; shift; out=$(bash "$V" "$@" 2>&1); got=OK; [ "${out#FAIL}" != "$out" ] && got=FAIL
  [ "$got" = FAIL ] && echo "  ${out%%$'\n'*}"
  if [ "$got" = "$want" ]; then pass=$((pass+1)); else bad=$((bad+1)); echo "MISMATCH want=$want: $* -> $out"; fi; }

# --- 빈 파일 ---
: > $D/in_empty.txt

# --- 정제 결과 mem: 기존 파일 + 새 줄(L→D 재분류, 같은 사실 1번만) ---
cat > $D/mem_old.md <<'EOF'
---
aliases: [식단, 점심메뉴, diet]
tags: [health]
---
# STATE
결론: 점심은 전날과 겹치지 않게 고름
미해결: 없음
# LOG
2026-10-30|20261030-1200-claude-a1b|D|점심 제육볶음 <- 단백질
EOF
cat > $D/mem_new.md <<EOF
---
aliases: [식단, 점심메뉴, diet, 저녁메뉴]
tags: [health]
---
# STATE
결론: 점심은 전날과 겹치지 않게, 운동한 날 저녁은 닭가슴살 샐러드
미해결: 없음
# LOG
2026-10-30|20261030-1200-claude-a1b|D|점심 제육볶음 <- 단백질
2026-11-02|$K|D|김치찌개로 정함 <- 어제 돈까스를 먹어서 | x:돈까스
2026-11-02|$K|D|닭가슴살 샐러드로 정함 <- 운동 후라
EOF
grep -v '제육볶음' $D/mem_new.md > $D/mem_lost_line.md
sed 's/, diet//' $D/mem_new.md > $D/mem_lost_alias.md
tail -n +2 $D/mem_new.md > $D/mem_no_fm.md

expect OK   mem $D/mem_new.md $D/mem_old.md
# 커넥터로 읽은 옛 파일(실측 형태: 이스케이프 + 끝 공백 2칸)과 비교해도 같은 결과여야 함
sed -e 's/^---$/\\---/' -e 's/\[/\\[/g; s/\]/\\]/g; s/^# /\\# /; s/<-/\\<-/g; s/$/  /' $D/mem_old.md > $D/mem_old_conn.md
expect OK   mem $D/mem_new.md $D/mem_old_conn.md
expect FAIL mem $D/mem_lost_alias.md $D/mem_old_conn.md
expect FAIL mem $D/mem_lost_line.md $D/mem_old.md
expect FAIL mem $D/mem_lost_alias.md $D/mem_old.md
expect FAIL mem $D/mem_no_fm.md

# --- LOG 30줄 상한과 봉인 ---
{ printf -- '---\naliases: [x]\ntags: [t]\n---\n# STATE\n결론: a\n미해결: 없음\n# LOG\n'
  for i in $(seq -w 1 31); do echo "2026-10-$i|k$i||사실 $i"; done; } > $D/long_old.md
{ printf 'v:1|topic:t|sealed:2026-11-03\n'; head -n 10 $D/long_old.md | tail -n 2; } > $D/sealed.md   # 01·02 봉인
{ head -n 8 $D/long_old.md; tail -n 29 $D/long_old.md; echo "2026-11-02|k32||사실 32"; } > $D/long_new.md
{ head -n 8 $D/long_old.md; tail -n 28 $D/long_old.md; echo "2026-11-02|k32||사실 32"; } > $D/long_new_lost.md

expect FAIL mem $D/long_old.md                       # 31줄
expect OK   mem $D/long_new.md $D/long_old.md $D/sealed.md
expect FAIL mem $D/long_new.md $D/long_old.md        # 봉인 파일 빠지면 유실
expect FAIL mem $D/long_new_lost.md $D/long_old.md $D/sealed.md

# --- me.md ---
printf 'v:1|updated:2026-11-03\n?운동한 날 저녁은 고단백|근거:health-diet|n:1|last:2026-11-02\n' > $D/me.md
expect OK   me $D/me.md
expect FAIL me $D/in_empty.txt

# --- index.md: 헤더, 줄 문법(주제|날짜|별칭|요약), 기존 주제 유실 금지 ---
printf 'v:1|updated:2026-11-02
health-diet|2026-10-30|식단, 점심메뉴|점심은 전날과 겹치지 않게
' > $D/idx_old.md
printf 'v:1|updated:2026-11-02
health-diet|2026-11-02|식단, 점심메뉴, 저녁메뉴|운동한 날 저녁은 닭가슴살
code-x|2026-11-02||새 주제
' > $D/idx_new.md
printf 'v:1|updated:2026-11-02
code-x|2026-11-02||새 주제
' > $D/idx_lost.md
printf 'v:1|updated:2026-11-02
health-diet|11월|식단|요약
' > $D/idx_bad.md
sed -e 's/$/  /' -e 's/_/\_/g' $D/idx_old.md > $D/idx_old_conn.md
expect OK   index $D/idx_new.md $D/idx_old.md
expect OK   index $D/idx_new.md $D/idx_old_conn.md
expect FAIL index $D/idx_lost.md $D/idx_old.md
expect FAIL index $D/idx_bad.md

echo "pass=$pass fail=$bad"; [ $bad -eq 0 ]
