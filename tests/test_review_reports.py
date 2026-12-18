from __future__ import annotations

import copy
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from localization_review.core import new_entry
from localization_review.manifest import build_manifest
from localization_review.reports import MARKER, render_reports, write_reports

ROOT = Path(__file__).resolve().parents[1]


def sample_manifest() -> dict:
    pending = new_entry(
        "bq-pending-id", "betterquesting", "Pending", "待審",
        [{"translation_file": "translation/config/betterquesting/A.json", "json_path": "$.name"}],
    )
    changed = new_entry(
        "bq-changed-id", "betterquesting", "Heart Canister", "心臟罐",
        [{
            "source_file": "original/betterquesting/A.json",
            "translation_file": "translation/config/betterquesting/A.json",
            "json_path": "$.desc",
        }],
    )
    changed["review"].update({
        "status": "changed",
        "categories": ["terminology"],
        "approved_translation": "生命罐",
        "reason": "符合既有術語",
        "evidence": ["Scaling Health 使用生命相關術語"],
        "affected_files": ["scripts/quest_zh_tw_cache.json", "translation/config/betterquesting/A.json"],
        "affected_rules": ["Heart Canister -> 生命罐"],
        "overrides": [{
            "source_file": "original/betterquesting/A.json",
            "json_path": "$.desc",
            "translation": "此處的生命容器",
            "reason": "此任務上下文指稱容器",
        }],
    })
    preserved = new_entry(
        "bq-preserved-id", "betterquesting", "RF", "RF",
        [{"translation_file": "translation/config/betterquesting/A.json", "json_path": "$.name"}],
    )
    preserved["review"].update({
        "status": "intentionally_preserved",
        "categories": ["proper_name"],
        "reason": "RF 是玩家熟悉的能量單位縮寫",
        "evidence": ["模組介面使用 RF"],
    })
    question = new_entry(
        "needs-user-id", "enchiridion", "Pun Name", "雙關名稱",
        [{
            "translation_file": "translation/config/enchiridion/books/Guide.json",
            "json_path": "$.displayName",
            "canonical_file": "books/Guide.json",
        }],
    )
    question["review"].update({
        "status": "needs_user",
        "reason": "需要確認是否保留雙關",
        "evidence": ["原文可解讀為兩個名稱"],
    })
    return {
        "schema_version": 1,
        "project_version": "1.30",
        "betterquesting_cache_only_sources": [
            "Bauble Breaker",
            "Extreme Crafting",
            "Laser Drill Precharger",
            "Spectral Dragon",
        ],
        "entries": [pending, changed, preserved, question],
    }


def snapshot_files(root: Path) -> dict[str, bytes]:
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


