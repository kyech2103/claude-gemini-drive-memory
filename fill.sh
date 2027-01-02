#!/usr/bin/env bash
# fill.sh ids.env drive|skills|local|secondary: templates/<part>의 {{KEY}}를 ids.env 값으로 채워 out/<part>에 넣는다. 못 채운 칸이 있으면 실패한다
set -eu
cd "$(dirname "$0")"
env=$1; part=$2
[ -d "templates/$part" ] || { echo "FAIL: usage: fill.sh ids.env drive|skills|local|secondary"; exit 1; }
args=()
has_brain_home=0
while IFS='=' read -r k v; do
  [ -n "$k" ] || continue
  [ "$k" = "BRAIN_HOME" ] && has_brain_home=1
  case $v in *[\|\&\\]*) echo "FAIL: 쓸 수 없는 문자: $k"; exit 1 ;; esac
  args+=(-e "s|{{$k}}|$v|g")
done < <(tr -d '\r' < "$env")
if [ "$has_brain_home" -eq 0 ]; then
  args+=(-e "s|{{BRAIN_HOME}}|\$HOME/.ai-brain|g")
fi

mkdir -p out; rm -rf "out/$part"; cp -r "templates/$part" "out/$part"
find "out/$part" -type f | while IFS= read -r f; do
  sed "${args[@]}" "$f" > "$f.tmp" && mv "$f.tmp" "$f"
done
if grep -rl '{{' "out/$part"; then echo "FAIL: 못 채운 칸이 있음"; exit 1; fi

mkzip() { # mkzip <부모 폴더> <스킬 이름> <zip 이름>: Gemini와 claude.ai는 <이름>/SKILL.md 구조의 zip을 받는다
  ( here=$PWD; cd "$1"
    if command -v zip >/dev/null; then zip -qr "$here/out/upload/$3" "$2"
    elif [ -x "${SYSTEMROOT:-/none}/System32/tar.exe" ]; then "$SYSTEMROOT/System32/tar.exe" -a -cf "$3" "$2" && mv "$3" "$here/out/upload/$3"
    else python3 -m zipfile -c "$here/out/upload/$3" "$2"; fi )
  [ -s "out/upload/$3" ] || { echo "FAIL: zip 생성 실패: $3"; exit 1; }
}
if [ "$part" = skills ]; then
  rm -rf out/upload; mkdir -p out/upload
  mkzip out/skills/claude-chat sss claude-chat-sss.zip
  mkzip out/skills/claude-chat hhh claude-chat-hhh.zip
  mkzip out/skills/gemini hhh gemini-hhh.zip
  mkzip out/skills/gemini sss gemini-sss.zip
fi
if [ "$part" = secondary ]; then
  mkdir -p out/upload; rm -f out/upload/gemini-sss-secondary.zip
  mkzip out/secondary sss gemini-sss-secondary.zip
fi
echo OK
