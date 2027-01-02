#!/usr/bin/env python3
"""AI Brain v2.0 — deterministic 4-stage ingest engine (Python stdlib only).

Subcommands:
  ping
  upload-sys <contract_path> <ingest_path>
  prepare [--max-keys 40] [--work work]
  stage-topics [--work work]
  build-verify [--work work]
  commit [--work work] [--dry-run]
  write-error "<reason>"

Environment (for real Apps Script Bridge backend):
  AI_BRAIN_BRIDGE_URL     Deployed brain-bridge.gs Web App URL (.../exec)
  AI_BRAIN_BRIDGE_TOKEN   BRIDGE_TOKEN stored in Script Properties

Environment / flag (for local mock backend / tests / dry-runs):
  --mock-dir <path>  or  AI_BRAIN_MOCK_DIR=<path>
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

KST = datetime.timezone(datetime.timedelta(hours=9))
UTC = datetime.timezone.utc
HEADER_RE = re.compile(
    r"^v:([^\s|]+)\|source:([^|]+)\|key:([^|]+)\|date:(\d{4}-\d{2}-\d{2})\s*$"
)
TOPIC_RE = re.compile(r"^[a-z0-9-]+$")
DATE_RE = re.compile(r"^\d{4}-\d{2}(-\d{2})?$")
LOG_LINE_RE = re.compile(r"^(\d{4}-\d{2}(?:-\d{2})?)\|([^|]*)\|([^|]*)\|(.*)$")
ME_LINE_RE = re.compile(r"^(\??)(.+?)\|근거:([^|]*)\|n:(\d+)\|last:(\d{4}-\d{2}-\d{2})\s*$")
MEM_FILENAME_RE = re.compile(r"^MEM_(.+?)(?: \(\d+\))?(?:\.(?:md|txt))?$", re.IGNORECASE)
RETRY_DELAYS = (2, 5, 15, 30)
ALLOWED_ARCHIVE_TRASH_FOLDERS = {"tmp", "inbox", "mem", "memOld"}
ALLOWED_DEDUP_FOLDERS = {"mem", "memOld", "archive"}
ALLOWED_WRITE_FOLDERS = {"root", "mem", "memOld", "sys", "inbox"}
REPO_DIR = Path(__file__).resolve().parent


# ---------- Utility ----------

def utc_now_iso() -> str:
    return datetime.datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def kst_today() -> str:
    if os.environ.get("AI_BRAIN_TODAY"):
        return os.environ["AI_BRAIN_TODAY"]
    return datetime.datetime.now(KST).strftime("%Y-%m-%d")


def parse_iso_utc(value: str) -> datetime.datetime:
    text = (value or "").strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    dt = datetime.datetime.fromisoformat(text)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def normalize_newlines(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


def read_text(path: Path) -> str:
    return normalize_newlines(path.read_text(encoding="utf-8", errors="replace"))


def write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as f:
        f.write(normalize_newlines(content))


def read_json(path: Path, default: Any = None) -> Any:
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def sanitize_pipe(text: str) -> str:
    return " ".join(text.replace("|", "/").replace("\r", " ").replace("\n", " ").split())


def filename_key_of(name: str) -> str:
    m = MEM_FILENAME_RE.match(name.strip())
    return m.group(1).strip() if m else ""


def find_bash() -> str:
    if os.name == "nt":
        for candidate in (
            r"C:\Program Files\Git\bin\bash.exe",
            r"C:\Program Files\Git\usr\bin\bash.exe",
            r"C:\Program Files (x86)\Git\bin\bash.exe",
        ):
            if os.path.exists(candidate):
                return candidate
    found = shutil.which("bash")
    if found:
        return found
    raise RuntimeError("bash executable not found")


def posix_rel_or_abs(path: Path, base: Path) -> str:
    resolved = path.resolve()
    base_resolved = base.resolve()
    try:
        return resolved.relative_to(base_resolved).as_posix()
    except ValueError:
        return resolved.as_posix()


def make_archive_title(fname_key: str, created_time_iso: str) -> str:
    dt_utc = parse_iso_utc(created_time_iso)
    return f"{fname_key}.{dt_utc.strftime('%Y%m%d%H%M%S')}.md"


def parse_capture_header(text: str, fname_key: str, created_time_iso: str) -> dict[str, Any]:
    lines = normalize_newlines(text).split("\n")
    first = lines[0].strip() if lines else ""
    m = HEADER_RE.match(first)
    if m:
        return {
            "v": m.group(1).strip(),
            "source": m.group(2).strip(),
            "key": m.group(3).strip(),
            "date": m.group(4).strip(),
            "header_broken": False,
        }
    dt_kst = parse_iso_utc(created_time_iso).astimezone(KST)
    return {
        "v": "1",
        "source": "unknown",
        "key": fname_key,
        "date": dt_kst.strftime("%Y-%m-%d"),
        "header_broken": True,
    }


def parse_mem_file(text: str) -> dict[str, Any]:
    text = normalize_newlines(text)
    lines = text.split("\n")
    aliases: list[str] = []
    tags: list[str] = []
    updated = ""
    body_start = 0

    if lines and lines[0].strip() == "---":
        end_idx = None
        for i in range(1, len(lines)):
            if lines[i].strip() == "---":
                end_idx = i
                break
        if end_idx is not None:
            for fm_line in lines[1:end_idx]:
                am = re.match(r"^aliases:\s*\[(.*)\]\s*$", fm_line.strip())
                if am:
                    aliases = [x.strip() for x in am.group(1).split(",") if x.strip()]
                    continue
                tm = re.match(r"^tags:\s*\[(.*)\]\s*$", fm_line.strip())
                if tm:
                    tags = [x.strip() for x in tm.group(1).split(",") if x.strip()]
                    continue
                um = re.match(r"^updated:\s*(.+?)\s*$", fm_line.strip())
                if um:
                    updated = um.group(1).strip()
            body_start = end_idx + 1

    section = ""
    state_lines: list[str] = []
    log_lines: list[str] = []
    for line in lines[body_start:]:
        stripped = line.strip()
        if stripped == "# STATE":
            section = "STATE"
            continue
        if stripped == "# LOG":
            section = "LOG"
            continue
        if stripped.startswith("# "):
            section = stripped[2:].strip()
            continue
        if not stripped:
            continue
        if section == "STATE":
            state_lines.append(line.rstrip())
        elif section == "LOG":
            log_lines.append(line.rstrip())

    return {
        "aliases": aliases,
        "tags": tags,
        "updated": updated,
        "state_lines": state_lines,
        "log_lines": log_lines,
    }


def fact_dedup_key(log_line: str) -> str:
    m = LOG_LINE_RE.match(log_line.strip())
    if not m:
        return log_line.strip()
    date, key, _typ, content = m.groups()
    return f"{date}|{key}|{content}"


def log_sort_key(log_line: str) -> tuple[str, int, str]:
    m = LOG_LINE_RE.match(log_line.strip())
    if not m:
        return ("9999-99-99", 1, log_line)
    date = m.group(1)
    # Full YYYY-MM-DD sorts before or with YYYY-MM consistently.
    norm_date = date if len(date) == 10 else f"{date}-00"
    return (norm_date, 0, log_line)


def newest_log_date(log_lines: list[str], fallback: str) -> str:
    dates: list[str] = []
    for line in log_lines:
        m = LOG_LINE_RE.match(line.strip())
        if not m:
            continue
        d = m.group(1)
        if len(d) == 7:
            d = f"{d}-01"
        dates.append(d)
    return max(dates) if dates else fallback


def merge_unique_preserve(existing: list[str], additions: list[str]) -> list[str]:
    seen = set()
    out: list[str] = []
    for item in existing + additions:
        cleaned = item.strip().replace(",", "/").replace("[", "").replace("]", "")
        if not cleaned or cleaned in seen:
            continue
        seen.add(cleaned)
        out.append(cleaned)
    return out


def format_mem_file(aliases: list[str], tags: list[str], updated: str, state_lines: list[str], log_lines: list[str]) -> str:
    clean_state = [l.rstrip() for l in state_lines if l.strip()]
    clean_log = [l.rstrip() for l in log_lines if l.strip()]
    parts = [
        "---",
        f"aliases: [{', '.join(aliases)}]",
        f"tags: [{', '.join(tags)}]",
        f"updated: {updated}",
        "---",
        "# STATE",
        *clean_state,
        "# LOG",
        *clean_log,
    ]
    return "\n".join(parts) + "\n"


def extract_index_summary(state_lines: list[str]) -> str:
    summary = ""
    for line in state_lines:
        stripped = line.strip()
        if stripped.startswith("결론:"):
            summary = stripped[len("결론:"):].strip()
            break
    if not summary:
        for line in state_lines:
            if line.strip():
                summary = line.strip()
                break
    summary = sanitize_pipe(summary)
    if len(summary) > 80:
        summary = summary[:79].rstrip() + "…"
    return summary or "(요약 없음)"


def build_index_content(topics: dict[str, dict[str, Any]], today: str) -> str:
    lines = [f"v:1|updated:{today}"]
    for topic in sorted(topics.keys()):
        data = topics[topic]
        updated = data.get("updated") or today
        if len(updated) == 7:
            updated = f"{updated}-01"
        if not re.match(r"^\d{4}-\d{2}-\d{2}$", updated):
            updated = today
        aliases_str = sanitize_pipe(", ".join(data.get("aliases", [])))
        summary = extract_index_summary(data.get("state_lines", []))
        lines.append(f"{topic}|{updated}|{aliases_str}|{summary}")
    return "\n".join(lines) + "\n"


def parse_me_file(text: str) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    for raw in normalize_newlines(text).split("\n"):
        line = raw.strip()
        if not line or line.startswith("v:1|"):
            continue
        m = ME_LINE_RE.match(line)
        if not m:
            continue
        _q, claim, evidence, n_str, last = m.groups()
        ev_list = [e.strip() for e in evidence.split(",") if e.strip()]
        entries.append({
            "claim": claim.strip(),
            "evidence": ev_list,
            "n": int(n_str),
            "last": last.strip(),
        })
    return entries


def apply_me_updates(existing_text: str, updates: dict[str, Any] | None, today: str) -> str:
    entries = parse_me_file(existing_text)
    if updates:
        for item in updates.get("delete", []) or []:
            target = (item.get("claim") if isinstance(item, dict) else str(item)).strip()
            entries = [e for e in entries if e["claim"] != target]

        for item in updates.get("update", []) or []:
            old_claim = str(item.get("old_claim", "")).strip()
            new_claim = sanitize_pipe(str(item.get("new_claim", "")).strip())
            if not old_claim or not new_claim:
                continue
            for e in entries:
                if e["claim"] == old_claim:
                    e["claim"] = new_claim
                    e["last"] = today
                    for t in item.get("topics", []) or []:
                        if t and t not in e["evidence"]:
                            e["evidence"].append(t)
                    break

        for item in updates.get("support", []) or []:
            target = str(item.get("claim", "")).strip()
            if not target:
                continue
            matched = False
            for e in entries:
                if e["claim"] == target:
                    e["n"] += 1
                    e["last"] = today
                    for t in item.get("topics", []) or []:
                        if t and t not in e["evidence"]:
                            e["evidence"].append(t)
                    matched = True
                    break
            if not matched:
                topics = [str(t).strip() for t in (item.get("topics") or []) if str(t).strip()]
                entries.append({
                    "claim": sanitize_pipe(target),
                    "evidence": topics,
                    "n": 1,
                    "last": today,
                })

        for item in updates.get("add", []) or []:
            claim = sanitize_pipe(str(item.get("claim", "")).strip())
            if not claim:
                continue
            if any(e["claim"] == claim for e in entries):
                for e in entries:
                    if e["claim"] == claim:
                        e["n"] += 1
                        e["last"] = today
                        for t in item.get("topics", []) or []:
                            if t and t not in e["evidence"]:
                                e["evidence"].append(t)
                        break
                continue
            topics = [str(t).strip() for t in (item.get("topics") or []) if str(t).strip()]
            n_val = max(1, int(item.get("n", 1)))
            entries.append({
                "claim": claim,
                "evidence": topics,
                "n": n_val,
                "last": today,
            })

    # Keep at most 100 entries: drop lowest n with oldest last first.
    if len(entries) > 100:
        ranked = sorted(entries, key=lambda e: (e["n"], e["last"], e["claim"]), reverse=True)
        keep_set = {e["claim"] for e in ranked[:100]}
        entries = [e for e in entries if e["claim"] in keep_set][:100]

    lines = [f"v:1|updated:{today}"]
    for e in entries:
        prefix = "?" if e["n"] < 3 else ""
        ev = ",".join(dict.fromkeys(e["evidence"]))
        lines.append(f"{prefix}{sanitize_pipe(e['claim'])}|근거:{ev}|n:{e['n']}|last:{e['last']}")
    return "\n".join(lines) + "\n"


def format_status(
    run_iso: str,
    result: str,
    processed: int,
    held: int,
    backlog: int,
    versions: dict[str, int],
    notes: list[str],
) -> str:
    ver_str = ",".join(f"v{k}={v}" for k, v in sorted(versions.items()))
    lines = [
        f"v:1|run:{run_iso}|result:{result}",
        f"processed:{processed}|held:{held}|backlog:{backlog}|versions:{ver_str}",
    ]
    for note in notes:
        clean_note = normalize_newlines(note).replace("\n", " ").strip()
        if not clean_note:
            continue
        lines.append(clean_note if clean_note.startswith("- ") else f"- {clean_note}")
    return "\n".join(lines) + "\n"


def run_verify(kind: str, new_path: Path, old_path: Path | None = None, sealed_path: Path | None = None) -> tuple[bool, str]:
    bash = find_bash()
    cmd = [bash, "verify.sh", kind, posix_rel_or_abs(new_path, REPO_DIR)]
    if old_path is not None:
        cmd.append(posix_rel_or_abs(old_path, REPO_DIR))
        if sealed_path is not None:
            cmd.append(posix_rel_or_abs(sealed_path, REPO_DIR))
    proc = subprocess.run(cmd, cwd=str(REPO_DIR), capture_output=True, text=True, encoding="utf-8", errors="replace")
    output = (proc.stdout + proc.stderr).strip()
    return (proc.returncode == 0 and output.splitlines()[-1].strip() == "OK"), output


# ---------- Drive Backends ----------

class BridgeBackend:
    """HTTPS JSON POST adapter for templates/bridge/brain-bridge.gs."""

    def __init__(self, url: str, token: str, timeout: int = 90) -> None:
        self.url = url
        self.token = token
        self.timeout = timeout

    def call(self, action: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        payload = json.dumps({"token": self.token, "action": action, "params": params or {}}, ensure_ascii=False).encode("utf-8")
        last_err: Exception | None = None

        for attempt in range(len(RETRY_DELAYS) + 1):
            try:
                req = urllib.request.Request(
                    self.url,
                    data=payload,
                    headers={"Content-Type": "application/json; charset=utf-8"},
                    method="POST",
                )
                # urllib follows Apps Script 302 redirects automatically.
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    raw = resp.read().decode("utf-8", errors="replace")
                data = json.loads(raw)
                if not isinstance(data, dict):
                    raise RuntimeError(f"bridge invalid response for {action}: {raw[:200]}")
                if not data.get("ok"):
                    raise RuntimeError(f"bridge {action} failed: {data.get('error', raw[:200])}")
                return data
            except urllib.error.HTTPError as e:
                last_err = e
                if e.code in (429, 500, 502, 503, 504) and attempt < len(RETRY_DELAYS):
                    time.sleep(RETRY_DELAYS[attempt])
                    continue
                body = ""
                try:
                    body = e.read().decode("utf-8", errors="replace")[:300]
                except Exception:
                    pass
                raise RuntimeError(f"bridge HTTP {e.code} on {action}: {body}") from e
            except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as e:
                last_err = e
                if attempt < len(RETRY_DELAYS):
                    time.sleep(RETRY_DELAYS[attempt])
                    continue
                raise RuntimeError(f"bridge error on {action}: {e}") from e
        raise RuntimeError(f"bridge error on {action}: {last_err}")


class MockBackend:
    """Local filesystem emulator matching brain-bridge.gs contract for tests and dry-runs.

    Folder layout inside mock_dir:
      _status.md, index.md, me.md
      inbox/, archive/, mem/, mem/old/, _tmp/, _sys/
      _trash/  (trashed files moved here)
      _mock_meta.json  (persistent stable file IDs, createdTime, mimeType, readonly flags)
    """

    FOLDER_REL = {
        "root": "",
        "inbox": "inbox",
        "archive": "archive",
        "mem": "mem",
        "memOld": "mem/old",
        "tmp": "_tmp",
        "sys": "_sys",
    }

    def __init__(self, root_dir: Path) -> None:
        self.root = root_dir.resolve()
        self.meta_path = self.root / "_mock_meta.json"
        self.trash_dir = self.root / "_trash"
        for rel in self.FOLDER_REL.values():
            (self.root / rel).mkdir(parents=True, exist_ok=True)
        self.trash_dir.mkdir(parents=True, exist_ok=True)
        self.meta: dict[str, Any] = read_json(self.meta_path, {"next_id": 1, "files": {}})
        self._sync_from_disk()

    def _save_meta(self) -> None:
        write_json(self.meta_path, self.meta)

    def _folder_path(self, key: str) -> Path:
        if key not in self.FOLDER_REL:
            raise RuntimeError(f"unknown folder key: {key}")
        return self.root / self.FOLDER_REL[key]

    def _new_id(self) -> str:
        fid = f"mock-{self.meta['next_id']:06d}"
        self.meta["next_id"] += 1
        return fid

    def _sync_from_disk(self) -> None:
        # Track existing files on disk that are not yet registered in metadata.
        known_paths = {info["rel"]: fid for fid, info in self.meta["files"].items() if not info.get("trashed")}
        changed = False
        for fkey, rel in self.FOLDER_REL.items():
            fdir = self._folder_path(fkey)
            for p in sorted(fdir.iterdir()):
                if not p.is_file():
                    continue
                if fkey == "root" and p.name == "_mock_meta.json":
                    continue
                rel_p = p.relative_to(self.root).as_posix()
                if rel_p in known_paths:
                    continue
                stat = p.stat()
                created_iso = datetime.datetime.fromtimestamp(stat.st_mtime, UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
                mime = "application/vnd.google-apps.document" if p.suffix.lower() == ".gdoc" else "text/plain"
                fid = self._new_id()
                self.meta["files"][fid] = {
                    "id": fid,
                    "folder": fkey,
                    "name": p.name,
                    "rel": rel_p,
                    "mimeType": mime,
                    "createdTime": created_iso,
                    "modifiedTime": created_iso,
                    "trashed": False,
                    "readonly": False,
                }
                changed = True
        if changed:
            self._save_meta()

    def _active_in(self, fkey: str) -> list[dict[str, Any]]:
        out = []
        for info in self.meta["files"].values():
            if info.get("trashed") or info.get("folder") != fkey:
                continue
            p = self.root / info["rel"]
            if not p.exists():
                continue
            out.append({
                "id": info["id"],
                "name": info["name"],
                "mimeType": info["mimeType"],
                "createdTime": info["createdTime"],
                "modifiedTime": info["modifiedTime"],
                "size": p.stat().st_size,
            })
        return sorted(out, key=lambda x: (x["name"], x["createdTime"]))

    def _read_file_content(self, info: dict[str, Any]) -> str:
        p = self.root / info["rel"]
        if info["mimeType"] == "application/vnd.google-apps.document":
            raw = read_text(p)
            try:
                obj = json.loads(raw)
                if isinstance(obj, dict) and "text" in obj:
                    return normalize_newlines(str(obj["text"]))
            except json.JSONDecodeError:
                pass
            return raw
        return read_text(p)

    def _trash_info(self, fid: str) -> None:
        info = self.meta["files"][fid]
        if info.get("trashed"):
            return
        src = self.root / info["rel"]
        if src.exists():
            dst = self.trash_dir / f"{fid}_{src.name}"
            shutil.move(str(src), str(dst))
            info["rel"] = dst.relative_to(self.root).as_posix()
        info["trashed"] = True

    def call(self, action: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        params = params or {}
        if action == "ping":
            return {
                "ok": True,
                "version": "2.0-mock",
                "rootId": "mock-root",
                "folders": {k: f"mock-{k}" for k in self.FOLDER_REL if k != "root"},
            }

        if action == "list_all":
            return {"ok": True, "folders": {k: self._active_in(k) for k in self.FOLDER_REL}}

        if action == "read_batch":
            ids = params.get("ids") or []
            if len(ids) > 30:
                raise RuntimeError("read_batch max 30 ids")
            files: dict[str, Any] = {}
            errors: dict[str, str] = {}
            for fid in ids:
                info = self.meta["files"].get(fid)
                if not info or info.get("trashed"):
                    errors[fid] = "file not found or trashed"
                    continue
                p = self.root / info["rel"]
                if not p.exists():
                    errors[fid] = "file missing on disk"
                    continue
                files[fid] = {
                    "name": info["name"],
                    "mimeType": info["mimeType"],
                    "createdTime": info["createdTime"],
                    "modifiedTime": info["modifiedTime"],
                    "size": p.stat().st_size,
                    "content": self._read_file_content(info),
                }
            return {"ok": True, "files": files, "errors": errors}

        if action == "write_file":
            fkey = params.get("folder")
            if fkey not in ALLOWED_WRITE_FOLDERS:
                raise RuntimeError(f"folder not writable: {fkey}")
            name = params.get("name", "")
            content = params.get("content")
            if not name or "/" in name or "\\" in name or not isinstance(content, str):
                raise RuntimeError("invalid write_file params")
            expected_id = params.get("expectedId") or ""
            now_iso = utc_now_iso()

            existing_id = ""
            if expected_id and expected_id in self.meta["files"] and not self.meta["files"][expected_id].get("trashed"):
                info = self.meta["files"][expected_id]
                if info["folder"] != fkey:
                    raise RuntimeError("access denied: expectedId outside target folder")
                existing_id = expected_id
            else:
                matches = [f["id"] for f in self._active_in(fkey) if f["name"] == name]
                if len(matches) == 1:
                    existing_id = matches[0]
                elif len(matches) > 1:
                    raise RuntimeError(f"duplicate files exist for {name} in {fkey}; run clean_duplicates first")

            if existing_id:
                info = self.meta["files"][existing_id]
                if info["mimeType"].startswith("text/"):
                    old_path = self.root / info["rel"]
                    new_path = self._folder_path(fkey) / name
                    if old_path != new_path:
                        old_path.unlink(missing_ok=True)
                    write_text(new_path, content)
                    info["name"] = name
                    info["rel"] = new_path.relative_to(self.root).as_posix()
                    info["modifiedTime"] = now_iso
                    self._save_meta()
                    return {"ok": True, "mode": "updated", "id": existing_id, "name": name, "mimeType": info["mimeType"]}
                # Replace non-text file via _tmp
                self._trash_info(existing_id)
                fid = self._new_id()
                dst = self._folder_path(fkey) / name
                write_text(dst, content)
                self.meta["files"][fid] = {
                    "id": fid,
                    "folder": fkey,
                    "name": name,
                    "rel": dst.relative_to(self.root).as_posix(),
                    "mimeType": "text/plain",
                    "createdTime": now_iso,
                    "modifiedTime": now_iso,
                    "trashed": False,
                    "readonly": False,
                }
                self._save_meta()
                return {"ok": True, "mode": "replaced", "id": fid, "name": name, "mimeType": "text/plain", "replacedId": existing_id}

            fid = self._new_id()
            dst = self._folder_path(fkey) / name
            write_text(dst, content)
            self.meta["files"][fid] = {
                "id": fid,
                "folder": fkey,
                "name": name,
                "rel": dst.relative_to(self.root).as_posix(),
                "mimeType": "text/plain",
                "createdTime": now_iso,
                "modifiedTime": now_iso,
                "trashed": False,
                "readonly": False,
            }
            self._save_meta()
            return {"ok": True, "mode": "created", "id": fid, "name": name, "mimeType": "text/plain"}

        if action == "archive_file":
            fid = params.get("id", "")
            archive_name = params.get("archiveName", "")
            if not fid or not archive_name or "/" in archive_name or "\\" in archive_name:
                raise RuntimeError("invalid archive_file params")
            existing = [f for f in self._active_in("archive") if f["name"] == archive_name]
            if existing:
                return {"ok": True, "mode": "already_archived", "id": existing[0]["id"]}
            info = self.meta["files"].get(fid)
            if not info or info.get("trashed"):
                raise RuntimeError(f"file is trashed or missing: {fid}")
            if info["folder"] != "inbox":
                raise RuntimeError(f"access denied: {fid} is not in inbox")
            src = self.root / info["rel"]
            dst = self._folder_path("archive") / archive_name
            if info.get("readonly"):
                # Simulate read-only file move refusal -> copy fallback
                new_id = self._new_id()
                shutil.copy2(str(src), str(dst))
                self.meta["files"][new_id] = {
                    "id": new_id,
                    "folder": "archive",
                    "name": archive_name,
                    "rel": dst.relative_to(self.root).as_posix(),
                    "mimeType": info["mimeType"],
                    "createdTime": utc_now_iso(),
                    "modifiedTime": utc_now_iso(),
                    "trashed": False,
                    "readonly": False,
                }
                self._save_meta()
                return {"ok": True, "mode": "copied", "id": fid, "copyId": new_id, "archiveName": archive_name}
            shutil.move(str(src), str(dst))
            info["folder"] = "archive"
            info["name"] = archive_name
            info["rel"] = dst.relative_to(self.root).as_posix()
            info["modifiedTime"] = utc_now_iso()
            self._save_meta()
            return {"ok": True, "mode": "moved", "id": fid, "archiveName": archive_name}

        if action == "trash_files":
            allowed = params.get("allowedFolders") or []
            if not allowed:
                raise RuntimeError("allowedFolders is required")
            for k in allowed:
                if k not in ALLOWED_ARCHIVE_TRASH_FOLDERS:
                    raise RuntimeError(f"trash not allowed in folder: {k}")
            allowed_set = set(allowed)
            trashed: list[str] = []
            errors: dict[str, str] = {}
            for fid in params.get("ids") or []:
                info = self.meta["files"].get(fid)
                if not info:
                    errors[fid] = "not found"
                    continue
                if info.get("trashed"):
                    trashed.append(fid)
                    continue
                if info["folder"] not in allowed_set:
                    errors[fid] = f"access denied: {fid} in {info['folder']}"
                    continue
                self._trash_info(fid)
                trashed.append(fid)
            self._save_meta()
            return {"ok": True, "trashed": trashed, "errors": errors}

        if action == "clean_duplicates":
            folders = params.get("folders") or ["mem", "memOld", "archive"]
            trashed_out: list[dict[str, str]] = []
            for fkey in folders:
                if fkey not in ALLOWED_DEDUP_FOLDERS:
                    raise RuntimeError(f"clean_duplicates not allowed in folder: {fkey}")
                by_name: dict[str, list[dict[str, Any]]] = {}
                for info in self.meta["files"].values():
                    if info.get("trashed") or info.get("folder") != fkey:
                        continue
                    by_name.setdefault(info["name"], []).append(info)
                for name, items in by_name.items():
                    if len(items) <= 1:
                        continue
                    items.sort(key=lambda x: (x["modifiedTime"], x["createdTime"]), reverse=True)
                    for dup in items[1:]:
                        self._trash_info(dup["id"])
                        trashed_out.append({"folder": fkey, "name": name, "id": dup["id"]})
            self._save_meta()
            return {"ok": True, "trashed": trashed_out}

        raise RuntimeError(f"unknown action: {action}")


def get_backend(args: argparse.Namespace) -> BridgeBackend | MockBackend:
    mock_dir = getattr(args, "mock_dir", None) or os.environ.get("AI_BRAIN_MOCK_DIR")
    if mock_dir:
        return MockBackend(Path(mock_dir))
    url = os.environ.get("AI_BRAIN_BRIDGE_URL", "").strip()
    token = os.environ.get("AI_BRAIN_BRIDGE_TOKEN", "").strip()
    if not url or not token:
        raise RuntimeError("AI_BRAIN_BRIDGE_URL and AI_BRAIN_BRIDGE_TOKEN must be set (or pass --mock-dir)")
    return BridgeBackend(url, token)


def read_all_batched(backend: BridgeBackend | MockBackend, ids: list[str], batch_size: int = 25) -> tuple[dict[str, Any], dict[str, str]]:
    files: dict[str, Any] = {}
    errors: dict[str, str] = {}
    for i in range(0, len(ids), batch_size):
        chunk = ids[i:i + batch_size]
        res = backend.call("read_batch", {"ids": chunk})
        files.update(res.get("files", {}))
        errors.update(res.get("errors", {}))
    return files, errors


# ---------- Subcommands ----------

def cmd_ping(args: argparse.Namespace) -> int:
    backend = get_backend(args)
    res = backend.call("ping")
    print(f"OK version={res.get('version')} rootId={res.get('rootId')}")
    for k, v in sorted((res.get("folders") or {}).items()):
        print(f"  {k}={v}")
    return 0


def cmd_upload_sys(args: argparse.Namespace) -> int:
    backend = get_backend(args)
    contract_path = Path(args.contract_path)
    ingest_path = Path(args.ingest_path)
    for target_name, path in (("contract.md", contract_path), ("ingest.md", ingest_path)):
        if not path.is_file():
            raise RuntimeError(f"file not found: {path}")
        res = backend.call("write_file", {
            "folder": "sys",
            "name": target_name,
            "content": read_text(path),
        })
        print(f"{target_name}: {res.get('mode')} id={res.get('id')}")
    print("OK")
    return 0


def cmd_prepare(args: argparse.Namespace) -> int:
    backend = get_backend(args)
    work = Path(args.work)
    if work.exists():
        shutil.rmtree(work)
    for sub in ("in", "current/mem", "proposals/keys", "proposals/states", "staged", "new/mem", "new/mem_old"):
        (work / sub).mkdir(parents=True, exist_ok=True)

    # Initial listing to clean _tmp and check duplicates
    initial = backend.call("list_all")["folders"]
    tmp_ids = [f["id"] for f in initial.get("tmp", [])]
    trashed_tmp: list[str] = []
    if tmp_ids:
        tr = backend.call("trash_files", {"ids": tmp_ids, "allowedFolders": ["tmp"]})
        trashed_tmp = tr.get("trashed", [])

    dedup_res = backend.call("clean_duplicates", {"folders": ["mem", "memOld", "archive"]})
    dedup_trashed = dedup_res.get("trashed", [])

    # Fresh listing after cleanup
    folders = backend.call("list_all")["folders"]

    # Map existing root/sys/mem files
    root_by_name = {f["name"]: f for f in folders.get("root", [])}
    sys_by_name = {f["name"]: f for f in folders.get("sys", [])}
    mem_by_name = {f["name"]: f for f in folders.get("mem", [])}
    archive_names = {f["name"] for f in folders.get("archive", [])}
    mem_old_names = {f["name"] for f in folders.get("memOld", [])}

    # Mirror index.md, me.md, _status.md, _sys/contract.md, mem/*.md
    mirror_ids: list[str] = []
    id_to_dest: dict[str, tuple[str, str]] = {}
    for name in ("index.md", "me.md", "_status.md"):
        if name in root_by_name:
            fid = root_by_name[name]["id"]
            mirror_ids.append(fid)
            id_to_dest[fid] = ("root", name)
    if "contract.md" in sys_by_name:
        fid = sys_by_name["contract.md"]["id"]
        mirror_ids.append(fid)
        id_to_dest[fid] = ("sys", "contract.md")
    for name, info in sorted(mem_by_name.items()):
        if not name.endswith(".md"):
            continue
        mirror_ids.append(info["id"])
        id_to_dest[info["id"]] = ("mem", name)

    mirrored, mirror_errors = read_all_batched(backend, mirror_ids, batch_size=25)
    for fid, data in mirrored.items():
        kind, name = id_to_dest[fid]
        if kind == "root":
            write_text(work / "current" / name, data["content"])
        elif kind == "sys":
            write_text(work / "current" / name, data["content"])
        elif kind == "mem":
            write_text(work / "current" / "mem" / name, data["content"])

    # Defaults for missing root files
    today = kst_today()
    if not (work / "current" / "index.md").exists():
        write_text(work / "current" / "index.md", f"v:1|updated:{today}\n")
    if not (work / "current" / "me.md").exists():
        write_text(work / "current" / "me.md", f"v:1|updated:{today}\n")
    if not (work / "current" / "_status.md").exists():
        write_text(work / "current" / "_status.md", f"v:1|run:{utc_now_iso()}|result:ok\nprocessed:0|held:0|backlog:0|versions:\n")

    # Classify inbox MEM_* files
    inbox_targets = [f for f in folders.get("inbox", []) if f["name"].startswith("MEM_")]
    already_archived: list[dict[str, str]] = []
    held_prepare: list[dict[str, str]] = []
    to_read: list[dict[str, Any]] = []

    for f in sorted(inbox_targets, key=lambda x: (x["createdTime"], x["name"])):
        fkey = filename_key_of(f["name"])
        if not fkey:
            held_prepare.append({"id": f["id"], "name": f["name"], "reason": "invalid filename key"})
            continue
        archive_title = make_archive_title(fkey, f["createdTime"])
        if archive_title in archive_names:
            already_archived.append({"id": f["id"], "name": f["name"], "archiveName": archive_title})
            continue
        f_copy = dict(f)
        f_copy["filename_key"] = fkey
        f_copy["archive_name"] = archive_title
        to_read.append(f_copy)

    inbox_contents, inbox_read_errors = read_all_batched(backend, [f["id"] for f in to_read], batch_size=20)
    empty_inputs: list[dict[str, str]] = []
    versions: dict[str, int] = {}
    grouped: dict[str, list[dict[str, Any]]] = {}

    for f in to_read:
        fid = f["id"]
        if fid in inbox_read_errors or fid not in inbox_contents:
            held_prepare.append({"id": fid, "name": f["name"], "reason": f"read error: {inbox_read_errors.get(fid, 'missing')}"})
            continue
        content = normalize_newlines(inbox_contents[fid]["content"])
        if not content.strip():
            empty_inputs.append({"id": fid, "name": f["name"], "archiveName": f["archive_name"]})
            continue
        hdr = parse_capture_header(content, f["filename_key"], f["createdTime"])
        ver = hdr["v"]
        versions[ver] = versions.get(ver, 0) + 1
        if ver != "1":
            held_prepare.append({"id": fid, "name": f["name"], "reason": f"unsupported version v:{ver}"})
            continue
        key = hdr["key"].strip() or f["filename_key"]
        if not key:
            held_prepare.append({"id": fid, "name": f["name"], "reason": "missing session key"})
            continue

        in_rel = f"in/{fid}.txt"
        write_text(work / in_rel, content)
        entry = {
            "id": fid,
            "name": f["name"],
            "mimeType": f["mimeType"],
            "createdTime": f["createdTime"],
            "filename_key": f["filename_key"],
            "archive_name": f["archive_name"],
            "key": key,
            "source": hdr["source"],
            "date": hdr["date"],
            "header_broken": hdr["header_broken"],
            "is_auto": "-auto-" in key,
            "path": in_rel,
            "chars": len(content),
            "existing_archive_for_key": any(n.startswith(f"{f['filename_key']}.") for n in archive_names),
        }
        grouped.setdefault(key, []).append(entry)

    # Order key groups by oldest createdTime first, apply --max-keys batch limit
    ordered_keys = sorted(
        grouped.keys(),
        key=lambda k: min(item["createdTime"] for item in grouped[k]),
    )
    max_keys = max(1, int(args.max_keys))
    selected_keys = ordered_keys[:max_keys]
    backlog_keys = ordered_keys[max_keys:]

    key_groups = []
    for k in selected_keys:
        items = sorted(grouped[k], key=lambda x: x["createdTime"])
        key_groups.append({
            "key": k,
            "source": items[-1]["source"],
            "date": items[-1]["date"],
            "is_auto": any(i["is_auto"] for i in items),
            "files": items,
        })

    manifest = {
        "run_iso": utc_now_iso(),
        "today": today,
        "tmp_trashed": trashed_tmp,
        "dedup_trashed": dedup_trashed,
        "mirror_errors": mirror_errors,
        "root_ids": {name: info["id"] for name, info in root_by_name.items()},
        "mem_ids": {name[:-3]: info["id"] for name, info in mem_by_name.items() if name.endswith(".md")},
        "existing_mem_old_names": sorted(mem_old_names),
        "already_archived": already_archived,
        "empty_inputs": empty_inputs,
        "held_prepare": held_prepare,
        "versions": versions,
        "selected_keys": selected_keys,
        "backlog_keys": backlog_keys,
        "key_groups": key_groups,
        "existing_topics": sorted(p.stem for p in (work / "current" / "mem").glob("*.md")),
    }
    write_json(work / "manifest.json", manifest)

    print(f"PREPARE OK today={today}")
    print(f"  selected_keys={len(selected_keys)} backlog_keys={len(backlog_keys)} empty={len(empty_inputs)} already_archived={len(already_archived)} held_prepare={len(held_prepare)}")
    print(f"  existing_topics={len(manifest['existing_topics'])} tmp_trashed={len(trashed_tmp)} dedup_trashed={len(dedup_trashed)}")
    if selected_keys:
        print("  keys: " + ", ".join(selected_keys[:20]) + (" ..." if len(selected_keys) > 20 else ""))
    if mirror_errors:
        print(f"  WARNING mirror_errors={len(mirror_errors)}: {mirror_errors}")
    return 0


def cmd_stage_topics(args: argparse.Namespace) -> int:
    work = Path(args.work)
    manifest = read_json(work / "manifest.json")
    if not manifest:
        raise RuntimeError(f"manifest.json not found in {work}; run prepare first")

    today = manifest["today"]
    selected_set = set(manifest["selected_keys"])
    existing_mem_old_names = set(manifest.get("existing_mem_old_names", []))
    proposals_dir = work / "proposals" / "keys"
    key_files = sorted(proposals_dir.glob("*.json")) if proposals_dir.exists() else []

    staged_dir = work / "staged"
    if staged_dir.exists():
        shutil.rmtree(staged_dir)
    staged_dir.mkdir(parents=True, exist_ok=True)
    new_old_dir = work / "new" / "mem_old"
    if new_old_dir.exists():
        shutil.rmtree(new_old_dir)
    new_old_dir.mkdir(parents=True, exist_ok=True)

    proposals_by_key: dict[str, dict[str, Any]] = {}
    held_proposals: list[dict[str, str]] = []
    dup_notes: list[str] = []
    new_topic_notes: dict[str, str] = {}
    touched_topics: dict[str, dict[str, Any]] = {}
    dl_lines: list[str] = []

    for pf in key_files:
        try:
            prop = read_json(pf)
            if not isinstance(prop, dict):
                raise ValueError("proposal must be JSON object")
            key = str(prop.get("key") or pf.stem).strip()
            if key not in selected_set:
                raise ValueError(f"key not in manifest selected_keys: {key}")
            if key in proposals_by_key:
                raise ValueError(f"duplicate proposal file for key: {key}")
            prop["key"] = key
            proposals_by_key[key] = prop
        except Exception as e:
            held_proposals.append({"key": pf.stem, "reason": f"invalid proposal JSON: {e}"})

    for key in manifest["selected_keys"]:
        if key not in proposals_by_key:
            held_proposals.append({"key": key, "reason": "missing key proposal"})

    # Validate each proposal and group additions by topic
    for key in manifest["selected_keys"]:
        prop = proposals_by_key.get(key)
        if not prop:
            continue
        if prop.get("dup_of"):
            dup_notes.append(f"- dup: {sanitize_pipe(str(prop['dup_of']))} = {key}")
            continue
        if prop.get("skip"):
            continue

        facts = prop.get("facts") or []
        conflicts = prop.get("conflicts") or []
        if not isinstance(facts, list) or not isinstance(conflicts, list):
            held_proposals.append({"key": key, "reason": "facts/conflicts must be arrays"})
            continue

        # Validate facts per key
        per_topic_count: dict[str, int] = {}
        valid_facts: list[dict[str, Any]] = []
        bad_reason = ""
        for idx, fact in enumerate(facts):
            if not isinstance(fact, dict):
                bad_reason = f"fact[{idx}] not object"
                break
            topic = str(fact.get("topic", "")).strip()
            if not TOPIC_RE.match(topic):
                bad_reason = f"fact[{idx}] invalid topic: {topic}"
                break
            is_new = bool(fact.get("is_new", False))
            new_reason = str(fact.get("new_reason", "")).strip()
            existing_path = work / "current" / "mem" / f"{topic}.md"
            if is_new and not existing_path.exists() and not new_reason:
                bad_reason = f"fact[{idx}] new topic {topic} missing new_reason"
                break
            fdate = str(fact.get("date", "")).strip()
            if not DATE_RE.match(fdate):
                bad_reason = f"fact[{idx}] invalid date: {fdate}"
                break
            ftype = str(fact.get("type", "")).strip()
            if ftype not in ("", "D", "L"):
                bad_reason = f"fact[{idx}] invalid type: {ftype}"
                break
            content = sanitize_pipe(str(fact.get("content", "")).strip())
            if not content:
                bad_reason = f"fact[{idx}] empty content"
                break
            per_topic_count[topic] = per_topic_count.get(topic, 0) + 1
            if per_topic_count[topic] > 5:
                continue  # Enforce cap: at most 5 lines per key per topic
            valid_facts.append({
                "topic": topic,
                "is_new": is_new and not existing_path.exists(),
                "new_reason": new_reason,
                "date": fdate,
                "type": ftype,
                "content": content,
                "aliases_add": [str(x).strip() for x in (fact.get("aliases_add") or []) if str(x).strip()],
                "tags_add": [str(x).strip() for x in (fact.get("tags_add") or []) if str(x).strip()],
            })

        if bad_reason:
            held_proposals.append({"key": key, "reason": bad_reason})
            continue

        valid_conflicts: list[dict[str, Any]] = []
        for idx, cf in enumerate(conflicts):
            if not isinstance(cf, dict):
                continue
            topic = str(cf.get("topic", "")).strip()
            cdate = str(cf.get("date", today)).strip()
            ccontent = sanitize_pipe(str(cf.get("content", "")).strip())
            if TOPIC_RE.match(topic) and DATE_RE.match(cdate) and ccontent:
                valid_conflicts.append({"topic": topic, "date": cdate, "content": ccontent})

        for fact in valid_facts:
            topic = fact["topic"]
            slot = touched_topics.setdefault(topic, {
                "is_new": not (work / "current" / "mem" / f"{topic}.md").exists(),
                "keys": [],
                "new_lines": [],
                "aliases_add": [],
                "tags_add": [],
            })
            if key not in slot["keys"]:
                slot["keys"].append(key)
            log_line = f"{fact['date']}|{key}|{fact['type']}|{fact['content']}"
            slot["new_lines"].append(log_line)
            slot["aliases_add"].extend(fact["aliases_add"])
            slot["tags_add"].extend(fact["tags_add"])
            if fact["type"] in ("D", "L"):
                dl_lines.append(f"{topic}|{log_line}")
            if fact["is_new"] and topic not in new_topic_notes:
                new_topic_notes[topic] = sanitize_pipe(fact["new_reason"])

        for cf in valid_conflicts:
            topic = cf["topic"]
            slot = touched_topics.setdefault(topic, {
                "is_new": not (work / "current" / "mem" / f"{topic}.md").exists(),
                "keys": [],
                "new_lines": [],
                "aliases_add": [],
                "tags_add": [],
            })
            if key not in slot["keys"]:
                slot["keys"].append(key)
            slot["new_lines"].append(f"{cf['date']}|{key}||{cf['content']}")

    # Merge LOGs, deduplicate, sort, and seal overflow (> 30 lines)
    stage_info: dict[str, Any] = {
        "held_proposals": held_proposals,
        "dup_notes": dup_notes,
        "new_topic_notes": new_topic_notes,
        "accepted_keys": [],
        "topics": {},
    }
    held_key_set = {h["key"] for h in held_proposals}
    stage_info["accepted_keys"] = [k for k in manifest["selected_keys"] if k not in held_key_set]

    used_sealed_names: set[str] = set(existing_mem_old_names)
    for topic in sorted(touched_topics.keys()):
        slot = touched_topics[topic]
        old_path = work / "current" / "mem" / f"{topic}.md"
        if old_path.exists():
            parsed = parse_mem_file(read_text(old_path))
        else:
            parsed = {"aliases": [], "tags": [], "updated": today, "state_lines": [], "log_lines": []}

        # Deduplicate LOG lines by date|key|content (preserve existing line first)
        seen_facts: set[str] = set()
        merged_log: list[str] = []
        for line in parsed["log_lines"] + slot["new_lines"]:
            clean_line = line.strip()
            if not clean_line:
                continue
            dk = fact_dedup_key(clean_line)
            if dk in seen_facts:
                continue
            seen_facts.add(dk)
            merged_log.append(clean_line)

        merged_log.sort(key=log_sort_key)

        sealed_rel = ""
        if len(merged_log) > 30:
            overflow = len(merged_log) - 30
            to_seal = merged_log[:overflow]
            merged_log = merged_log[overflow:]
            sealed_name = f"{topic}.{today.replace('-', '')}.md"
            seq = 2
            while sealed_name in used_sealed_names:
                sealed_name = f"{topic}.{today.replace('-', '')}-{seq}.md"
                seq += 1
            used_sealed_names.add(sealed_name)
            sealed_content = f"v:1|topic:{topic}|sealed:{today}\n" + "\n".join(to_seal) + "\n"
            sealed_path = new_old_dir / sealed_name
            write_text(sealed_path, sealed_content)
            sealed_rel = f"new/mem_old/{sealed_name}"

        domain = topic.split("-", 1)[0]
        aliases = merge_unique_preserve(parsed["aliases"], slot["aliases_add"])
        if not aliases:
            aliases = [topic]
        tags = merge_unique_preserve(parsed["tags"], slot["tags_add"] or ([domain] if not parsed["tags"] else []))
        if not tags:
            tags = [domain]
        updated = newest_log_date(merged_log, today)

        staged_content = format_mem_file(aliases, tags, updated, parsed["state_lines"], merged_log)
        write_text(staged_dir / f"{topic}.md", staged_content)

        stage_info["topics"][topic] = {
            "is_new": slot["is_new"],
            "keys": sorted(slot["keys"]),
            "aliases": aliases,
            "tags": tags,
            "updated": updated,
            "sealed_rel": sealed_rel,
            "log_count": len(merged_log),
            "new_lines_count": len(slot["new_lines"]),
        }

    write_text(staged_dir / "dl_lines.txt", "\n".join(dl_lines) + ("\n" if dl_lines else ""))
    write_json(work / "stage_manifest.json", stage_info)

    print(f"STAGE OK accepted_keys={len(stage_info['accepted_keys'])} held_proposals={len(held_proposals)} touched_topics={len(touched_topics)}")
    for topic in sorted(touched_topics.keys()):
        info = stage_info["topics"][topic]
        tag = "NEW" if info["is_new"] else "UPD"
        sealed_msg = f" sealed={info['sealed_rel']}" if info["sealed_rel"] else ""
        print(f"  [{tag}] {topic}: log={info['log_count']} (+{info['new_lines_count']}){sealed_msg}")
    if dl_lines:
        print(f"  dl_lines={len(dl_lines)} -> work/staged/dl_lines.txt")
    return 0


def cmd_build_verify(args: argparse.Namespace) -> int:
    work = Path(args.work)
    manifest = read_json(work / "manifest.json")
    stage = read_json(work / "stage_manifest.json")
    if not manifest or not stage:
        raise RuntimeError("manifest.json or stage_manifest.json missing; run prepare and stage-topics first")

    today = manifest["today"]
    new_mem_dir = work / "new" / "mem"
    if new_mem_dir.exists():
        shutil.rmtree(new_mem_dir)
    new_mem_dir.mkdir(parents=True, exist_ok=True)

    states_dir = work / "proposals" / "states"
    verified_topics: dict[str, dict[str, Any]] = {}
    held_verify: list[dict[str, str]] = []
    held_keys: set[str] = set()
    sealed_to_upload: list[dict[str, str]] = []
    mem_to_upload: list[dict[str, str]] = []

    for topic in sorted(stage["topics"].keys()):
        tinfo = stage["topics"][topic]
        staged_parsed = parse_mem_file(read_text(work / "staged" / f"{topic}.md"))
        state_file = states_dir / f"{topic}.md"
        if state_file.exists():
            raw_state = read_text(state_file)
            state_lines = [
                l.rstrip() for l in raw_state.split("\n")
                if l.strip() and l.strip() != "# STATE"
            ]
        else:
            state_lines = staged_parsed["state_lines"]

        if not state_lines:
            reason = f"missing # STATE for {topic}"
            held_verify.append({"topic": topic, "keys": ",".join(tinfo["keys"]), "reason": reason})
            held_keys.update(tinfo["keys"])
            continue

        # Normalize pipe safety inside STATE lines not needed, only check <= 15 lines
        if len(state_lines) > 15:
            reason = f"STATE exceeds 15 lines ({len(state_lines)}) for {topic}"
            held_verify.append({"topic": topic, "keys": ",".join(tinfo["keys"]), "reason": reason})
            held_keys.update(tinfo["keys"])
            continue

        new_path = new_mem_dir / f"{topic}.md"
        content = format_mem_file(
            tinfo["aliases"],
            tinfo["tags"],
            tinfo["updated"],
            state_lines,
            staged_parsed["log_lines"],
        )
        write_text(new_path, content)

        old_path = work / "current" / "mem" / f"{topic}.md"
        sealed_path = (work / tinfo["sealed_rel"]) if tinfo.get("sealed_rel") else None
        ok, vout = run_verify(
            "mem",
            new_path,
            old_path if old_path.exists() else None,
            sealed_path if (old_path.exists() and sealed_path and sealed_path.exists()) else None,
        )
        if not ok:
            reason = f"verify.sh mem failed for {topic}: {vout}"
            held_verify.append({"topic": topic, "keys": ",".join(tinfo["keys"]), "reason": reason})
            held_keys.update(tinfo["keys"])
            new_path.unlink(missing_ok=True)
            continue

        verified_topics[topic] = {
            "aliases": tinfo["aliases"],
            "tags": tinfo["tags"],
            "updated": tinfo["updated"],
            "state_lines": state_lines,
            "keys": tinfo["keys"],
            "is_new": tinfo["is_new"],
        }
        if sealed_path and sealed_path.exists():
            sealed_to_upload.append({
                "name": sealed_path.name,
                "path": f"new/mem_old/{sealed_path.name}",
                "topic": topic,
            })
        mem_to_upload.append({
            "topic": topic,
            "name": f"{topic}.md",
            "path": f"new/mem/{topic}.md",
            "expectedId": manifest["mem_ids"].get(topic, ""),
            "keys": tinfo["keys"],
        })

    # Rebuild index.md deterministically from ALL current topics + verified updates
    all_topics_for_index: dict[str, dict[str, Any]] = {}
    for p in sorted((work / "current" / "mem").glob("*.md")):
        parsed = parse_mem_file(read_text(p))
        all_topics_for_index[p.stem] = parsed
    for topic, data in verified_topics.items():
        all_topics_for_index[topic] = data

    index_new_path = work / "new" / "index.md"
    index_old_path = work / "current" / "index.md"
    write_text(index_new_path, build_index_content(all_topics_for_index, today))
    idx_ok, idx_out = run_verify("index", index_new_path, index_old_path if index_old_path.exists() else None)
    if not idx_ok:
        raise RuntimeError(f"verify.sh index failed: {idx_out}")

    # Rebuild me.md deterministically
    me_updates_path = work / "proposals" / "me_updates.json"
    me_updates = read_json(me_updates_path) if me_updates_path.exists() else None
    me_old_text = read_text(work / "current" / "me.md") if (work / "current" / "me.md").exists() else f"v:1|updated:{today}\n"
    me_new_path = work / "new" / "me.md"
    write_text(me_new_path, apply_me_updates(me_old_text, me_updates, today))
    me_ok, me_out = run_verify("me", me_new_path)
    if not me_ok:
        raise RuntimeError(f"verify.sh me failed: {me_out}")

    # Determine keys eligible to archive
    accepted_keys = [k for k in stage["accepted_keys"] if k not in held_keys]
    accepted_set = set(accepted_keys)
    archive_files = []
    for grp in manifest["key_groups"]:
        if grp["key"] not in accepted_set:
            continue
        for f in grp["files"]:
            archive_files.append({
                "key": grp["key"],
                "id": f["id"],
                "name": f["name"],
                "archiveName": f["archive_name"],
            })

    # Notes for _status.md
    notes: list[str] = []
    for topic, reason in sorted(stage.get("new_topic_notes", {}).items()):
        if topic in verified_topics:
            notes.append(f"- new: {topic} <- {reason}")
    notes.extend(stage.get("dup_notes", []))
    for h in manifest.get("held_prepare", []):
        notes.append(f"- held({h.get('name') or h.get('id')}): {h['reason']}")
    for h in stage.get("held_proposals", []):
        notes.append(f"- held({h['key']}): {h['reason']}")
    for h in held_verify:
        notes.append(f"- held({h['topic']}): {h['reason']}")

    total_held = len(manifest.get("held_prepare", [])) + len(stage.get("held_proposals", [])) + len(held_keys)
    backlog = len(manifest.get("backlog_keys", []))
    result = "ok" if total_held == 0 else "partial"
    status_preview = format_status(
        utc_now_iso(),
        result,
        len(accepted_keys),
        total_held,
        backlog,
        manifest.get("versions", {}),
        notes,
    )
    write_text(work / "new" / "_status.md", status_preview)

    commit_plan = {
        "today": today,
        "sealed_to_upload": sealed_to_upload,
        "mem_to_upload": mem_to_upload,
        "root_to_upload": [
            {"name": "index.md", "path": "new/index.md", "expectedId": manifest["root_ids"].get("index.md", "")},
            {"name": "me.md", "path": "new/me.md", "expectedId": manifest["root_ids"].get("me.md", "")},
        ],
        "archive_files": archive_files,
        "trash_inbox": list(manifest.get("empty_inputs", [])) + list(manifest.get("already_archived", [])),
        "accepted_keys": accepted_keys,
        "held_prepare": manifest.get("held_prepare", []),
        "held_proposals": stage.get("held_proposals", []),
        "held_verify": held_verify,
        "held_keys": sorted(held_keys),
        "backlog_count": backlog,
        "versions": manifest.get("versions", {}),
        "notes": notes,
        "status_expected_id": manifest["root_ids"].get("_status.md", ""),
    }
    write_json(work / "commit_plan.json", commit_plan)

    print(f"BUILD-VERIFY OK result={result} verified_topics={len(verified_topics)} sealed={len(sealed_to_upload)} archive_files={len(archive_files)} held={total_held} backlog={backlog}")
    return 0


def cmd_commit(args: argparse.Namespace) -> int:
    work = Path(args.work)
    plan = read_json(work / "commit_plan.json")
    if not plan:
        raise RuntimeError("commit_plan.json missing; run build-verify first")

    if args.dry_run:
        print("DRY-RUN commit plan:")
        print(f"  mem/old uploads: {[x['name'] for x in plan['sealed_to_upload']]}")
        print(f"  mem uploads: {[x['name'] for x in plan['mem_to_upload']]}")
        print(f"  root uploads: {[x['name'] for x in plan['root_to_upload']]}")
        print(f"  archive files: {len(plan['archive_files'])}")
        print(f"  trash inbox (empty/already_archived): {len(plan['trash_inbox'])}")
        print("--- _status.md preview ---")
        print(read_text(work / "new" / "_status.md"), end="")
        return 0

    backend = get_backend(args)
    failed_topics: set[str] = set()
    commit_notes = list(plan.get("notes", []))

    # 1. Upload sealed mem/old files
    for item in plan.get("sealed_to_upload", []):
        try:
            backend.call("write_file", {
                "folder": "memOld",
                "name": item["name"],
                "content": read_text(work / item["path"]),
            })
        except Exception as e:
            failed_topics.add(item["topic"])
            commit_notes.append(f"- error(mem/old/{item['name']}): {e}")

    # 2. Upload mem/<topic>.md (skip topics whose sealed upload failed)
    failed_keys_runtime: set[str] = set()
    for item in plan.get("mem_to_upload", []):
        if item["topic"] in failed_topics:
            failed_keys_runtime.update(item.get("keys", []))
            continue
        try:
            backend.call("write_file", {
                "folder": "mem",
                "name": item["name"],
                "content": read_text(work / item["path"]),
                "expectedId": item.get("expectedId", ""),
            })
        except Exception as e:
            failed_topics.add(item["topic"])
            failed_keys_runtime.update(item.get("keys", []))
            commit_notes.append(f"- error(mem/{item['name']}): {e}")

    # 3. Upload index.md and me.md
    root_failed = False
    for item in plan.get("root_to_upload", []):
        try:
            backend.call("write_file", {
                "folder": "root",
                "name": item["name"],
                "content": read_text(work / item["path"]),
                "expectedId": item.get("expectedId", ""),
            })
        except Exception as e:
            root_failed = True
            commit_notes.append(f"- error({item['name']}): {e}")

    # 4. Archive inbox files for keys whose target topics all succeeded
    archived_keys: set[str] = set()
    archive_modes: dict[str, int] = {}
    for item in plan.get("archive_files", []):
        if item["key"] in failed_keys_runtime:
            continue
        try:
            res = backend.call("archive_file", {
                "id": item["id"],
                "archiveName": item["archiveName"],
            })
            mode = str(res.get("mode", "ok"))
            archive_modes[mode] = archive_modes.get(mode, 0) + 1
            archived_keys.add(item["key"])
        except Exception as e:
            failed_keys_runtime.add(item["key"])
            commit_notes.append(f"- error(archive/{item['name']}): {e}")

    # 5. Trash empty and already_archived inbox originals
    trash_ids = [x["id"] for x in plan.get("trash_inbox", [])]
    trashed_count = 0
    if trash_ids:
        tr = backend.call("trash_files", {"ids": trash_ids, "allowedFolders": ["inbox"]})
        trashed_count = len(tr.get("trashed", []))
        for tid, err in (tr.get("errors") or {}).items():
            commit_notes.append(f"- error(trash_inbox/{tid}): {err}")

    # 6. Final _status.md
    processed = len([k for k in plan.get("accepted_keys", []) if k not in failed_keys_runtime])
    total_held = (
        len(plan.get("held_prepare", []))
        + len(plan.get("held_proposals", []))
        + len(set(plan.get("held_keys", [])) | failed_keys_runtime)
    )
    if root_failed and processed == 0:
        result = "error"
    elif total_held > 0 or root_failed or failed_topics:
        result = "partial"
    else:
        result = "ok"

    final_status = format_status(
        utc_now_iso(),
        result,
        processed,
        total_held,
        int(plan.get("backlog_count", 0)),
        plan.get("versions", {}),
        commit_notes,
    )
    backend.call("write_file", {
        "folder": "root",
        "name": "_status.md",
        "content": final_status,
        "expectedId": plan.get("status_expected_id", ""),
    })

    print(f"COMMIT OK result={result} processed={processed} held={total_held} backlog={plan.get('backlog_count', 0)} archive_modes={archive_modes} trashed_inbox={trashed_count}")
    return 0 if result != "error" else 1


def cmd_write_error(args: argparse.Namespace) -> int:
    backend = get_backend(args)
    status = format_status(utc_now_iso(), "error", 0, 0, 0, {}, [f"- error: {args.reason}"])
    backend.call("write_file", {"folder": "root", "name": "_status.md", "content": status})
    print("WROTE result:error to _status.md")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="AI Brain v2.0 deterministic ingest engine")
    p.add_argument("--mock-dir", default=None, help="Use local mock Drive directory instead of Apps Script Bridge")
    sub = p.add_subparsers(dest="command", required=True)

    sp = sub.add_parser("ping")
    sp.set_defaults(func=cmd_ping)

    su = sub.add_parser("upload-sys")
    su.add_argument("contract_path")
    su.add_argument("ingest_path")
    su.set_defaults(func=cmd_upload_sys)

    spr = sub.add_parser("prepare")
    spr.add_argument("--max-keys", type=int, default=40)
    spr.add_argument("--work", default="work")
    spr.set_defaults(func=cmd_prepare)

    sst = sub.add_parser("stage-topics")
    sst.add_argument("--work", default="work")
    sst.set_defaults(func=cmd_stage_topics)

    sbv = sub.add_parser("build-verify")
    sbv.add_argument("--work", default="work")
    sbv.set_defaults(func=cmd_build_verify)

    scm = sub.add_parser("commit")
    scm.add_argument("--work", default="work")
    scm.add_argument("--dry-run", action="store_true")
    scm.set_defaults(func=cmd_commit)

    swe = sub.add_parser("write-error")
    swe.add_argument("reason")
    swe.set_defaults(func=cmd_write_error)

    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