class ReportTests(unittest.TestCase):
    def test_reports_include_statuses_change_evidence_and_cache_diagnostics(self) -> None:
        reports = render_reports(sample_manifest())
        combined = "\n".join(reports.values())
        self.assertIn(Path("index.md"), reports)
        self.assertIn("已修改 | 1", reports[Path("index.md")])
        self.assertIn("待使用者裁定 | 1", reports[Path("index.md")])
        self.assertIn("稽核優先級", reports[Path("index.md")])
        for source in (
            "Bauble Breaker",
            "Extreme Crafting",
            "Laser Drill Precharger",
            "Spectral Dragon",
        ):
            self.assertIn(f"`{source}`", reports[Path("index.md")])
        self.assertIn(
            "僅作無出現位置的診斷，不計入審查單位或出現位置統計。",
            reports[Path("index.md")],
        )
        self.assertIn("修改前", combined)
        self.assertIn("修改後", combined)
        self.assertIn("判斷依據", combined)
        self.assertIn("受影響檔案", combined)
        self.assertIn("needs-user-id", reports[Path("open-questions.md")])

    def test_reports_render_decision_rationale_evidence_and_override_details(self) -> None:
        reports = render_reports(sample_manifest())
        combined = "\n".join(reports.values())
        questions = reports[Path("open-questions.md")]

        self.assertIn("RF 是玩家熟悉的能量單位縮寫", combined)
        self.assertIn("模組介面使用 RF", combined)
        self.assertIn("需要確認是否保留雙關", questions)
        self.assertIn("原文可解讀為兩個名稱", questions)
        self.assertIn("original/betterquesting/A.json", combined)
        self.assertIn("$.desc", combined)
        self.assertIn("此處的生命容器", combined)
        self.assertIn("此任務上下文指稱容器", combined)

    def test_index_links_every_generated_report_in_deterministic_order(self) -> None:
        manifest = build_manifest(ROOT)
        index = render_reports(manifest)[Path("index.md")]
        links = re.findall(r"\]\(([^)]+)\)", index)
        expected = [
            *[f"betterquesting/batch-{number:03d}.md" for number in range(1, 20)],
            "enchiridion/books-blood-magic-blood-altar-upgrades-json-d9017ec2.md",
            "enchiridion/books-craft-of-the-titans-guide-json-24cd39c8.md",
            "enchiridion/books-day-one-json-f96d5752.md",
            "enchiridion/templates-new-template1-1483916240547-json-d7ed729b.md",
            "open-questions.md",
        ]
        self.assertEqual(links, expected)

    def test_open_questions_are_sorted_by_stable_id(self) -> None:
        manifest = sample_manifest()
        additional_question = new_entry(
            "needs-user-a-id", "enchiridion", "Another Pun", "另一個雙關",
            [{
                "translation_file": "translation/config/enchiridion/books/Guide.json",
                "json_path": "$.title",
                "canonical_file": "books/Guide.json",
            }],
        )
        additional_question["review"].update({
            "status": "needs_user", "reason": "需要確認另一個雙關",
        })
        manifest["entries"].append(additional_question)
        reversed_manifest = copy.deepcopy(manifest)
        reversed_manifest["entries"].reverse()

        questions = render_reports(manifest)[Path("open-questions.md")]
        reversed_questions = render_reports(reversed_manifest)[Path("open-questions.md")]

        self.assertEqual(questions, reversed_questions)
        self.assertLess(questions.index("needs-user-a-id"), questions.index("needs-user-id"))

    def test_cleanup_removes_only_generated_stale_reports(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            generated = root / "betterquesting" / "stale.md"
            personal = root / "betterquesting" / "notes.md"
            generated.parent.mkdir(parents=True)
            generated.write_text(MARKER + "\n", encoding="utf-8")
            personal.write_text("# Personal notes\n", encoding="utf-8")
            write_reports(root, {Path("index.md"): MARKER + "\n"})
            self.assertFalse(generated.exists())
            self.assertTrue(personal.exists())

    def test_staging_failure_leaves_existing_output_set_byte_identical(self) -> None:
        from localization_review.reports import write_review_outputs

        with tempfile.TemporaryDirectory() as directory:
            parent = Path(directory)
            root = parent / "1.30"
            (root / "betterquesting").mkdir(parents=True)
            (root / "review-manifest.json").write_bytes(b"old manifest\n")
            (root / "index.md").write_bytes((MARKER + "\nold index\n").encode())
            (root / "betterquesting" / "stale.md").write_bytes(
                (MARKER + "\nold stale\n").encode()
            )
            (root / "betterquesting" / "notes.md").write_bytes(b"manual notes\n")
            before = snapshot_files(root)

            with self.assertRaises(OSError):
                write_review_outputs(
                    root,
                    "new manifest\n",
                    {
                        Path("index.md"): MARKER + "\nnew index\n",
                        Path("zz-blocked.md"): MARKER + "\nstaged file\n",
                        Path("zz-blocked.md/report.md"): MARKER + "\nwrite fails\n",
                    },
                )

            self.assertEqual(snapshot_files(root), before)
            self.assertFalse(
                any(path.name.startswith(".localization-review-stage-") for path in parent.iterdir())
            )

    def test_success_replaces_expected_outputs_before_removing_generated_stale_files(self) -> None:
        from localization_review.reports import write_review_outputs

        with tempfile.TemporaryDirectory() as directory:
            parent = Path(directory)
            root = parent / "1.30"
            stale = root / "betterquesting" / "stale.md"
            manual = root / "betterquesting" / "notes.md"
            stale.parent.mkdir(parents=True)
            (root / "review-manifest.json").write_text("old manifest\n", encoding="utf-8")
            (root / "index.md").write_text(MARKER + "\nold index\n", encoding="utf-8")
            stale.write_text(MARKER + "\nold stale\n", encoding="utf-8")
            manual.write_text("manual notes\n", encoding="utf-8")
            real_unlink = Path.unlink

            def observing_unlink(path: Path, *args: object, **kwargs: object) -> None:
                if path == stale:
                    self.assertEqual(
                        (root / "review-manifest.json").read_text(encoding="utf-8"),
                        "new manifest\n",
                    )
                    self.assertEqual(
                        (root / "index.md").read_text(encoding="utf-8"),
                        MARKER + "\nnew index\n",
                    )
                real_unlink(path, *args, **kwargs)

            with patch.object(Path, "unlink", autospec=True, side_effect=observing_unlink):
                write_review_outputs(
                    root,
                    "new manifest\n",
                    {
                        Path("index.md"): MARKER + "\nnew index\n",
                        Path("betterquesting/new.md"): MARKER + "\nnew report\n",
                    },
                )

            self.assertFalse(stale.exists())
            self.assertEqual(manual.read_text(encoding="utf-8"), "manual notes\n")
            self.assertEqual(
                (root / "betterquesting" / "new.md").read_text(encoding="utf-8"),
                MARKER + "\nnew report\n",
            )
            self.assertFalse(
                any(path.name.startswith(".localization-review-stage-") for path in parent.iterdir())
            )


if __name__ == "__main__":
    unittest.main()
