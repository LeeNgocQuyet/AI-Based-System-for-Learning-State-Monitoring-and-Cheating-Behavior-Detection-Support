from __future__ import annotations

import sys
from pathlib import Path

_ENGINE_DIR = str(Path(__file__).resolve().parent)
if _ENGINE_DIR not in sys.path:
    sys.path.insert(0, _ENGINE_DIR)

import argparse
import json
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

from evaluator import Interval, assert_split_access, compute_temporal_iou, load_split_config
from rules_config import EngineConfig
from run_engine import load_signal_stream
from state_machine import RulesEngineV1

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SPLIT_PATH = REPO_ROOT / "docs" / "evaluation" / "evaluation-split.json"
DEFAULT_LABELS_PATH = REPO_ROOT / "docs" / "evaluation" / "pilot-labels.v1.json"

CAMERA_EVENT_TYPES: List[str] = [
    "EYES_CLOSED",
    "MOUTH_OPEN",
    "HEAD_TURNED",
    "FACE_NOT_DETECTED",
    "MULTIPLE_FACES",
]


@dataclass
class ClassMetrics:
    event_type: str
    gt_count: int = 0
    pred_count: int = 0
    tp: int = 0
    fp: int = 0
    fn: int = 0
    precision: Optional[float] = None
    recall: Optional[float] = None
    f1: Optional[float] = None
    fp_per_minute: Optional[float] = None
    mean_onset_latency_ms: Optional[float] = None


@dataclass
class T22EvaluationReport:
    split_name: str
    mode: str
    has_labeled_evaluation: bool
    status_note: str
    iou_threshold: float
    # Kích thước mẫu thực tế
    evaluated_clip_ids: List[str] = field(default_factory=list)
    skipped_unlabeled_or_missing_clips: List[str] = field(default_factory=list)
    participant_ids: List[str] = field(default_factory=list)
    total_duration_ms: int = 0
    total_gt_events: int = 0
    total_pred_events: int = 0
    negative_segment_count: int = 0
    # Ngưỡng cấu hình áp dụng
    thresholds_used: Dict[str, Any] = field(default_factory=dict)
    # Kết quả chi tiết
    per_class: Dict[str, ClassMetrics] = field(default_factory=dict)
    micro_precision: Optional[float] = None
    micro_recall: Optional[float] = None
    micro_f1: Optional[float] = None
    macro_f1: Optional[float] = None
    total_fp_per_minute: Optional[float] = None
    confusion_matrix: Dict[str, Dict[str, int]] = field(default_factory=dict)
    fp_by_negative_context: Dict[str, Dict[str, int]] = field(default_factory=dict)


def extract_thresholds_snapshot(cfg: EngineConfig) -> Dict[str, Any]:
    return {
        "engine_version": cfg.engine_version,
        "ema_alpha": cfg.ema_alpha,
        "landmark_grace_sec": cfg.landmark_grace_sec,
        "EAR": {
            "onset_threshold": cfg.ear_onset_threshold,
            "offset_threshold": cfg.ear_offset_threshold,
            "onset_sec": cfg.eyes_closed.onset_sec,
            "offset_sec": cfg.eyes_closed.offset_sec,
            "cooldown_sec": cfg.eyes_closed.cooldown_sec,
        },
        "MAR": {
            "onset_threshold": cfg.mar_onset_threshold,
            "offset_threshold": cfg.mar_offset_threshold,
            "onset_sec": cfg.mouth_open.onset_sec,
            "offset_sec": cfg.mouth_open.offset_sec,
            "cooldown_sec": cfg.mouth_open.cooldown_sec,
        },
        "HEAD_POSE_DEG": {
            "yaw_onset_deg": cfg.yaw_onset_deg,
            "yaw_offset_deg": cfg.yaw_offset_deg,
            "pitch_onset_deg": cfg.pitch_onset_deg,
            "pitch_offset_deg": cfg.pitch_offset_deg,
            "onset_sec": cfg.head_turned.onset_sec,
            "offset_sec": cfg.head_turned.offset_sec,
            "cooldown_sec": cfg.head_turned.cooldown_sec,
        },
        "FACE_NOT_DETECTED": {
            "onset_sec": cfg.face_not_detected.onset_sec,
            "offset_sec": cfg.face_not_detected.offset_sec,
            "cooldown_sec": cfg.face_not_detected.cooldown_sec,
        },
        "MULTIPLE_FACES": {
            "onset_sec": cfg.multiple_faces.onset_sec,
            "offset_sec": cfg.multiple_faces.offset_sec,
            "cooldown_sec": cfg.multiple_faces.cooldown_sec,
        },
    }


