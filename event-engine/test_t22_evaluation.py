from __future__ import annotations

import sys
from pathlib import Path

_ENGINE_DIR = str(Path(__file__).resolve().parent)
if _ENGINE_DIR not in sys.path:
    sys.path.insert(0, _ENGINE_DIR)

import tempfile
import unittest

from evaluate_t22_report import (
    compute_t22_metrics,
    render_markdown_report,
    run_evaluation_from_files,
)
from evaluator import Interval
from rules_config import EngineConfig

REPO_ROOT = Path(__file__).resolve().parent.parent
SPLIT_CONFIG_PATH = REPO_ROOT / "docs" / "evaluation" / "evaluation-split.json"
LABELS_PATH = REPO_ROOT / "docs" / "evaluation" / "pilot-labels.v1.json"


class TestT22MetricsAndConfusionMatrix(unittest.TestCase):
    def test_no_accuracy_claim_when_no_labeled_signals_exist(self):
        """
        Quy tắc bắt buộc T22: Không tuyên bố độ chính xác nếu không có test được gán nhãn / tín hiệu AI.
        """
        with tempfile.TemporaryDirectory() as empty_dir:
            report = run_evaluation_from_files(
                labels_path=LABELS_PATH,
                signals_dir=Path(empty_dir),
                split_config_path=SPLIT_CONFIG_PATH,
                split_name="tune_dev",
                mode="tune",
            )
            self.assertFalse(report.has_labeled_evaluation)
            self.assertIsNone(report.micro_precision)
            self.assertIsNone(report.micro_recall)
            self.assertIsNone(report.micro_f1)
            md = render_markdown_report(report)
            self.assertIn("N/A", md)
            self.assertIn("không đưa ra bất kỳ tuyên bố nào về độ chính xác", md)

    def test_per_class_metrics_and_confusion_matrix_calculation(self):
        """Kiểm tra tính Precision, Recall, F1, FP/min và Confusion Matrix cho từng loại event."""
        clip_records = [
            {
                "clip_id": "pilot_p01_one_take",
                "participant_id": "P01",
                "duration_ms": 120000,  # 2 phút
                "ground_truth": [
                    Interval("EYES_CLOSED", 17000, 22000),      # TP
                    Interval("MOUTH_OPEN", 27000, 31000),       # TP
                    Interval("HEAD_TURNED", 38000, 45000),      # Sẽ bị nhận nhầm thành EYES_CLOSED -> FN + cross-FP
                    Interval("FACE_NOT_DETECTED", 53000, 58000),  # Bị bỏ sót hoàn toàn -> MISSED (FN)
                ],
                "predictions": [
                    Interval("EYES_CLOSED", 17300, 22200),      # IoU = 4700/5200 = 0.903 >= 0.5 -> TP
                    Interval("MOUTH_OPEN", 27200, 31100),       # IoU = 3800/4100 = 0.926 >= 0.5 -> TP
                    Interval("EYES_CLOSED", 39000, 44000),      # Chồng lấp với HEAD_TURNED -> FP của EYES_CLOSED
                    Interval("MOUTH_OPEN", 76000, 79000),       # Rơi vào đoạn NEG_TALKING -> FP nền
                ],
                "negative_segments": [
                    Interval("NEG_TALKING", 75000, 87000),
                    Interval("NEG_LOOKING_DOWN", 90000, 102000),
                ],
            }
        ]

        report = compute_t22_metrics(
            clip_records=clip_records,
            split_name="tune_dev",
            mode="tune",
            cfg=EngineConfig(),
            iou_threshold=0.50,
        )

        self.assertTrue(report.has_labeled_evaluation)
        # EYES_CLOSED: 1 TP, 1 FP (nhầm từ HEAD_TURNED), 0 FN -> P=0.5, R=1.0, F1=0.6667
        eyes = report.per_class["EYES_CLOSED"]
        self.assertEqual((eyes.tp, eyes.fp, eyes.fn), (1, 1, 0))
        self.assertEqual(eyes.precision, 0.5)
        self.assertEqual(eyes.recall, 1.0)
        self.assertEqual(eyes.f1, 0.6667)

        # MOUTH_OPEN: 1 TP, 1 FP (từ đoạn nói chuyện), 0 FN
        mouth = report.per_class["MOUTH_OPEN"]
        self.assertEqual((mouth.tp, mouth.fp, mouth.fn), (1, 1, 0))

        # HEAD_TURNED: 0 TP, 0 FP, 1 FN
        head = report.per_class["HEAD_TURNED"]
        self.assertEqual((head.tp, head.fp, head.fn), (0, 0, 1))
        self.assertEqual(head.recall, 0.0)

        # Kiểm tra các ô trong Confusion Matrix
        self.assertEqual(report.confusion_matrix["EYES_CLOSED"]["EYES_CLOSED"], 1)
        self.assertEqual(report.confusion_matrix["HEAD_TURNED"]["EYES_CLOSED"], 1)
        self.assertEqual(report.confusion_matrix["FACE_NOT_DETECTED"]["MISSED (FN)"], 1)
        self.assertEqual(report.confusion_matrix["NONE (Background)"]["MOUTH_OPEN"], 1)

        # Kiểm tra phân rã nguyên nhân FP theo đoạn âm tính
        self.assertEqual(report.fp_by_negative_context["NEG_TALKING"]["MOUTH_OPEN"], 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)