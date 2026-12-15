from __future__ import annotations

import sys
from pathlib import Path

_ENGINE_DIR = str(Path(__file__).resolve().parent)
if _ENGINE_DIR not in sys.path:
    sys.path.insert(0, _ENGINE_DIR)

import json
import tempfile
import unittest

from generate_t28_evaluation import (
    HAS_MATPLOTLIB,
    build_t28_evaluation,
    compute_paired_stats,
    render_t28_markdown_report,
)


def _make_sample_participants(n: int) -> list[dict]:
    records = []
    for i in range(1, n + 1):
        order = "AB" if i % 2 == 1 else "BA"
        a_low = 2 if i % 2 == 1 else 3
        a_mid = 3 if i % 3 != 0 else 2
        b_high = 5 if i % 4 != 0 else 4
        b_mid = 4 if i % 2 == 1 else 5
        records.append(
            {
                "participant_id": f"U{i:02d}",
                "consent": True,
                "order": order,
                "likert_a": {
                    "Q1": a_low, "Q2": 2, "Q3": a_mid,
                    "Q4": a_low, "Q5": 2, "Q6": a_mid,
                    "Q7": 2, "Q8": a_low, "Q9": 2,
                    "Q10": a_low, "Q11": a_mid, "Q12": 2,
                },
                "likert_b": {
                    "Q1": b_mid, "Q2": b_high, "Q3": b_mid,
                    "Q4": b_mid, "Q5": b_high, "Q6": b_mid,
                    "Q7": b_high, "Q8": b_mid, "Q9": b_high,
                    "Q10": b_high, "Q11": b_mid, "Q12": b_mid,
                },
                "version_a": {
                    "T1_understand_sec": 4.2 + (i % 3) * 0.3,
                    "T2_fp_handle_sec": 5.8 + (i % 4) * 0.4,
                    "T3_camera_fix_sec": 5.5 + (i % 2) * 0.5,
                    "T4_quiz_time_sec": 235.0 + (i % 5) * 3.0,
                    "quiz_score": 4,
                },
                "version_b": {
                    "T1_understand_sec": 2.0 + (i % 3) * 0.2,
                    "T2_fp_handle_sec": 2.2 + (i % 4) * 0.2,
                    "T3_camera_fix_sec": 2.6 + (i % 2) * 0.3,
                    "T4_quiz_time_sec": 220.0 + (i % 5) * 2.5,
                    "quiz_score": 4,
                },
                "preference_Q13": "B",
            }
        )
    return records


class TestT28EvaluationPipeline(unittest.TestCase):
    def test_empty_inputs_produce_honest_na_and_non_causal_guardrails(self):
        """Khi chưa có dữ liệu thực đo, xuất N/A và giữ đầy đủ tuyên bố giới hạn nhân quả."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            res = build_t28_evaluation(
                hci_json_path=tmp / "missing_hci.json",
                ai_metrics_json_path=tmp / "missing_ai.json",
                figures_dir=tmp / "figs",
            )
            self.assertFalse(res.has_hci_data)
            self.assertFalse(res.has_ai_data)
            self.assertEqual(res.hci_sample_size, 0)
            self.assertIn("NO_DATA", res.hci_power_status)

            md = render_t28_markdown_report(res)
            self.assertIn("N/A", md)
            self.assertIn("Không suy diễn hiệu quả ngăn chặn gian lận thực tế", md)
            self.assertIn("Không suy diễn tác động học tập dài hạn", md)

    def test_underpowered_sample_warning_when_n_less_than_20(self):
        """Nếu số mẫu thực tế N < 20, tự động gắn cảnh báo UNDERPOWERED."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            hci_file = tmp / "hci.json"
            hci_file.write_text(json.dumps({"participants": _make_sample_participants(8)}), encoding="utf-8")

            res = build_t28_evaluation(hci_json_path=hci_file, figures_dir=None)
            self.assertTrue(res.has_hci_data)
            self.assertEqual(res.hci_sample_size, 8)
            self.assertIn("UNDERPOWERED", res.hci_power_status)

    def test_full_sample_paired_stats_and_chart_generation(self):
        """Khi đủ mẫu N=20 và có metrics AI, tính đúng thống kê bắt cặp và xuất đủ 3 biểu đồ (nếu có matplotlib)."""
        st = compute_paired_stats([2.0, 3.0, 2.5, 2.5], [4.0, 5.0, 4.5, 4.5])
        self.assertEqual(st["mean_diff_b_minus_a"], 2.0)
        self.assertEqual(st["sd_diff"], 0.0)

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            hci_file = tmp / "hci.json"
            hci_file.write_text(json.dumps({"participants": _make_sample_participants(20)}), encoding="utf-8")

            ai_file = tmp / "ai.json"
            ai_payload = {
                "has_labeled_evaluation": True,
                "split_name": "final_test",
                "evaluated_clip_ids": ["pilot_p02_one_take", "pilot_p03_one_take"],
                "total_duration_ms": 240000,
                "micro_precision": 0.88,
                "micro_recall": 0.84,
                "micro_f1": 0.8595,
                "total_fp_per_minute": 0.25,
                "per_class": {
                    "EYES_CLOSED": {"gt_count": 5, "pred_count": 5, "tp": 5, "fp": 0, "fn": 0, "precision": 1.0, "recall": 1.0, "f1": 1.0, "fp_per_minute": 0.0},
                    "MOUTH_OPEN": {"gt_count": 4, "pred_count": 5, "tp": 4, "fp": 1, "fn": 0, "precision": 0.8, "recall": 1.0, "f1": 0.8889, "fp_per_minute": 0.25},
                    "HEAD_TURNED": {"gt_count": 6, "pred_count": 5, "tp": 5, "fp": 0, "fn": 1, "precision": 1.0, "recall": 0.8333, "f1": 0.9091, "fp_per_minute": 0.0},
                    "FACE_NOT_DETECTED": {"gt_count": 3, "pred_count": 3, "tp": 3, "fp": 0, "fn": 0, "precision": 1.0, "recall": 1.0, "f1": 1.0, "fp_per_minute": 0.0},
                    "MULTIPLE_FACES": {"gt_count": 2, "pred_count": 2, "tp": 2, "fp": 0, "fn": 0, "precision": 1.0, "recall": 1.0, "f1": 1.0, "fp_per_minute": 0.0},
                },
            }
            ai_file.write_text(json.dumps(ai_payload), encoding="utf-8")

            fig_dir = tmp / "figures"
            res = build_t28_evaluation(hci_json_path=hci_file, ai_metrics_json_path=ai_file, figures_dir=fig_dir)
            self.assertEqual(res.hci_sample_size, 20)
            self.assertIn("TARGET_MET", res.hci_power_status)
            self.assertTrue(res.has_ai_data)
            self.assertGreater(res.hci_dimensions["fairness"]["mean_b"], res.hci_dimensions["fairness"]["mean_a"])
            self.assertIsNotNone(res.hci_dimensions["fairness"]["p_value"])

            if HAS_MATPLOTLIB:
                self.assertEqual(len(res.generated_figures), 3)
                for p_str in res.generated_figures:
                    self.assertTrue(Path(p_str).exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)