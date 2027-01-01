# AI Brain update — instructions for the AI running in this folder

The user asked you to update an existing install. Talk to them in Korean, in plain words. Work from this folder.

rules:
- Never touch the user's records: inbox, archive, mem, me.md, index.md, _status.md, and state.json, index.json, recent.json, archive.json in ~/.claude/brain.
- Never overwrite a file the user changed. Show the difference and ask; when they want both, merge their change into the new file.
- Back up every file before replacing it. Copy file contents exactly; fill placeholders only with fill.sh.
- Never share 1_AI_Brain or commit ids.env.

## 1. Versions
1. OLD = VERSION in ~/.claude/brain/brain.py. No VERSION there, or no brain.py → OLD is unknown.
2. `git status --porcelain` must be empty, then `git pull --ff-only` and `git fetch --tags`. Not a git clone (ZIP) → clone the repository into a new folder next to this one, copy ids.env there, continue there. Anything fails → stop and tell the user.
3. NEW = VERSION in templates/local/brain.py. NEW equals OLD → say it is up to date. Stop.
4. ids.env missing → rebuild it: BRAIN and SINCE from the installed brain.py, folder ids from the installed skills compared with the templates, the rest by searching Drive for the folders. Show the user the result before using it.

## 2. What changed
1. OLD known: `git diff --name-only vOLD vNEW -- templates repo`. OLD unknown: treat every part as changed.
2. Skip parts the user never installed.
3. For each changed file, find out whether the user edited the installed copy: fill the OLD templates in a temporary worktree (`git worktree add <temp> vOLD`, copy ids.env, run fill.sh there) and compare, ignoring line endings. OLD unknown → show the user the difference between the installed copy and the new one.
4. Tell the user in a few lines what is new (the release notes) and which files you will replace. Wait for a clear yes.

## 3. Replace
Run `bash fill.sh ids.env <part>` for each changed part; it must print OK. Copy only the changed files.

| Changed | Goes to |
|---|---|
| templates/local | ~/.claude/brain: brain.py and test_brain.py only. Then `python test_brain.py` must print OK, and after `python brain.py sync` last_run.txt must end with ok. Otherwise put the backup back. |
| templates/skills/claude-code | ~/.claude/skills/sss, hhh (installed under another name, such as hhh-local → keep that name) |
| templates/skills/antigravity | ~/.gemini/config/skills/sss, hhh |
| templates/drive/_sys | the file with the same title in 1_AI_Brain/_sys. Cannot replace it in place → create the new one, read it back, then move the old one to the trash. |
| repo | the user's private repo ai-brain-ops: clone to a temporary folder, copy, `bash test/verify_test.sh` must pass, commit, push |
| templates/skills/claude-chat, gemini | only the user can do this: tell them which zip in out/upload to upload again |
| templates/secondary | only the user can do this: paste the new script or upload the new zip |

OLD is 1.2.0 or older, or unknown → automatic recall was removed in 1.3.0. Back up ~/.claude/settings.json and delete only the hooks.UserPromptSubmit entry that runs `brain.py recall` (keep every other hook). Then delete ~/.claude/brain/used, which only recall wrote. Say so in step 2.4, before the yes.

OLD is 1.2.0 or 1.3.0 → Google Takeout import was switched off by mistake in those versions and is back in 1.3.1. Keep this PC as it was: create an empty file ~/.claude/brain/no-takeout before replacing brain.py. Then tell the user: to import Gemini chats on this PC, delete that file, but only if no other PC on the same Drive imports them.

Before the first `python brain.py sync` with a new brain.py, try it on copies: copy inbox, mem and the archive file names to a temporary folder, copy state.json to another one, run sync with BRAIN_DIR and BRAIN_STATE set to them, and compare inbox. Conversations already saved before must not come back as new files. They do → stop and tell the user.

INSTALL.md also changed in the scheduled job or the routine → explain the difference and change it only after a yes.

## 4. Finish
Remove the temporary worktree. Tell the user what was replaced, where the backups are, and what is left for them to do.
