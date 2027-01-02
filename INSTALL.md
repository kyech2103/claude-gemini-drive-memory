# AI Brain v2.0 install — instructions for Antigravity

The user asked you to install AI Brain v2.0 (Gemini + Antigravity Cloud Automation). Talk to them in Korean, in plain words. Work from this folder.

rules:
- Never overwrite anything that already exists. Stop and ask.
- Never share `1_AI_Brain` with anyone. It stays private.
- Secrets, logins, and Apps Script deployment are the user's: when one is missing, tell them the exact steps and wait.
- Copy file contents exactly. Fill placeholders only with `fill.sh`, never by hand.
- Never commit `ids.env`, `BRIDGE_TOKEN`, or `out/`.

## 0. Check, then ask once
1. `gh auth status` OK? No → tell the user to install `gh` and run `gh auth login`. Stop.
2. `python3 --version` (or `python --version`) is 3.12+ and `bash` works? No → tell the user what to install. Stop.
3. `gh repo view ai-brain-ops` succeeds → stop and ask for another repo name.
4. Local Drive folder: check `G:/내 드라이브`, `G:/My Drive`, `~/Google Drive/My Drive`, `~/Library/CloudStorage/GoogleDrive-*/My Drive`. `BRAIN = <found>/1_AI_Brain`, or `none`.
5. `BRAIN_HOME`: if `~/.claude/brain` already exists (v1 user), keep `~/.claude/brain` (or suggest `UPDATE.md`); otherwise set `BRAIN_HOME=$HOME/.ai-brain`.
6. Ask: will they also save from Gemini on a second Google account? Yes → ask for that account's email (`SECONDARY_EMAIL`).
7. Show the user what will be set up:
   - Apps Script Web App (`brain-bridge.gs`) inside their Google account (creates/reuses `1_AI_Brain` + subfolders + initial `_status.md`, `index.md`, `me.md`)
   - Antigravity skills (`~/.gemini/config/skills/sss`, `hhh`) and optionally Claude Code skills (`~/.claude/skills/sss`, `hhh`) if `~/.claude` exists
   - Private GitHub repo `ai-brain-ops` (`ops.py`, `verify.sh`, `ingest.md`, tests)
   - Antigravity Web Cloud Automation (`ai-brain-ingest`, Tuesday 05:00 KST, model **Pro**)
   - Optional local auto-save (`brain.py sync` every 15 min) if `BRAIN` is not `none`
   - Optional second-account relay folder `ai_brain_relay` shared with `SECONDARY_EMAIL`
   Wait for a clear yes.

## 1. Deploy Apps Script Bridge (`brain-bridge.gs`)
1. Give the user `templates/bridge/brain-bridge.gs` and instruct them step by step:
   - Open `https://script.google.com` on the main Google account (the one with Google AI Pro / Ultra) and create a new project.
   - Paste the entire contents of `templates/bridge/brain-bridge.gs`, save.
   - Select `setupBrain` in the top dropdown and click **실행** (grant Drive/Docs access when prompted).
   - Copy the printed `ROOT_ID=...` ~ `BRIDGE_TOKEN=...` block from the execution log and paste it here.
   - Click **배포 > 새 배포 > 유형: 웹 앱**, set **실행 사용자: 나**, **액세스 권한: 모든 사용자**, deploy, and paste the Web App URL (`.../exec`).
2. Save `ids.env` in this folder with:
   `ROOT_ID`, `INBOX_ID`, `ARCHIVE_ID`, `MEM_ID`, `MEMOLD_ID`, `SYS_ID`, `TMP_ID`, `BRIDGE_TOKEN`, `BRAIN`, `BRAIN_HOME`, `SINCE` (today `YYYY-MM-DD`).
   (Never print `BRIDGE_TOKEN` back unnecessarily, and never commit `ids.env`.)
3. Verify connectivity:
   ```bash
   AI_BRAIN_BRIDGE_URL="<url>" AI_BRAIN_BRIDGE_TOKEN="<token>" python3 repo/ops.py ping
   ```
   Must print `OK`. Otherwise stop and diagnose.

## 2. Upload `_sys/` files
1. `bash fill.sh ids.env drive` must print `OK`.
2. Upload `contract.md` and `ingest.md` through the bridge:
   ```bash
   AI_BRAIN_BRIDGE_URL="<url>" AI_BRAIN_BRIDGE_TOKEN="<token>" \
     python3 repo/ops.py upload-sys out/drive/_sys/contract.md out/drive/_sys/ingest.md
   ```
   Must print `OK`.

## 3. Skills
1. `bash fill.sh ids.env skills` must print `OK`.
2. Copy `out/skills/antigravity/sss` and `out/skills/antigravity/hhh` into `~/.gemini/config/skills/` (stop and ask if they already exist).
3. Only if `~/.claude` exists and user wants `/sss`, `/hhh` in Claude Code too: copy `out/skills/claude-code/sss` and `hhh` into `~/.claude/skills/` (stop and ask if they already exist).

