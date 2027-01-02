#!/usr/bin/env python3
"""Comprehensive unit & integration tests for repo/ops.py (MockBackend + verify.sh)."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_DIR = Path(__file__).resolve().parent.parent
OPS_PY = REPO_DIR / "ops.py"


def run_ops(mock_dir: Path, work_dir: Path, *args: str, env_extra: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ)
    env["AI_BRAIN_TODAY"] = "2027-01-05"
    env.pop("AI_BRAIN_BRIDGE_URL", None)
    env.pop("AI_BRAIN_BRIDGE_TOKEN", None)
    if env_extra:
        env.update(env_extra)
    cmd = [sys.executable, str(OPS_PY), "--mock-dir", str(mock_dir), *args]
    if args and args[0] in ("prepare", "stage-topics", "build-verify", "commit"):
        cmd.extend(["--work", str(work_dir)])
    return subprocess.run(cmd, cwd=str(REPO_DIR), capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)


def write_file(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as f:
        f.write(text)


class OpsIntegrationTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="aibrain_ops_test_"))
        self.drive = self.tmp / "drive"
        self.work = REPO_DIR / "work" / f"_test_{self.tmp.name}"
        for sub in ("inbox", "archive", "mem", "mem/old", "_tmp", "_sys"):
            (self.drive / sub).mkdir(parents=True, exist_ok=True)
        write_file(self.drive / "_sys" / "contract.md", "# contract v1\n")
        write_file(self.drive / "_status.md", "v:1|run:2026-12-29T00:00:00Z|result:ok\nprocessed:0|held:0|backlog:0|versions:\n")
        write_file(self.drive / "index.md", "v:1|updated:2026-12-29\ncode-alpha|2026-12-20|알파, alpha|기존 결론\n")
        write_file(self.drive / "me.md", "v:1|updated:2026-12-29\n?단순한 구조를 선호한다|근거:code-alpha|n:2|last:2026-12-20\n기존 폐기 가설|근거:code-alpha|n:3|last:2026-12-01\n")

        # Existing topic with 29 LOG lines so adding 3 lines triggers sealing > 30 lines
        log_lines = [f"2026-11-{i:02d}|old-k{i:02d}||기존 사실 {i}" for i in range(1, 30)]
        write_file(
            self.drive / "mem" / "code-alpha.md",
            "---\naliases: [알파, alpha]\ntags: [code]\nupdated: 2026-11-29\n---\n# STATE\n결론: 기존 결론\n미해결: 없음\n# LOG\n"
            + "\n".join(log_lines) + "\n",
        )
        # Leftover file in _tmp
        write_file(self.drive / "_tmp" / "stale.md", "stale temp")
        # Already archived copy stub
        write_file(self.drive / "inbox" / "MEM_20261228-1000-gemini-dup.md", "v:1|source:gemini-app|key:20261228-1000-gemini-dup|date:2026-12-28\n## 1. old\n")
        os.utime(self.drive / "inbox" / "MEM_20261228-1000-gemini-dup.md", (1798452000, 1798452000))
        # Empty input
        write_file(self.drive / "inbox" / "MEM_20261230-0100-gemini-emp.md", "   \n\n")
        # Unsupported version v:2
        write_file(self.drive / "inbox" / "MEM_20261230-0200-gemini-v2x.md", "v:2|source:gemini-app|key:20261230-0200-gemini-v2x|date:2026-12-30\n## 1. future\n")
        # Broken header input
        write_file(self.drive / "inbox" / "MEM_20261230-0300-gemini-brk.md", "broken header line\n내용 있음\n")
        # Normal key 1 (updates code-alpha + creates code-beta)
        write_file(self.drive / "inbox" / "MEM_20261230-0400-gemini-k01.md", "v:1|source:gemini-app|key:20261230-0400-gemini-k01|date:2026-12-30\n## 1. 결정\n요청: 설계\n결과: 확정\n")
        # Normal key 2 (Google Doc stub updating code-alpha, triggers readonly copy fallback)
        write_file(self.drive / "inbox" / "MEM_20261230-0500-gemini-k02.gdoc", json.dumps({"text": "v:1|source:gemini-app|key:20261230-0500-gemini-k02|date:2026-12-30\n## 1. 문서 입력\n요청: 테스트\n결과: Google Doc 파싱 OK\n"}, ensure_ascii=False))
        # Normal key 3 (excluded when --max-keys 3 if broken header counts as key 1)
        write_file(self.drive / "inbox" / "MEM_20261230-0600-gemini-k03.md", "v:1|source:gemini-app|key:20261230-0600-gemini-k03|date:2026-12-30\n## 1. 백로그\n요청: 다음 실행용\n결과: 대기\n")

        # Initialize mock metadata so we can add exact archive match, duplicate file in mem, and readonly flag
        p = run_ops(self.drive, self.work, "ping")
        self.assertEqual(p.returncode, 0, p.stderr + p.stdout)
        meta_path = self.drive / "_mock_meta.json"
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        # Register already-archived file with matching UTC timestamp of MEM_20261228-1000-gemini-dup.md
        dup_info = next(v for v in meta["files"].values() if v["name"] == "MEM_20261228-1000-gemini-dup.md")
        ts = dup_info["createdTime"].replace("-", "").replace(":", "").replace("T", "").replace("Z", "")
        write_file(self.drive / "archive" / f"20261228-1000-gemini-dup.{ts}.md", "already archived")
        # Mark .gdoc file readonly to test copy fallback
        for v in meta["files"].values():
            if v["name"].endswith(".gdoc"):
                v["readonly"] = True
        # Add an older duplicate entry in mem/ for code-alpha.md
        dup_mem_path = self.drive / "mem" / "_dup_old_alpha"
        write_file(dup_mem_path, "old duplicate")
        meta["files"]["mock-dup-alpha"] = {
            "id": "mock-dup-alpha",
            "folder": "mem",
            "name": "code-alpha.md",
            "rel": "mem/_dup_old_alpha",
            "mimeType": "text/plain",
            "createdTime": "2025-01-01T00:00:00Z",
            "modifiedTime": "2025-01-01T00:00:00Z",
            "trashed": False,
            "readonly": False,
        }
        # Set deterministic createdTime ordering for inbox keys
        order_times = {
            "MEM_20261230-0300-gemini-brk.md": "2026-12-29T18:00:00Z",
            "MEM_20261230-0400-gemini-k01.md": "2026-12-29T19:00:00Z",
            "MEM_20261230-0500-gemini-k02.gdoc": "2026-12-29T20:00:00Z",
            "MEM_20261230-0600-gemini-k03.md": "2026-12-29T21:00:00Z",
        }
        for v in meta["files"].values():
            if v["name"] in order_times:
                v["createdTime"] = order_times[v["name"]]
                v["modifiedTime"] = order_times[v["name"]]
        meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)
        shutil.rmtree(self.work, ignore_errors=True)

    def test_full_pipeline_and_idempotency(self) -> None:
        # 1. prepare with max-keys=3 -> k03 goes to backlog
        res = run_ops(self.drive, self.work, "prepare", "--max-keys", "3")
        self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
        manifest = json.loads((self.work / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["selected_keys"], [
            "20261230-0300-gemini-brk",
            "20261230-0400-gemini-k01",
            "20261230-0500-gemini-k02",
        ])
        self.assertEqual(manifest["backlog_keys"], ["20261230-0600-gemini-k03"])
        self.assertEqual(len(manifest["empty_inputs"]), 1)
        self.assertEqual(len(manifest["already_archived"]), 1)
        self.assertEqual(len(manifest["held_prepare"]), 1)
        self.assertEqual(len(manifest["tmp_trashed"]), 1)
        self.assertEqual(len(manifest["dedup_trashed"]), 1)

        # Verify Google Doc content was read properly
        k02_entry = next(g["files"][0] for g in manifest["key_groups"] if g["key"] == "20261230-0500-gemini-k02")
        self.assertIn("Google Doc 파싱 OK", (self.work / k02_entry["path"]).read_text(encoding="utf-8"))

        # Verify broken header flag
        brk_entry = next(g["files"][0] for g in manifest["key_groups"] if g["key"] == "20261230-0300-gemini-brk")
        self.assertTrue(brk_entry["header_broken"])

        # 2. write key proposals
        kdir = self.work / "proposals" / "keys"
        write_file(kdir / "20261230-0300-gemini-brk.json", json.dumps({
            "key": "20261230-0300-gemini-brk",
            "skip": False,
            "dup_of": None,
            "facts": [{
                "topic": "code-alpha",
                "is_new": False,
                "new_reason": "",
                "date": "2026-12-30",
                "type": "L",
                "content": "깨진 헤더 복구 테스트 <- 파이프라인 검증",
                "aliases_add": ["AlphaV2"],
                "tags_add": ["bridge"],
            }],
        }, ensure_ascii=False))
        write_file(kdir / "20261230-0400-gemini-k01.json", json.dumps({
            "key": "20261230-0400-gemini-k01",
            "skip": False,
            "dup_of": None,
            "facts": [
                {
                    "topic": "code-alpha",
                    "is_new": False,
                    "new_reason": "",
                    "date": "2026-12-30",
                    "type": "D",
                    "content": "정제 엔진을 Python ops.py 로 통일 <- 오류 제거 | x:LLM 직접 쓰기",
                },
                {
                    "topic": "code-beta",
                    "is_new": True,
                    "new_reason": "신규 주제 테스트",
                    "date": "2026-12-30",
                    "type": "D",
                    "content": "베타 기능 분리",
                    "aliases_add": ["베타"],
                    "tags_add": ["code"],
                },
                # Duplicate fact with same date/key/content should be deduplicated
                {
                    "topic": "code-alpha",
                    "is_new": False,
                    "new_reason": "",
                    "date": "2026-12-30",
                    "type": "D",
                    "content": "정제 엔진을 Python ops.py 로 통일 <- 오류 제거 | x:LLM 직접 쓰기",
                },
            ],
        }, ensure_ascii=False))
        write_file(kdir / "20261230-0500-gemini-k02.json", json.dumps({
            "key": "20261230-0500-gemini-k02",
            "skip": False,
            "dup_of": None,
            "facts": [{
                "topic": "code-alpha",
                "is_new": False,
                "new_reason": "",
                "date": "2026-12-30",
                "type": "",
                "content": "Google Doc 입력 파싱 확인",
            }],
        }, ensure_ascii=False))

        # 3. stage-topics -> triggers sealing for code-alpha (29 + 3 = 32 -> seal 2 lines)
        res = run_ops(self.drive, self.work, "stage-topics")
        self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
        stage = json.loads((self.work / "stage_manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(stage["topics"]["code-alpha"]["log_count"], 30)
        self.assertTrue(stage["topics"]["code-alpha"]["sealed_rel"].endswith("code-alpha.20270105.md"))

        # 4. write STATE files + me_updates.json
        sdir = self.work / "proposals" / "states"
        write_file(sdir / "code-alpha.md", "# STATE\n결론: ops.py 결정론적 정제 엔진 채택\n미해결: 없음\n")
        write_file(sdir / "code-beta.md", "# STATE\n결론: 베타 분리 완료\n미해결: 없음\n")
        write_file(self.work / "proposals" / "me_updates.json", json.dumps({
            "support": [{"claim": "단순한 구조를 선호한다", "topics": ["code-alpha"]}],
            "add": [{"claim": "자동 검증 게이트를 우선한다", "topics": ["code-alpha"]}],
            "delete": [{"claim": "기존 폐기 가설"}],
        }, ensure_ascii=False))

        # 5. build-verify
        res = run_ops(self.drive, self.work, "build-verify")
        self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
        me_new = (self.work / "new" / "me.md").read_text(encoding="utf-8")
        # n went from 2 to 3 -> '?' prefix removed
        self.assertIn("\n단순한 구조를 선호한다|근거:code-alpha|n:3|last:2027-01-05\n", me_new)
        self.assertIn("\n?자동 검증 게이트를 우선한다|근거:code-alpha|n:1|last:2027-01-05\n", me_new)
        self.assertNotIn("기존 폐기 가설", me_new)

        index_new = (self.work / "new" / "index.md").read_text(encoding="utf-8")
        self.assertIn("code-alpha|2026-12-30|알파, alpha, AlphaV2|ops.py 결정론적 정제 엔진 채택", index_new)
        self.assertIn("code-beta|2026-12-30|베타|베타 분리 완료", index_new)

        # 6. commit --dry-run does not mutate drive
        res = run_ops(self.drive, self.work, "commit", "--dry-run")
        self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
        self.assertFalse((self.drive / "mem" / "code-beta.md").exists())

        # 7. real commit
        res = run_ops(self.drive, self.work, "commit")
        self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
        self.assertIn("result=partial", res.stdout)  # v:2 file was held
        self.assertIn("processed=3", res.stdout)
        self.assertIn("backlog=1", res.stdout)
        self.assertIn("'moved': 2", res.stdout)
        self.assertIn("'copied': 1", res.stdout)
        self.assertTrue((self.drive / "mem" / "code-beta.md").exists())
        self.assertTrue((self.drive / "mem" / "old" / "code-alpha.20270105.md").exists())
        # Readonly .gdoc stayed in inbox while a copy landed in archive
        self.assertTrue((self.drive / "inbox" / "MEM_20261230-0500-gemini-k02.gdoc").exists())
        self.assertTrue(any(p.name.startswith("20261230-0500-gemini-k02.") for p in (self.drive / "archive").iterdir()))
        # Empty and already_archived originals trashed
        self.assertFalse((self.drive / "inbox" / "MEM_20261230-0100-gemini-emp.md").exists())
        self.assertFalse((self.drive / "inbox" / "MEM_20261228-1000-gemini-dup.md").exists())
        # code-alpha kept its original file ID (in-place update)
        meta_after = json.loads((self.drive / "_mock_meta.json").read_text(encoding="utf-8"))
        alpha_matches = [v for v in meta_after["files"].values() if v["folder"] == "mem" and v["name"] == "code-alpha.md" and not v["trashed"]]
        self.assertEqual(len(alpha_matches), 1)
        # Re-run prepare: only backlog key k03 remains (k02 copy is skipped as already_archived!)
        res = run_ops(self.drive, self.work, "prepare", "--max-keys", "10")
        self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
        manifest2 = json.loads((self.work / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest2["selected_keys"], ["20261230-0600-gemini-k03"])
        self.assertEqual(len(manifest2["already_archived"]), 1)

    def test_verify_failure_isolates_only_bad_topic(self) -> None:
        res = run_ops(self.drive, self.work, "prepare", "--max-keys", "10")
        self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
        kdir = self.work / "proposals" / "keys"
        for k, topic, is_new in [
            ("20261230-0300-gemini-brk", "code-alpha", False),
            ("20261230-0400-gemini-k01", "code-beta", True),
            ("20261230-0500-gemini-k02", "code-alpha", False),
            ("20261230-0600-gemini-k03", "code-beta", False),
        ]:
            write_file(kdir / f"{k}.json", json.dumps({
                "key": k,
                "skip": False,
                "dup_of": None,
                "facts": [{
                    "topic": topic,
                    "is_new": is_new,
                    "new_reason": "테스트" if is_new else "",
                    "date": "2026-12-30",
                    "type": "D",
                    "content": f"사실 {k}",
                }],
            }, ensure_ascii=False))
        res = run_ops(self.drive, self.work, "stage-topics")
        self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
        # Put >15 lines in code-alpha STATE so it fails verify, keep code-beta valid
        sdir = self.work / "proposals" / "states"
        write_file(sdir / "code-alpha.md", "# STATE\n" + "\n".join(f"줄{i}: 값" for i in range(1, 18)) + "\n")
        write_file(sdir / "code-beta.md", "# STATE\n결론: 정상 통과\n미해결: 없음\n")

        res = run_ops(self.drive, self.work, "build-verify")
        self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
        plan = json.loads((self.work / "commit_plan.json").read_text(encoding="utf-8"))
        self.assertEqual([m["topic"] for m in plan["mem_to_upload"]], ["code-beta"])
        self.assertEqual(sorted(plan["accepted_keys"]), ["20261230-0400-gemini-k01", "20261230-0600-gemini-k03"])
        self.assertEqual(sorted(plan["held_keys"]), ["20261230-0300-gemini-brk", "20261230-0500-gemini-k02"])

    def test_write_error_and_me_cap(self) -> None:
        # 105 me.md entries should be trimmed to <= 100
        old_me = "v:1|updated:2026-12-01\n" + "\n".join(f"?항목 {i}|근거:code-alpha|n:1|last:2026-12-01" for i in range(105)) + "\n"
        sys.path.insert(0, str(REPO_DIR))
        import ops
        trimmed = ops.apply_me_updates(old_me, {"add": [{"claim": "새 항목", "topics": ["code-alpha"], "n": 4}]}, "2027-01-05")
        lines = [l for l in trimmed.splitlines() if l.strip()]
        self.assertEqual(len(lines), 101)  # 1 header + 100 entries
        self.assertIn("새 항목|근거:code-alpha|n:4|last:2027-01-05", trimmed)

        # write-error sets result:error
        res = run_ops(self.drive, self.work, "write-error", "simulated bridge failure")
        self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
        st = (self.drive / "_status.md").read_text(encoding="utf-8")
        self.assertIn("result:error", st)
        self.assertIn("simulated bridge failure", st)

    def test_upload_sys(self) -> None:
        contract_sample = self.tmp / "contract_sample.md"
        write_file(contract_sample, "# contract v1\n")
        res = run_ops(
            self.drive,
            self.work,
            "upload-sys",
            str(contract_sample),
            str(REPO_DIR / "ingest.md"),
        )
        self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
        self.assertIn("contract v1", (self.drive / "_sys" / "contract.md").read_text(encoding="utf-8"))
        self.assertIn("ingest v2", (self.drive / "_sys" / "ingest.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(OpsIntegrationTest)
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    if not result.wasSuccessful():
        raise SystemExit(1)
    print("OK")
