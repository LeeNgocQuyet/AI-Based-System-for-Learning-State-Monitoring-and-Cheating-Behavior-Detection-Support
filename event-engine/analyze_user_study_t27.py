from __future__ import annotations

import argparse
import json
import math
import statistics
from pathlib import Path
from typing import Any, Dict, List, Optional


TARGET_MIN_SAMPLE = 20
TARGET_MAX_SAMPLE = 24


def mean_sd(values: List[float]) -> Optional[str]:
    if not values:
        return None
    m = statistics.mean(values)
    sd = statistics.stdev(values) if len(values) > 1 else 0.0
    return f"{m:.2f} ± {sd:.2f}"


def analyze_study_records(records: List[Dict[str, Any]]) -> Dict[str, Any]:
    valid_records: List[Dict[str, Any]] = []
    rejected_no_consent: List[str] = []

    for rec in records:
        uid = str(rec.get("participant_id", "UNKNOWN"))
        if not bool(rec.get("consent", False)):
            rejected_no_consent.append(uid)
            continue
        valid_records.append(rec)

    n_valid = len(valid_records)
    ab_count = sum(1 for r in valid_records if r.get("order") == "AB")
    ba_count = sum(1 for r in valid_records if r.get("order") == "BA")

    if n_valid == 0:
        sample_status = "CHƯA CÓ DỮ LIỆU NGƯỜI THAM GIA HỢP LỆ (N = 0)."
    elif n_valid < TARGET_MIN_SAMPLE:
        sample_status = (
            f"CẢNH BÁO GIỚI HẠN MẪU: Số mẫu hợp lệ thực tế N = {n_valid} (< mục tiêu {TARGET_MIN_SAMPLE}–{TARGET_MAX_SAMPLE}). "
            "Bắt buộc ghi rõ giới hạn lực kiểm định thống kê trong báo cáo."
        )
    else:
        sample_status = f"ĐẠT MỤC TIÊU QUY MÔ MẪU: N = {n_valid} (mục tiêu {TARGET_MIN_SAMPLE}–{TARGET_MAX_SAMPLE})."

    metrics_summary: Dict[str, Any] = {}
    for key in ("T1_understand_sec", "T2_fp_handle_sec", "T3_camera_fix_sec", "T4_quiz_time_sec", "quiz_score"):
        vals_a = [float(r["version_a"][key]) for r in valid_records if key in r.get("version_a", {})]
        vals_b = [float(r["version_b"][key]) for r in valid_records if key in r.get("version_b", {})]
        metrics_summary[key] = {
            "A": mean_sd(vals_a),
            "B": mean_sd(vals_b),
        }

    likert_groups = {
        "understandability_Q1_Q3": ["Q1", "Q2", "Q3"],
        "low_annoyance_Q4_Q6": ["Q4", "Q5", "Q6"],
        "control_Q7_Q9": ["Q7", "Q8", "Q9"],
        "fairness_Q10_Q12": ["Q10", "Q11", "Q12"],
    }
    likert_summary: Dict[str, Any] = {}
    for group_name, q_keys in likert_groups.items():
        scores_a: List[float] = []
        scores_b: List[float] = []
        for r in valid_records:
            qa = [float(r["likert_a"][q]) for q in q_keys if q in r.get("likert_a", {})]
            qb = [float(r["likert_b"][q]) for q in q_keys if q in r.get("likert_b", {})]
            if qa:
                scores_a.append(statistics.mean(qa))
            if qb:
                scores_b.append(statistics.mean(qb))
        diff = (
            round(statistics.mean(scores_b) - statistics.mean(scores_a), 2)
            if (scores_a and scores_b)
            else None
        )
        likert_summary[group_name] = {
            "A": mean_sd(scores_a),
            "B": mean_sd(scores_b),
            "diff_B_minus_A": diff,
        }

    pref_counts = {"A": 0, "B": 0, "EQUAL": 0}
    for r in valid_records:
        pref = str(r.get("preference_Q13", "")).upper()
        if pref in pref_counts:
            pref_counts[pref] += 1

    return {
        "target_sample_range": f"{TARGET_MIN_SAMPLE}-{TARGET_MAX_SAMPLE}",
        "valid_sample_size": n_valid,
        "rejected_without_consent": rejected_no_consent,
        "counterbalance_counts": {"AB": ab_count, "BA": ba_count},
        "sample_status_note": sample_status,
        "task_timings_and_scores": metrics_summary,
        "likert_summary": likert_summary,
        "preference_Q13": pref_counts,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Task T27 - User Study AB/BA Statistical Summarizer")
    parser.add_argument("--input", type=Path, required=True, help="Đường dẫn file JSON chứa danh sách phản hồi ẩn danh")
    args = parser.parse_args()

    data = json.loads(args.input.read_text(encoding="utf-8"))
    records = data.get("participants", data) if isinstance(data, dict) else data
    summary = analyze_study_records(records)
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()