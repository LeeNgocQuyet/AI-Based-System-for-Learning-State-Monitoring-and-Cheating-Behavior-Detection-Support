from __future__ import annotations

import sys
from pathlib import Path

_ENGINE_DIR = str(Path(__file__).resolve().parent)
if _ENGINE_DIR not in sys.path:
    sys.path.insert(0, _ENGINE_DIR)

import copy
import unittest

from evaluator import (
    Interval,
    assert_split_access,
    evaluate_predictions,
    load_split_config,
    validate_split_integrity,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
SPLIT_CONFIG_PATH = REPO_ROOT / "docs" / "evaluation" / "evaluation-split.json"


class TestEvaluationProtocolAndSplit(unittest.TestCase):
    def test_repo_split_config_has_no_leakage(self):
        """File docs/evaluation/evaluation-split.json không trùng clip_id hoặc participant_id."""
        cfg = load_split_config(SPLIT_CONFIG_PATH)
        assert_split_access(cfg, target_split="tune_dev", mode="tune")
        assert_split_access(cfg, target_split="final_test", mode="final_report")

    def test_block_tuning_on_final_test_split(self):
        """Chặn mọi nỗ lực dùng tập final_test để tinh chỉnh ngưỡng (mode='tune')."""
        cfg = load_split_config(SPLIT_CONFIG_PATH)
        with self.assertRaises(PermissionError):
            assert_split_access(cfg, target_split="final_test", mode="tune")

    def test_detect_leakage_if_clip_duplicated(self):
        """Báo lỗi ngay nếu cố tình đưa cùng một clip_id vào cả tune_dev và final_test."""
        cfg = load_split_config(SPLIT_CONFIG_PATH)
        bad_cfg = copy.deepcopy(cfg)
        bad_cfg["splits"]["final_test"]["clip_ids"].append("pilot_p01_one_take")
        with self.assertRaises(ValueError):
            validate_split_integrity(bad_cfg)

    def test_frame_and_event_level_metrics_calculation(self):
        """Kiểm tra tính toán chính xác chỉ số Event-level (IoU >= 0.5) và Frame-level."""
        gt = [
            Interval("EYES_CLOSED", 5000, 10000),   # 5s
            Interval("HEAD_TURNED", 20000, 26000),  # 6s
        ]
        preds = [
            Interval("EYES_CLOSED", 5500, 10500),   # IoU = 4500 / 5500 = 0.818 >= 0.5 -> TP
            Interval("MOUTH_OPEN", 14000, 16000),   # Dự đoán nhầm -> FP
            # HEAD_TURNED bị bỏ sót -> FN
        ]
        metrics = evaluate_predictions(gt, preds, total_duration_ms=60000, iou_threshold=0.5, frame_step_ms=100)
        self.assertEqual(metrics.event_tp, 1)
        self.assertEqual(metrics.event_fp, 1)
        self.assertEqual(metrics.event_fn, 1)
        self.assertEqual(metrics.event_precision, 0.5)
        self.assertEqual(metrics.event_recall, 0.5)
        self.assertEqual(metrics.mean_onset_latency_ms, 500.0)
        self.assertEqual(metrics.fp_per_minute, 1.0)
        self.assertGreater(metrics.frame_f1, 0.0)


if __name__ == "__main__":
    unittest.main(verbosity=2)