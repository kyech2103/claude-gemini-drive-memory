# AI Brain install — instructions for the AI running in this folder

The user asked you to install this. Talk to them in Korean, in plain words. Work from this folder.

rules:
- Never overwrite anything that already exists. Stop and ask.
- Never share 1_AI_Brain with anyone. It stays private.
- Secrets and logins are the user's: when one is missing, tell them what to do and wait.
- Copy file contents exactly. Fill placeholders only with fill.sh, never by hand.

## 0. Check, then ask once
1. Google Drive connector tools available? No → tell the user to connect Google Drive at claude.ai settings > connectors and restart. Stop.
2. `gh auth status` OK? No → tell the user to install gh and run `gh auth login`. Stop.
3. Search Drive for a folder titled 1_AI_Brain. Found → stop and ask.
4. ~/.claude/skills/sss or ~/.claude/skills/hhh exists → stop and ask.
5. `gh repo view ai-brain-ops` succeeds → stop and ask for another repo name.
6. Local Drive folder: check `G:/내 드라이브`, `G:/My Drive`, `~/Google Drive/My Drive`, `~/Library/CloudStorage/GoogleDrive-*/My Drive`. BRAIN = <the one found>/1_AI_Brain, or `none`.
7. Ask: will they also save from Gemini on a second Google account? Yes → ask for that account's email (SECONDARY_EMAIL).
8. List what you will create: Drive folder 1_AI_Brain, Claude Code skills sss and hhh, private GitHub repo ai-brain-ops, weekly routine ai-brain-ingest, and, if BRAIN is not none, ~/.claude/brain with a 15-minute scheduled job and a UserPromptSubmit hook (automatic save and recall); with a second account also the folder ai_brain_relay shared with SECONDARY_EMAIL as editor. Wait for a clear yes.

## 1. Drive folders
create_file with contentMimeType=application/vnd.google-apps.folder and no content:
1_AI_Brain (no parentId), then inbox, archive, mem, _tmp, _sys inside it, then old inside mem.
Write ids.env in this folder, one KEY=value per line:
ROOT_ID, INBOX_ID, ARCHIVE_ID, MEM_ID, MEMOLD_ID (mem/old), BRAIN, SINCE (today, YYYY-MM-DD: older conversations are not imported).

## 2. Drive files
1. `bash fill.sh ids.env drive` must print OK.
2. For each file in out/drive/_sys: create_file in _sys, same title, textContent = the file's exact content, contentMimeType=text/plain, disableConversionToGoogleType=true. Result mimeType must be text/*.
3. Same settings, in 1_AI_Brain:
   - _status.md: `v:1|run:<now, ISO>|result:ok` and `processed:0|held:0|backlog:0|versions:`
   - me.md: `v:1|updated:<today>`
   - index.md: `v:1|updated:<today>`

## 3. Skills
1. `bash fill.sh ids.env skills` must print OK.
2. Copy out/skills/claude-code/sss and hhh into ~/.claude/skills/.
3. Only if ~/.gemini/config exists and BRAIN is not none: copy out/skills/antigravity/sss and hhh into ~/.gemini/config/skills/, stopping and asking if they exist.

## 3a. Automatic save and recall (skip if BRAIN is none)
Needs Python 3.12+. No LLM calls, no packages. ~/.claude/brain exists → stop and ask.
1. `bash fill.sh ids.env local` must print OK. Copy out/local to ~/.claude/brain. There, `python test_brain.py` must print OK.
2. Run `python brain.py sync` every 15 minutes, with absolute paths:
   - Windows: Register-ScheduledTask AI-Brain-sync with pythonw.exe, arguments `-X utf8 <path>/brain.py sync`, a trigger repeating every 15 minutes, StartWhenAvailable, AllowStartIfOnBatteries, MultipleInstances IgnoreNew.
   - macOS/Linux: a crontab line `*/15 * * * * <python3> <path>/brain.py sync`.
3. Back up ~/.claude/settings.json, then ADD (keep existing hooks) under hooks.UserPromptSubmit:
   `{"hooks":[{"type":"command","command":"<python, absolute>","args":["<path>/brain.py","recall"],"timeout":5}]}`
4. Run the job once: last_run.txt must end with ok.
5. Gemini chats: tell the user how to request a Google Takeout export (README, "Gemini 대화 모으기"). Optional: they can paste out/local/gemini_daily_prompt.txt into Gemini > 예약, daily at 3 AM; it covers task-mode chats only.

## 4. GitHub repo
1. `bash repo/test/verify_test.sh` must pass.
2. Copy repo/ to a new temporary folder. There: git init, commit everything, `gh repo create ai-brain-ops --private --source . --push`.

## 5. Weekly routine
Create it with the /schedule skill or the RemoteTrigger tool:
- name: ai-brain-ingest
- cron: `0 20 * * 1` (UTC = Tuesday 05:00 KST)
- repository: the repo from step 4
- connectors: Google Drive only
- model: the current Sonnet
- prompt, exactly:
  Google Drive의 1_AI_Brain/_sys/ingest.md 를 찾아 읽고 그 절차를 처음부터 끝까지 그대로 수행하라. verify.sh는 이 저장소 루트에 있다(bash verify.sh ...로 실행). 읽을 수 없거나 Google Drive 도구가 없으면 1_AI_Brain/_status.md 를 "v:1|run:<현재 ISO 시각>|result:error" 와 오류 내용으로 교체하려고 시도한 뒤 종료하라.
The routine cannot reach the repo → tell the user to connect GitHub at claude.ai/code, then retry.

## 6. Second account (skip if none)
Gemini saves only into folders that are not shared, so the second account saves into its own private folder, and two Apps Scripts carry the files: 02:00 move to the relay folder, 03:00 copy into inbox, 04:00 delete the copied originals.
1. create_file a folder ai_brain_relay (no parentId). share_file it with SECONDARY_EMAIL, role writer. Add RELAY_ID to ids.env.
2. Ask the user to sign in to the second account, create a folder in its Drive (any name, keep it private), and paste the folder's link. Add SECONDARY_FOLDER_ID (the part after /folders/) to ids.env.
3. `bash fill.sh ids.env secondary` must print OK.
4. Tell the user, step by step:
   - Main account, script.google.com > new project: paste out/secondary/main-clone.gs, save, run installTrigger, allow access.
   - Second account, same: paste out/secondary/secondary-cleanup.gs, save, run installTrigger, allow access.
   - Second account's Gemini: upload out/upload/gemini-sss-secondary.zip instead of gemini-sss.zip. /hhh stays on the main account.

## 7. Check
1. Run the routine once. When it ends, read _status.md: its first line must show a new run time and result:ok. Anything else → report it verbatim.
2. Tell the user what is left for them, and show the full path of out/upload:
   - Claude chat, in the skills settings: upload claude-chat-sss.zip and claude-chat-hhh.zip
   - Gemini, in the skill screen: upload gemini-sss.zip and gemini-hhh.zip
   - Skip the apps they do not use.
3. Tell them: open a new Claude Code session, try /sss, then /hhh.
4. Tell them to keep this folder: ids.env in it is needed for updates (UPDATE.md).