def _overlap_ms(a_start: int, a_end: int, b_start: int, b_end: int) -> int:
    return max(0, min(a_end, b_end) - max(a_start, b_start))


def compute_t22_metrics(
    clip_records: Sequence[Dict[str, Any]],
    split_name: str,
    mode: str,
    cfg: EngineConfig,
    iou_threshold: float = 0.50,
    skipped_clips: Optional[List[str]] = None,
) -> T22EvaluationReport:
    """
    Tính Precision/Recall/F1 theo từng loại event và xây dựng Confusion Matrix.
    Nếu clip_records rỗng (chưa có clip nào được gán nhãn + chạy AI), không xuất số liệu độ chính xác.
    """
    skipped = list(skipped_clips or [])
    thresholds_snapshot = extract_thresholds_snapshot(cfg)

    if not clip_records:
        return T22EvaluationReport(
            split_name=split_name,
            mode=mode,
            has_labeled_evaluation=False,
            status_note=(
                "CHƯA CÓ DỮ LIỆU TEST ĐƯỢC GÁN NHÃN HOẶC CHƯA CÓ OUTPUT TÍN HIỆU AI CHO TẬP NÀY. "
                "Hệ thống không đưa ra tuyên bố về độ chính xác (Precision/Recall/F1 = N/A)."
            ),
            iou_threshold=iou_threshold,
            skipped_unlabeled_or_missing_clips=skipped,
            thresholds_used=thresholds_snapshot,
        )

    # Khởi tạo Confusion Matrix:
    # Hàng = Ground Truth (5 loại event + NONE (Background/Negative))
    # Cột = Predicted (5 loại event + MISSED (FN))
    gt_rows = CAMERA_EVENT_TYPES + ["NONE (Background)"]
    pred_cols = CAMERA_EVENT_TYPES + ["MISSED (FN)"]
    cm: Dict[str, Dict[str, int]] = {
        r: {c: 0 for c in pred_cols} for r in gt_rows
    }

    per_class: Dict[str, ClassMetrics] = {
        et: ClassMetrics(event_type=et) for et in CAMERA_EVENT_TYPES
    }
    latencies_by_type: Dict[str, List[int]] = {et: [] for et in CAMERA_EVENT_TYPES}
    fp_by_neg_context: Dict[str, Dict[str, int]] = {}

    evaluated_clip_ids: List[str] = []
    participant_ids = set()
    total_duration_ms = 0
    total_gt = 0
    total_pred = 0
    neg_seg_count = 0

    for rec in clip_records:
        evaluated_clip_ids.append(rec["clip_id"])
        if rec.get("participant_id"):
            participant_ids.add(rec["participant_id"])
        total_duration_ms += int(rec.get("duration_ms", 0))

        gt_list: List[Interval] = rec["ground_truth"]
        pred_list: List[Interval] = rec["predictions"]
        neg_segments: List[Interval] = rec.get("negative_segments", [])
        neg_seg_count += len(neg_segments)

        total_gt += len(gt_list)
        total_pred += len(pred_list)

        for g in gt_list:
            if g.event_type in per_class:
                per_class[g.event_type].gt_count += 1
        for p in pred_list:
            if p.event_type in per_class:
                per_class[p.event_type].pred_count += 1

        # 1. Khớp 1-1 cùng event_type với Temporal IoU >= iou_threshold
        same_type_pairs: List[Tuple[float, int, int]] = []
        for gi, g in enumerate(gt_list):
            for pi, p in enumerate(pred_list):
                iou = compute_temporal_iou(g, p)
                if iou >= iou_threshold:
                    same_type_pairs.append((iou, gi, pi))

        same_type_pairs.sort(key=lambda x: x[0], reverse=True)
        matched_gt = set()
        matched_pred = set()

        for _, gi, pi in same_type_pairs:
            if gi not in matched_gt and pi not in matched_pred:
                matched_gt.add(gi)
                matched_pred.add(pi)
                et = gt_list[gi].event_type
                if et in per_class:
                    per_class[et].tp += 1
                    latencies_by_type[et].append(pred_list[pi].start_ms - gt_list[gi].start_ms)
                    cm[et][et] += 1

        # 2. Phân loại các dự đoán chưa khớp (False Positives) vào Confusion Matrix
        for pi, p in enumerate(pred_list):
            if pi in matched_pred:
                continue
            if p.event_type in per_class:
                per_class[p.event_type].fp += 1

            # Kiểm tra xem FP này có chồng lấp với một nhãn GT thuộc loại hành vi khác không
            best_other_gt: Optional[Interval] = None
            best_overlap = 0
            for gi, g in enumerate(gt_list):
                ov = _overlap_ms(p.start_ms, p.end_ms, g.start_ms, g.end_ms)
                if ov > best_overlap:
                    best_overlap = ov
                    best_other_gt = g

            if best_other_gt is not None and best_other_gt.event_type in cm and p.event_type in cm[best_other_gt.event_type]:
                cm[best_other_gt.event_type][p.event_type] += 1
            else:
                if p.event_type in cm["NONE (Background)"]:
                    cm["NONE (Background)"][p.event_type] += 1

            # Đối chiếu xem FP có rơi vào đoạn âm tính khó (nói chuyện, cúi đầu, thiếu sáng) không
            matched_neg_label = "UNANNOTATED_BACKGROUND"
            best_neg_ov = 0
            for seg in neg_segments:
                ov = _overlap_ms(p.start_ms, p.end_ms, seg.start_ms, seg.end_ms)
                if ov > best_neg_ov:
                    best_neg_ov = ov
                    matched_neg_label = seg.event_type
            fp_by_neg_context.setdefault(matched_neg_label, {})
            fp_by_neg_context[matched_neg_label][p.event_type] = (
                fp_by_neg_context[matched_neg_label].get(p.event_type, 0) + 1
            )

        # 3. Ghi nhận các nhãn GT bị bỏ sót (False Negatives)
        for gi, g in enumerate(gt_list):
            if gi in matched_gt:
                continue
            if g.event_type in per_class:
                per_class[g.event_type].fn += 1
                cm[g.event_type]["MISSED (FN)"] += 1

    total_minutes = max(total_duration_ms / 60000.0, 1e-6)
    sum_tp = sum_fp = sum_fn = 0
    valid_f1s: List[float] = []

    for et, stats in per_class.items():
        sum_tp += stats.tp
        sum_fp += stats.fp
        sum_fn += stats.fn

        if (stats.tp + stats.fp) > 0:
            stats.precision = round(stats.tp / (stats.tp + stats.fp), 4)
        if (stats.tp + stats.fn) > 0:
            stats.recall = round(stats.tp / (stats.tp + stats.fn), 4)
        if stats.precision is not None and stats.recall is not None and (stats.precision + stats.recall) > 0:
            stats.f1 = round(2 * stats.precision * stats.recall / (stats.precision + stats.recall), 4)
            valid_f1s.append(stats.f1)
        elif stats.gt_count > 0 or stats.pred_count > 0:
            stats.f1 = 0.0
            valid_f1s.append(0.0)

        stats.fp_per_minute = round(stats.fp / total_minutes, 4)
        if latencies_by_type[et]:
            stats.mean_onset_latency_ms = round(
                sum(latencies_by_type[et]) / len(latencies_by_type[et]), 1
            )

    micro_p = round(sum_tp / (sum_tp + sum_fp), 4) if (sum_tp + sum_fp) > 0 else None
    micro_r = round(sum_tp / (sum_tp + sum_fn), 4) if (sum_tp + sum_fn) > 0 else None
    micro_f1 = (
        round(2 * micro_p * micro_r / (micro_p + micro_r), 4)
        if (micro_p is not None and micro_r is not None and (micro_p + micro_r) > 0)
        else (0.0 if (sum_gt := sum_tp + sum_fn) > 0 else None)
    )
    macro_f1 = round(sum(valid_f1s) / len(valid_f1s), 4) if valid_f1s else None

    return T22EvaluationReport(
        split_name=split_name,
        mode=mode,
        has_labeled_evaluation=True,
        status_note=(
            f"Đã đánh giá trên {len(evaluated_clip_ids)} clip có nhãn chuẩn thuộc tập '{split_name}'."
        ),
        iou_threshold=iou_threshold,
        evaluated_clip_ids=evaluated_clip_ids,
        skipped_unlabeled_or_missing_clips=skipped,
        participant_ids=sorted(participant_ids),
        total_duration_ms=total_duration_ms,
        total_gt_events=total_gt,
        total_pred_events=total_pred,
        negative_segment_count=neg_seg_count,
        thresholds_used=thresholds_snapshot,
        per_class=per_class,
        micro_precision=micro_p,
        micro_recall=micro_r,
        micro_f1=micro_f1,
        macro_f1=macro_f1,
        total_fp_per_minute=round(sum_fp / total_minutes, 4),
        confusion_matrix=cm,
        fp_by_negative_context=fp_by_neg_context,
    )


