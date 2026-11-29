from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple


@dataclass
class Interval:
    event_type: str
    start_ms: int
    end_ms: int

    @property
    def duration_ms(self) -> int:
        return max(0, self.end_ms - self.start_ms)


@dataclass
class EvaluationMetrics:
    split_name: str
    iou_threshold: float
    frame_step_ms: int
    # Event-level metrics
    event_tp: int = 0
    event_fp: int = 0
    event_fn: int = 0
    event_precision: float = 0.0
    event_recall: float = 0.0
    event_f1: float = 0.0
    mean_onset_latency_ms: Optional[float] = None
    fp_per_minute: float = 0.0
    # Frame-level metrics (lưới thời gian frame_step_ms)
    frame_tp: int = 0
    frame_fp: int = 0
    frame_fn: int = 0
    frame_precision: float = 0.0
    frame_recall: float = 0.0
    frame_f1: float = 0.0
    per_event_type: Dict[str, Dict[str, float]] = field(default_factory=dict)


def compute_temporal_iou(a: Interval, b: Interval) -> float:
    if a.event_type != b.event_type:
        return 0.0
    inter_start = max(a.start_ms, b.start_ms)
    inter_end = min(a.end_ms, b.end_ms)
    inter = max(0, inter_end - inter_start)
    if inter == 0:
        return 0.0
    union = a.duration_ms + b.duration_ms - inter
    return inter / union if union > 0 else 0.0


def validate_split_integrity(split_config: Dict[str, Any]) -> None:
    """Kiểm tra chặt chẽ không có sự giao nhau giữa tune_dev và final_test."""
    splits = split_config.get("splits", {})
    tune = splits.get("tune_dev", {})
    test = splits.get("final_test", {})

    if test.get("allow_threshold_tuning", False):
        raise ValueError("Vi pham quy tac danh gia: final_test khong duoc phep bat allow_threshold_tuning.")

    overlap_participants = set(tune.get("participant_ids", [])) & set(test.get("participant_ids", []))
    if overlap_participants:
        raise ValueError(f"Ro ri du lieu participant_id giua tune_dev va final_test: {sorted(overlap_participants)}")

    overlap_clips = set(tune.get("clip_ids", [])) & set(test.get("clip_ids", []))
    if overlap_clips:
        raise ValueError(f"Ro ri du lieu clip_id giua tune_dev va final_test: {sorted(overlap_clips)}")


def assert_split_access(split_config: Dict[str, Any], target_split: str, mode: str) -> None:
    """
    Chặn hành vi dùng tập final_test để tinh chỉnh ngưỡng (mode='tune').
    mode hợp lệ: 'tune' hoặc 'final_report'.
    """
    validate_split_integrity(split_config)
    if target_split not in split_config["splits"]:
        raise ValueError(f"Khong tim thay split '{target_split}' trong evaluation-split.json")
    if mode == "tune" and not split_config["splits"][target_split].get("allow_threshold_tuning", False):
        raise PermissionError(
            f"TU CHOI TRUY CAP: Khong duoc phep dung tap '{target_split}' de dieu chinh nguong (mode='tune')."
        )


