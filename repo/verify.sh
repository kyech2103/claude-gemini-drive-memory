#!/usr/bin/env bash
# verify.sh v1: 1_AI_Brain 교체 쓰기 전 검사. 통과하면 OK, 실패하면 "FAIL: 사유"와 exit 1
# 사용: verify.sh mem NEW [OLD [SEALED]] | verify.sh me NEW | verify.sh index NEW [OLD]
set -u
export LC_ALL=C
fail() { echo "FAIL: $*"; exit 1; }
# 커넥터가 읽어 준 텍스트는 마크다운 이스케이프(\# \[ \_ \<)와 끝 공백이 붙어 있으므로 원문으로 되돌린다
# Gemini가 줄바꿈 없이 한 문단으로 저장한 경우도 있어서, "공백+날짜|"마다 줄을 나눈다(줄 문법 내용에는 |가 금지라 안전)
txt() { [ -f "$1" ] && tr -d '\r' < "$1" | sed -e 's/[[:space:]]*$//' -e 's/\\\([[:punct:]]\)/\1/g' | sed -E 's/[[:space:]]+([0-9]{4}-[0-9]{2}(-[0-9]{2})?\|)/\n\1/g'; }
lines() { txt "$1" | grep -E '^[0-9]{4}-[0-9]{2}(-[0-9]{2})?\|' | sort -u; }
# 같은 사실 = 날짜|키|내용 (유형 칸 무시)
facts() { lines "$1" | awk -F'|' 'BEGIN{OFS="|"}{$3=""; print}' | sort -u; }
listfield() { txt "$2" | sed -n "s/^$1:[[:space:]]*\[\(.*\)\][[:space:]]*$/\1/p" | tr ',' '\n' | sed 's/^ *//;s/ *$//' | grep . | sort -u; }
section() { txt "$2" | awk -v s="# $1" '$0==s{f=1;next} /^# /{f=0} f && NF'; }

kind=${1:-}; new=${2:-}
[ -n "$kind" ] && [ -n "$new" ] || fail "usage"
shift 2
[ -s "$new" ] || fail "빈 파일: $new"
case $kind in
  mem)
    [ "$(txt "$new" | head -1)" = "---" ] || fail "frontmatter 없음"
    txt "$new" | grep -q '^aliases:' || fail "aliases 없음"
    [ "$(section STATE "$new" | wc -l)" -le 15 ] || fail "STATE 15줄 초과"
    [ "$(section LOG "$new" | wc -l)" -le 30 ] || fail "LOG 30줄 초과"
    if [ $# -ge 1 ]; then
      lost=$(comm -23 <(facts "$1") <(cat <(facts "$new") <(facts "${2:-/dev/null}") | sort -u))
      [ -z "$lost" ] || fail "LOG 줄 유실: $lost"
      for k in aliases tags; do
        lost=$(comm -23 <(listfield "$k" "$1") <(listfield "$k" "$new"))
        [ -z "$lost" ] || fail "$k 유실: $lost"
      done
    fi ;;
  me)
    txt "$new" | head -1 | grep -q '^v:1|' || fail "me.md 헤더 없음"
    [ "$(txt "$new" | grep -c .)" -le 101 ] || fail "me.md 100줄 초과" ;;
  index)
    txt "$new" | head -1 | grep -q '^v:1|' || fail "index.md 헤더 없음"
    bad=$(txt "$new" | tail -n +2 | grep . | grep -vE '^[a-z0-9-]+\|[0-9]{4}-[0-9]{2}-[0-9]{2}\|[^|]*\|[^|]+$' | head -1)
    [ -z "$bad" ] || fail "index 줄 문법: $bad"
    if [ $# -ge 1 ]; then
      topics() { txt "$1" | tail -n +2 | cut -d'|' -f1 | grep . | sort -u; }
      lost=$(comm -23 <(topics "$1") <(topics "$new"))
      [ -z "$lost" ] || fail "index 주제 유실: $lost"
    fi ;;
  *) fail "알 수 없는 종류: $kind" ;;
esac
echo OK