def _fmt_metric(val: Optional[float]) -> str:
    return f"{val:.4f}" if val is not None else "N/A"


def render_markdown_report(report: T22EvaluationReport) -> str:
    lines: List[str] = [
        "# BÁO CÁO ĐÁNH GIÁ PRECISION / RECALL / F1 & FALSE POSITIVES (TASK T22)",
        "",
        f"- **Phân tập dữ liệu (`split`):** `{report.split_name}` (Chế độ chạy: `{report.mode}`)",
        f"- **Trạng thái kiểm chứng:** {report.status_note}",
        f"- **Tiêu chuẩn khớp sự kiện (Event-level):** Cùng `event_type` và $\\text{{Temporal IoU}} \\ge {report.iou_threshold:.2f}$ (khớp 1-1).",
        "",
        "---",
        "",
        "## 1. Phương pháp gán nhãn & Kích thước mẫu",
        "",
        "- **Cách gán nhãn (Annotation Protocol):**",
        "  - Gán nhãn thủ công theo khoảng thời gian `[start_offset_ms, end_offset_ms]` trên video quay webcam/dataset công khai bằng công cụ ghi nhận mili-giây (`label_pilot_video.py` / `annotator.html`).",
        "  - Phân tách rõ 2 nhóm nhãn: `ground_truth_events` (5 hành vi dương tính theo `event.schema.json`) và `negative_control_segments` (các đoạn âm tính khó dễ gây báo nhầm: nói chuyện, cúi đầu viết nháp, ánh sáng yếu, người đi ngang).",
        "  - **Nguyên tắc chống rò rỉ dữ liệu:** Tuyệt đối chỉ chạy điều chỉnh ngưỡng trên tập `tune_dev` (`P01` + phân tập A); tập `final_test` (`P02–P04` + phân tập B) được khóa cứng cho báo cáo cuối.",
        "- **Kích thước mẫu thực tế đã đánh giá:**",
        f"  - Số clip hợp lệ có đủ nhãn + tín hiệu AI: **{len(report.evaluated_clip_ids)}** (`{report.evaluated_clip_ids}`)",
        f"  - Số clip chưa có nhãn hoặc thiếu file tín hiệu AI (bị loại khỏi tính toán): **{len(report.skipped_unlabeled_or_missing_clips)}** (`{report.skipped_unlabeled_or_missing_clips}`)",
        f"  - Mã người tham gia (`participant_id`): `{report.participant_ids}`",
        f"  - Tổng thời lượng video đánh giá: **{report.total_duration_ms / 1000.0:.1f} giây** ({report.total_duration_ms / 60000.0:.2f} phút)",
        f"  - Tổng số sự kiện nhãn chuẩn (`Ground Truth`): **{report.total_gt_events}** | Tổng đoạn kiểm soát âm tính: **{report.negative_segment_count}**",
        "",
        "---",
        "",
        "## 2. Cấu hình ngưỡng áp dụng (`RulesEngineV1`)",
        "",
        "| Tham số / Hành vi | Giá trị ngưỡng | Ý nghĩa kỹ thuật |",
        "| :--- | :---: | :--- |",
        f"| Hệ số làm mượt `ema_alpha` | `{report.thresholds_used.get('ema_alpha')}` | Giảm nhiễu dao động frame-to-frame của EAR/MAR/Head Pose |",
        f"| Thời gian chịu mất landmarks `landmark_grace_sec` | `{report.thresholds_used.get('landmark_grace_sec')}s` | Giữ trạng thái khi mất mặt/landmarks thoáng qua |",
        f"| `EYES_CLOSED` | `EAR < {report.thresholds_used['EAR']['onset_threshold']}` (thoát `> {report.thresholds_used['EAR']['offset_threshold']}`), `onset = {report.thresholds_used['EAR']['onset_sec']}s` | Loại bỏ chớp mắt tự nhiên `200–500ms` |",
        f"| `MOUTH_OPEN` | `MAR > {report.thresholds_used['MAR']['onset_threshold']}` (thoát `< {report.thresholds_used['MAR']['offset_threshold']}`), `onset = {report.thresholds_used['MAR']['onset_sec']}s` | Phân biệt ngáp kéo dài với nói chuyện ngắt quãng |",
        f"| `HEAD_TURNED` | `|yaw| > {report.thresholds_used['HEAD_POSE_DEG']['yaw_onset_deg']}°` hoặc `|pitch| > {report.thresholds_used['HEAD_POSE_DEG']['pitch_onset_deg']}°`, `onset = {report.thresholds_used['HEAD_POSE_DEG']['onset_sec']}s` | Phân biệt quay hẳn đầu với cúi nhẹ viết nháp |",
        f"| `FACE_NOT_DETECTED` | `face_count == 0`, `onset = {report.thresholds_used['FACE_NOT_DETECTED']['onset_sec']}s` | Tránh báo nhầm khi cúi nhặt đồ nhanh |",
        f"| `MULTIPLE_FACES` | `face_count > 1`, `onset = {report.thresholds_used['MULTIPLE_FACES']['onset_sec']}s` | Tránh báo nhầm khi có người đi ngang qua sau lưng |",
        "",
        "---",
        "",
        "## 3. Bảng Metrics theo từng loại Event",
        "",
    ]

    if not report.has_labeled_evaluation:
        lines.extend([
            "> **Lưu ý bắt buộc (T22):** Hiện chưa có cặp dữ liệu *(file nhãn chuẩn + file output tín hiệu AI)* hoàn chỉnh cho phân tập này, do đó toàn bộ chỉ số được để trạng thái **`N/A`** và **không đưa ra bất kỳ tuyên bố nào về độ chính xác**.",
            "",
        ])

    lines.extend([
        "| Loại sự kiện (`event_type`) | GT | Pred | TP | FP | FN | Precision | Recall | F1-score | FP / phút | Độ trễ TB (ms) |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ])

    for et in CAMERA_EVENT_TYPES:
        st = report.per_class.get(et, ClassMetrics(event_type=et))
        lat_str = f"{st.mean_onset_latency_ms:.1f}" if st.mean_onset_latency_ms is not None else "N/A"
        fp_min_str = f"{st.fp_per_minute:.2f}" if st.fp_per_minute is not None else "N/A"
        lines.append(
            f"| `{et}` | {st.gt_count} | {st.pred_count} | {st.tp} | {st.fp} | {st.fn} | "
            f"{_fmt_metric(st.precision)} | {_fmt_metric(st.recall)} | {_fmt_metric(st.f1)} | "
            f"{fp_min_str} | {lat_str} |"
        )

    tot_fp_min = f"{report.total_fp_per_minute:.2f}" if report.total_fp_per_minute is not None else "N/A"
    lines.extend([
        f"| **Tổng hợp (Micro / Macro F1)** | **{report.total_gt_events}** | **{report.total_pred_events}** | "
        f"**{sum(s.tp for s in report.per_class.values())}** | **{sum(s.fp for s in report.per_class.values())}** | "
        f"**{sum(s.fn for s in report.per_class.values())}** | **{_fmt_metric(report.micro_precision)}** | "
        f"**{_fmt_metric(report.micro_recall)}** | **{_fmt_metric(report.micro_f1)}** (Macro: {_fmt_metric(report.macro_f1)}) | "
        f"**{tot_fp_min}** | — |",
        "",
        "---",
        "",
        "## 4. Ma trận nhầm lẫn (Event-level Confusion Matrix)",
        "",
    ])

    if not report.has_labeled_evaluation:
        lines.append("*Chưa có dữ liệu gán nhãn đã chạy qua pipeline để lập ma trận nhầm lẫn (`N/A`).*")
    else:
        cols = CAMERA_EVENT_TYPES + ["MISSED (FN)"]
        header = "| Nhãn thực tế \\ Dự đoán | " + " | ".join(f"`{c}`" for c in cols) + " |"
        sep = "| :--- | " + " | ".join(":---:" for _ in cols) + " |"
        lines.extend([header, sep])
        for row_name in CAMERA_EVENT_TYPES + ["NONE (Background)"]:
            row_vals = [str(report.confusion_matrix.get(row_name, {}).get(c, 0)) for c in cols]
            lines.append(f"| **{row_name}** | " + " | ".join(row_vals) + " |")

        lines.extend(["", "### Phân rã False Positives theo bối cảnh âm tính", ""])
        if not report.fp_by_negative_context:
            lines.append("- Không ghi nhận False Positive nào trên các đoạn âm tính kiểm soát.")
        else:
            for ctx_name, counts in sorted(report.fp_by_negative_context.items()):
                lines.append(f"- **`{ctx_name}`:** {counts}")

    lines.extend([
        "",
        "---",
        "",
        "## 5. Hạn chế của đánh giá (Limitations)",
        "",
        "1. **Quy mô mẫu và đa dạng chủ thể còn hạn chế:** Dữ liệu pilot vòng 1 chủ yếu quay trong môi trường phòng cá nhân với số lượng người tham gia ít, chưa phản ánh đầy đủ sự khác biệt về hình dạng mắt, đeo kính dày, góc đặt webcam lệch hoặc bối cảnh phòng thi đông người.",
        "2. **Độ tin cậy gán nhãn đơn người (Single-annotator bias):** Nhãn vòng 1 được gán thủ công bởi một thành viên nên ranh giới bắt đầu/kết thúc hành vi (`start_offset_ms`, `end_offset_ms`) có thể sai lệch vài trăm mili-giây ở các chuyển động chậm (như cúi đầu dần hoặc ngáp).",
        "3. **Phụ thuộc chất lượng đầu vào từ `ai-core`:** Khi ánh sáng quá yếu (`quality = degraded/unavailable`), sai số ước lượng `head_pose_deg` hoặc `EAR` của MediaPipe có thể lan truyền sang `RulesEngineV1`.",
        "4. **Chưa bao gồm sự kiện trình duyệt (`TAB_HIDDEN`) trong đánh giá video:** Bộ test video chỉ đo 5 hành vi thị giác từ webcam; sự kiện chuyển tab (`source = \"browser\"`) được kiểm thử riêng qua luồng Frontend–Backend E2E.",
        "5. **Phân biệt phạm vi tập `tune_dev` và `final_test`:** Kết quả chạy trên `tune_dev` chỉ dùng để tinh chỉnh ngưỡng (T22), không đại diện cho khả năng tổng quát hóa cuối cùng cho tới khi chạy đánh giá độc lập trên `final_test`.",
        "",
    ])
    return "\n".join(lines)


def run_evaluation_from_files(
    labels_path: Path,
    signals_dir: Path,
    split_config_path: Path,
    split_name: str = "tune_dev",
    mode: str = "tune",
) -> T22EvaluationReport:
    split_cfg = load_split_config(split_config_path)
    assert_split_access(split_cfg, target_split=split_name, mode=mode)

    allowed_clips = set(split_cfg["splits"][split_name]["clip_ids"])
    allowed_participants = set(split_cfg["splits"][split_name]["participant_ids"])
    iou_threshold = float(split_cfg.get("matching_criteria", {}).get("event_iou_threshold", 0.50))

    labels_data = json.loads(labels_path.read_text(encoding="utf-8"))
    clips_by_id = {c["clip_id"]: c for c in labels_data.get("clips", [])}

    cfg = EngineConfig()
    evaluated_records: List[Dict[str, Any]] = []
    skipped_clips: List[str] = []

    for clip_id in sorted(allowed_clips):
        clip_meta = clips_by_id.get(clip_id)
        if clip_meta is None:
            skipped_clips.append(f"{clip_id} (chua co trong file nhan)")
            continue

        participant_id = clip_meta.get("participant_id", "")
        if participant_id and participant_id not in allowed_participants:
            skipped_clips.append(f"{clip_id} (participant '{participant_id}' khong thuoc split '{split_name}')")
            continue

        # Tìm file raw-signals tương ứng (.jsonl hoặc .json) do ai-core xuất ra
        sig_file = signals_dir / f"{clip_id}.jsonl"
        if not sig_file.exists():
            sig_file = signals_dir / f"{clip_id}.json"
        if not sig_file.exists():
            skipped_clips.append(f"{clip_id} (chua co file raw-signals tu ai-core)")
            continue

        raw_frames = load_signal_stream(sig_file)
        if not raw_frames:
            skipped_clips.append(f"{clip_id} (file raw-signals rong)")
            continue

        engine = RulesEngineV1(config=cfg, validate_schemas=True)
        emitted_events = engine.process_stream(raw_frames, flush_at_end=True)

        gt_intervals = [
            Interval(
                event_type=ev["event_type"],
                start_ms=int(ev["start_offset_ms"]),
                end_ms=int(ev["end_offset_ms"]),
            )
            for ev in clip_meta.get("ground_truth_events", [])
        ]
        pred_intervals = [
            Interval(
                event_type=ev["event_type"],
                start_ms=int(ev["start_offset_ms"]),
                end_ms=int(ev["end_offset_ms"]),
            )
            for ev in emitted_events
        ]
        neg_intervals = [
            Interval(
                event_type=seg["event_type"],
                start_ms=int(seg["start_offset_ms"]),
                end_ms=int(seg["end_offset_ms"]),
            )
            for seg in clip_meta.get("negative_control_segments", [])
        ]

        duration_ms = int(clip_meta.get("duration_ms") or max(f["offset_ms"] for f in raw_frames))
        evaluated_records.append(
            {
                "clip_id": clip_id,
                "participant_id": participant_id,
                "duration_ms": duration_ms,
                "ground_truth": gt_intervals,
                "predictions": pred_intervals,
                "negative_segments": neg_intervals,
            }
        )

    return compute_t22_metrics(
        clip_records=evaluated_records,
        split_name=split_name,
        mode=mode,
        cfg=cfg,
        iou_threshold=iou_threshold,
        skipped_clips=skipped_clips,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Task T22 - Precision/Recall/F1 & Confusion Matrix Evaluator")
    parser.add_argument("--labels", type=Path, default=DEFAULT_LABELS_PATH, help="File nhãn ground-truth JSON")
    parser.add_argument("--signals-dir", type=Path, default=Path("data/ai-signals"), help="Thư mục chứa raw-signals (.json/.jsonl)")
    parser.add_argument("--split-config", type=Path, default=DEFAULT_SPLIT_PATH, help="File cấu hình evaluation-split.json")
    parser.add_argument("--split", type=str, default="tune_dev", choices=["tune_dev", "final_test"])
    parser.add_argument("--mode", type=str, default="tune", choices=["tune", "final_report"])
    parser.add_argument("--report-md", type=Path, default=Path("docs/evaluation/evaluation-report-t22.md"))
    parser.add_argument("--metrics-json", type=Path, default=None)
    args = parser.parse_args()

    report = run_evaluation_from_files(
        labels_path=args.labels,
        signals_dir=args.signals_dir,
        split_config_path=args.split_config,
        split_name=args.split,
        mode=args.mode,
    )

    md_text = render_markdown_report(report)
    args.report_md.parent.mkdir(parents=True, exist_ok=True)
    with open(args.report_md, "w", encoding="utf-8", newline="\n") as f:
        f.write(md_text)

    if args.metrics_json is not None:
        args.metrics_json.parent.mkdir(parents=True, exist_ok=True)
        with open(args.metrics_json, "w", encoding="utf-8", newline="\n") as f:
            json.dump(asdict(report), f, indent=2, ensure_ascii=False)
            f.write("\n")

    print(f"Status: {report.status_note}")
    print(f"Markdown report written to: {args.report_md}")


if __name__ == "__main__":
    main()