def evaluate_predictions(
    ground_truth: Sequence[Interval],
    predictions: Sequence[Interval],
    total_duration_ms: int,
    split_name: str = "tune_dev",
    iou_threshold: float = 0.5,
    frame_step_ms: int = 100,
) -> EvaluationMetrics:
    """Tính đồng thời chỉ số Event-level (Temporal IoU 1-to-1) và Frame-level (lưới frame_step_ms)."""
    # 1. Event-level 1-to-1 greedy matching theo IoU giảm dần
    candidate_pairs: List[Tuple[float, int, int]] = []
    for g_idx, g in enumerate(ground_truth):
        for p_idx, p in enumerate(predictions):
            iou = compute_temporal_iou(g, p)
            if iou >= iou_threshold:
                candidate_pairs.append((iou, g_idx, p_idx))

    candidate_pairs.sort(key=lambda x: x[0], reverse=True)
    matched_gt = set()
    matched_pred = set()
    latencies: List[int] = []

    for _, g_idx, p_idx in candidate_pairs:
        if g_idx not in matched_gt and p_idx not in matched_pred:
            matched_gt.add(g_idx)
            matched_pred.add(p_idx)
            latencies.append(predictions[p_idx].start_ms - ground_truth[g_idx].start_ms)

    ev_tp = len(matched_gt)
    ev_fp = len(predictions) - len(matched_pred)
    ev_fn = len(ground_truth) - len(matched_gt)

    ev_prec = ev_tp / (ev_tp + ev_fp) if (ev_tp + ev_fp) > 0 else 0.0
    ev_rec = ev_tp / (ev_tp + ev_fn) if (ev_tp + ev_fn) > 0 else 0.0
    ev_f1 = (2 * ev_prec * ev_rec / (ev_prec + ev_rec)) if (ev_prec + ev_rec) > 0 else 0.0

    total_minutes = max(total_duration_ms / 60000.0, 1e-6)
    fp_per_min = ev_fp / total_minutes
    mean_latency = (sum(latencies) / len(latencies)) if latencies else None

    # 2. Frame-level evaluation trên lưới rời rạc frame_step_ms
    num_steps = max(1, total_duration_ms // frame_step_ms)
    event_types = sorted({x.event_type for x in ground_truth} | {x.event_type for x in predictions})

    fr_tp = fr_fp = fr_fn = 0
    per_type_stats: Dict[str, Dict[str, float]] = {}

    for et in event_types:
        gt_et = [g for g in ground_truth if g.event_type == et]
        pr_et = [p for p in predictions if p.event_type == et]
        t_tp = t_fp = t_fn = 0

        for step in range(num_steps):
            t_mid = step * frame_step_ms + (frame_step_ms // 2)
            in_gt = any(g.start_ms <= t_mid < g.end_ms for g in gt_et)
            in_pr = any(p.start_ms <= t_mid < p.end_ms for p in pr_et)
            if in_gt and in_pr:
                t_tp += 1
            elif in_pr and not in_gt:
                t_fp += 1
            elif in_gt and not in_pr:
                t_fn += 1

        fr_tp += t_tp
        fr_fp += t_fp
        fr_fn += t_fn

        p_val = t_tp / (t_tp + t_fp) if (t_tp + t_fp) > 0 else 0.0
        r_val = t_tp / (t_tp + t_fn) if (t_tp + t_fn) > 0 else 0.0
        f1_val = (2 * p_val * r_val / (p_val + r_val)) if (p_val + r_val) > 0 else 0.0
        per_type_stats[et] = {
            "frame_precision": round(p_val, 4),
            "frame_recall": round(r_val, 4),
            "frame_f1": round(f1_val, 4),
        }

    fr_prec = fr_tp / (fr_tp + fr_fp) if (fr_tp + fr_fp) > 0 else 0.0
    fr_rec = fr_tp / (fr_tp + fr_fn) if (fr_tp + fr_fn) > 0 else 0.0
    fr_f1 = (2 * fr_prec * fr_rec / (fr_prec + fr_rec)) if (fr_prec + fr_rec) > 0 else 0.0

    return EvaluationMetrics(
        split_name=split_name,
        iou_threshold=iou_threshold,
        frame_step_ms=frame_step_ms,
        event_tp=ev_tp,
        event_fp=ev_fp,
        event_fn=ev_fn,
        event_precision=round(ev_prec, 4),
        event_recall=round(ev_rec, 4),
        event_f1=round(ev_f1, 4),
        mean_onset_latency_ms=round(mean_latency, 1) if mean_latency is not None else None,
        fp_per_minute=round(fp_per_min, 4),
        frame_tp=fr_tp,
        frame_fp=fr_fp,
        frame_fn=fr_fn,
        frame_precision=round(fr_prec, 4),
        frame_recall=round(fr_rec, 4),
        frame_f1=round(fr_f1, 4),
        per_event_type=per_type_stats,
    )


def load_split_config(path: Path) -> Dict[str, Any]:
    cfg = json.loads(path.read_text(encoding="utf-8"))
    validate_split_integrity(cfg)
    return cfg