## 3a. Local automatic save (skip if `BRAIN` is `none`)
Needs Python 3.12+. No LLM calls, no external packages. `BRAIN_HOME` exists → stop and ask.
1. `bash fill.sh ids.env local` must print `OK`. Copy `out/local/*` to `BRAIN_HOME`. Run `python3 test_brain.py` there; must print `OK`.
2. Schedule `brain.py sync` every 15 minutes with absolute paths:
   - Windows: `Register-ScheduledTask` named `AI-Brain-sync` using `pythonw.exe`, args `-X utf8 <BRAIN_HOME>/brain.py sync`, repeating every 15 minutes, `StartWhenAvailable`, `AllowStartIfOnBatteries`, `MultipleInstances IgnoreNew`.
   - macOS/Linux: crontab `*/15 * * * * <python3> <BRAIN_HOME>/brain.py sync`.
3. If another PC already imports Google Takeout into the same Drive, create an empty file `<BRAIN_HOME>/no-takeout`.
4. Run once and verify `<BRAIN_HOME>/last_run.txt` ends with `ok`.
5. Tell the user how to export Gemini regular chats with Google Takeout (`README.md`, optional daily prompt `out/local/gemini_daily_prompt.txt` for Gemini task-mode chats).

## 4. Private GitHub repo (`ai-brain-ops`)
1. Run both test suites:
   ```bash
   bash repo/test/verify_test.sh
   python3 repo/test/test_ops.py
   ```
   Both must pass (`fail=0`, `OK`).
2. Copy `repo/` to a temporary directory. Inside it: `git init`, commit everything (ensure `work/` is gitignored), and run:
   ```bash
   gh repo create ai-brain-ops --private --source . --push
   ```

## 5. Antigravity Cloud Automation (PC off compatible)
Guide the user on `https://antigravity.google.com` (requires **Google AI Pro** or **Google AI Ultra** personal account):
1. Create a new Remote project (e.g., `ai-brain-ingest`) and attach the private GitHub repository `ai-brain-ops` under **Project Settings > Resources**.
2. Open **Project Settings > Environment > Environment variables** and add:
   - `AI_BRAIN_BRIDGE_URL` = the deployed `brain-bridge.gs` Web App URL (`.../exec`)
   - `AI_BRAIN_BRIDGE_TOKEN` = `BRIDGE_TOKEN` from `ids.env`
3. Open **Project Settings > Environment > Network secrets** and click **+ Add secret** (required so unattended cloud automation containers can resolve and reach Apps Script endpoints instead of hitting DNS block):
   - Name: `AI Brain Bridge Host Allow`
   - Secret value: any non-empty placeholder (e.g., `antigravity-cloud`)
   - Allowed hosts: `script.google.com, script.googleusercontent.com`
   - Auth format: `Bearer` (or `Custom Header`)
   - Placeholder env var: `AI_BRAIN_BRIDGE_ALLOW`
4. Open **Automations** (or run `/automation` in that remote project) and create:
   - Name: `ai-brain-ingest`
   - Schedule: `CRON_TZ=Asia/Seoul 0 5 * * 2` (every Tuesday 05:00 KST)
   - Model: **Pro**
   - Prompt (exact):
     ```
     이 저장소의 ingest.md 를 읽고 그 절차를 처음부터 끝까지 그대로 수행하라. Drive 입출력·정렬·봉인·index.md 재구성·verify.sh 검증·아카이빙·_status.md 기록은 모두 python3 ops.py 로 실행한다. 환경변수나 ops.py 가 없거나 치명 오류가 나면 python3 ops.py write-error "<사유>" 를 시도한 뒤 종료하라.
     ```
4. Enable the automation and trigger **Run Now** once.

## 6. Second account (skip if none)
Gemini saves only into non-shared folders, so the second account saves into its own private folder and two Apps Scripts carry the files: 02:00 move to relay, 03:00 copy into inbox, 04:00 trash copied originals.
1. Create Drive folder `ai_brain_relay` (private, share with `SECONDARY_EMAIL` as editor). Add `RELAY_ID` to `ids.env`.
2. Ask the user to create a private folder in the second account's Drive and paste its folder ID as `SECONDARY_FOLDER_ID`.
3. `bash fill.sh ids.env secondary` must print `OK`.
4. Instruct the user:
   - Main account Apps Script: paste `out/secondary/main-clone.gs`, save, run `installTrigger`.
   - Second account Apps Script: paste `out/secondary/secondary-cleanup.gs`, save, run `installTrigger`.
   - Second account Gemini: upload `out/upload/gemini-sss-secondary.zip`. (`/hhh` stays on the main account.)

## 7. Final check
1. After **Run Now** finishes, verify `1_AI_Brain/_status.md` shows a fresh timestamp and `result:ok`.
2. Show the user the full path of `out/upload/` and tell them to upload:
   - Gemini skill screen: `gemini-sss.zip` and `gemini-hhh.zip`
   - (Optional) Claude chat skills: `claude-chat-sss.zip` and `claude-chat-hhh.zip`
3. Tell them to try `/sss` and `/hhh` in a new Antigravity conversation.
4. Remind them to keep this folder because `ids.env` is needed for future updates (`UPDATE.md`).
