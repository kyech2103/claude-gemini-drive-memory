# AI Brain update — instructions for Antigravity

The user asked you to update an existing AI Brain install. Talk to them in Korean, in plain words. Work from this folder.

rules:
- Never touch the user's records: `inbox`, `archive`, `mem`, `me.md`, `index.md`, `_status.md`, and `state.json`, `index.json`, `recent.json`, `archive.json` in `BRAIN_HOME`.
- Never overwrite a file the user edited. Show the difference and ask; merge only after approval.
- Back up every file before replacing it. Fill placeholders only with `fill.sh`.
- Never share `1_AI_Brain` or commit `ids.env` / `BRIDGE_TOKEN`.

## 1. Detect current version and `BRAIN_HOME`
1. Find `BRAIN_HOME`: prefer `~/.ai-brain` if `brain.py` exists there, else `~/.claude/brain` (v1.x default). Keep existing `BRAIN_HOME` so existing `state.json` and indices stay intact.
2. `OLD = VERSION` in `<BRAIN_HOME>/brain.py` (unknown if missing).
3. `git status --porcelain` must be empty, then `git pull --ff-only` and `git fetch --tags`.
4. `NEW = VERSION` in `templates/local/brain.py`. Equal → already up to date, stop.
5. `ids.env` missing → rebuild `BRAIN`, `BRAIN_HOME`, `SINCE`, and folder IDs from the installed files and show the user before proceeding.

## 2. Check v1.x → v2.0 migration (when `OLD` is `1.x` or unknown)
Explain clearly to the user and wait for a clear yes before proceeding:
- v2.0 moves weekly ingest **exclusively** to **Antigravity Cloud Automation (Remote Agents)** with `brain-bridge.gs` + deterministic Python `ops.py`.
- Existing `1_AI_Brain` folders and `contract.md` v1 data stay **100% unchanged** (`setupBrain()` reuses existing folder IDs and never overwrites existing `_status.md`, `index.md`, or `me.md`).
- Old Claude Code weekly trigger (`ai-brain-ingest`) should stay untouched **until** the first Antigravity Cloud **Run Now** completes with `result:ok`; only then disable the old Claude trigger.
- If `OLD` is `1.2.0` or older (or unknown), remove any leftover `brain.py recall` entry from `~/.claude/settings.json` (`hooks.UserPromptSubmit`) after backing it up, and remove `<BRAIN_HOME>/used`.
- If `OLD` is `1.2.0` or `1.3.0`, create `<BRAIN_HOME>/no-takeout` if another PC already imports Takeout, otherwise remind the user Takeout import is enabled.

## 3. Show changes & replace
Run `bash fill.sh ids.env <part>` for each changed part (`drive`, `skills`, `local`, `secondary`):

| Changed | Goes to |
|---|---|
| `templates/bridge/brain-bridge.gs` | Deploy in Apps Script (`setupBrain` → Web App), save `TMP_ID`, `SYS_ID`, `BRIDGE_TOKEN` in `ids.env`, verify with `python3 repo/ops.py ping` |
| `templates/local` | `<BRAIN_HOME>`: `brain.py` and `test_brain.py` only. Test on copies first before live `sync`; `python3 test_brain.py` must print `OK` and `last_run.txt` must end with `ok` |
| `templates/skills/antigravity` | `~/.gemini/config/skills/sss`, `hhh` |
| `templates/skills/claude-code` | `~/.claude/skills/sss`, `hhh` (only if installed) |
| `templates/drive/_sys` | Upload via `python3 repo/ops.py upload-sys out/drive/_sys/contract.md out/drive/_sys/ingest.md` |
| `repo` | Clone private `ai-brain-ops` to a temp folder, copy `repo/*`, run `bash test/verify_test.sh` and `python3 test/test_ops.py`, commit & push |
| `templates/skills/gemini`, `claude-chat` | User uploads updated zips from `out/upload/` |
| `templates/secondary` | User updates Apps Script / zip only if changed |

## 4. Cutover for v1.x → v2.0
1. In `antigravity.google.com`, attach `ai-brain-ops` to a Remote project, set `AI_BRAIN_BRIDGE_URL` and `AI_BRAIN_BRIDGE_TOKEN` under **Environment variables**, **AND** add a **Network secret** with `Allowed hosts: script.google.com, script.googleusercontent.com` (required for unattended cloud runs to reach Apps Script), then configure the weekly automation (`CRON_TZ=Asia/Seoul 0 5 * * 2`, model **Pro**) using the prompt in `INSTALL.md` step 5.
2. Trigger **Run Now** once and confirm `1_AI_Brain/_status.md` shows a fresh timestamp and `result:ok` (or expected `partial` with clear notes).
3. Once confirmed, disable the legacy Claude Code scheduled trigger (`ai-brain-ingest`).
4. Clean up temporary folders and summarize what changed, where backups live, and any manual steps left for the user.
