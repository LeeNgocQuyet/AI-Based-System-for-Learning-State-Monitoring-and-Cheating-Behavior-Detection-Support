from __future__ import annotations

import sys
from pathlib import Path

_ENGINE_DIR = str(Path(__file__).resolve().parent)
if _ENGINE_DIR not in sys.path:
    sys.path.insert(0, _ENGINE_DIR)

import argparse
import json
import math
import statistics
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional, Tuple

try:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    HAS_MATPLOTLIB = True
except ImportError:
    HAS_MATPLOTLIB = False

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_REPORT_MD = REPO_ROOT / "docs" / "evaluation" / "final-hci-ai-evaluation-report-t28.md"
DEFAULT_FIGURES_DIR = REPO_ROOT / "docs" / "evaluation" / "figures"

TARGET_MIN_N = 20
TARGET_MAX_N = 24

HCI_DIMENSIONS: List[Tuple[str, str, List[str]]] = [
    ("comprehension", "Mức hiểu (Comprehension)", ["Q1", "Q2", "Q3"]),
    ("low_annoyance", "Độ ít phiền (Low Annoyance)", ["Q4", "Q5", "Q6"]),
    ("control", "Quyền kiểm soát (Control)", ["Q7", "Q8", "Q9"]),
    ("fairness", "Tính công bằng (Fairness)", ["Q10", "Q11", "Q12"]),
]

TASK_TIMING_KEYS: List[Tuple[str, str]] = [
    ("T1_understand_sec", "T1: Hiểu lý do cảnh báo (s)"),
    ("T2_fp_handle_sec", "T2: Xử lý cảnh báo sai FP (s)"),
    ("T3_camera_fix_sec", "T3: Khắc phục lỗi camera (s)"),
    ("T4_quiz_time_sec", "T4: Hoàn thành 5 câu hỏi (s)"),
]

CAMERA_EVENT_TYPES: List[str] = [
    "EYES_CLOSED",
    "MOUTH_OPEN",
    "HEAD_TURNED",
    "FACE_NOT_DETECTED",
    "MULTIPLE_FACES",
]


def _betacf(a: float, b: float, x: float) -> float:
    max_iter = 200
    eps = 3.0e-12
    fpmin = 1.0e-30
    qab = a + b
    qap = a + 1.0
    qam = a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < fpmin:
        d = fpmin
    d = 1.0 / d
    h = d
    for m in range(1, max_iter + 1):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < fpmin:
            d = fpmin
        c = 1.0 + aa / c
        if abs(c) < fpmin:
            c = fpmin
        d = 1.0 / d
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < fpmin:
            d = fpmin
        c = 1.0 + aa / c
        if abs(c) < fpmin:
            c = fpmin
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < eps:
            break
    return h


def _betai(a: float, b: float, x: float) -> float:
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    bt = math.exp(
        math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
        + a * math.log(x) + b * math.log(1.0 - x)
    )
    if x < (a + 1.0) / (a + b + 2.0):
        return bt * _betacf(a, b, x) / a
    return 1.0 - bt * _betacf(b, a, 1.0 - x) / b


def compute_paired_stats(a_vals: List[float], b_vals: List[float]) -> Dict[str, Any]:
    """Tính thống kê mô tả và kiểm định bắt cặp (Paired t-test + Cohen's dz) bằng Python thuần."""
    n = min(len(a_vals), len(b_vals))
    if n == 0:
        return {
            "n": 0,
            "mean_a": None,
            "sd_a": None,
            "mean_b": None,
            "sd_b": None,
            "mean_diff_b_minus_a": None,
            "sd_diff": None,
            "t_stat": None,
            "p_value": None,
            "cohens_dz": None,
        }

    a_sub = a_vals[:n]
    b_sub = b_vals[:n]
    diffs = [b - a for a, b in zip(a_sub, b_sub)]

    mean_a = statistics.mean(a_sub)
    sd_a = statistics.stdev(a_sub) if n > 1 else 0.0
    mean_b = statistics.mean(b_sub)
    sd_b = statistics.stdev(b_sub) if n > 1 else 0.0
    mean_d = statistics.mean(diffs)
    sd_d = statistics.stdev(diffs) if n > 1 else 0.0

    if n > 1 and sd_d > 1e-12:
        t_stat = mean_d / (sd_d / math.sqrt(n))
        df = n - 1
        x = df / (df + t_stat * t_stat)
        p_val = _betai(0.5 * df, 0.5, x)
        cohens_dz = mean_d / sd_d
    else:
        t_stat = None
        p_val = None
        cohens_dz = None

    return {
        "n": n,
        "mean_a": round(mean_a, 3),
        "sd_a": round(sd_a, 3),
        "mean_b": round(mean_b, 3),
        "sd_b": round(sd_b, 3),
        "mean_diff_b_minus_a": round(mean_d, 3),
        "sd_diff": round(sd_d, 3),
        "t_stat": round(t_stat, 3) if t_stat is not None else None,
        "p_value": round(p_val, 4) if p_val is not None else None,
        "cohens_dz": round(cohens_dz, 3) if cohens_dz is not None else None,
    }


@dataclass
class T28AnalysisResult:
    has_hci_data: bool
    has_ai_data: bool
    hci_sample_size: int
    hci_ab_count: int
    hci_ba_count: int
    hci_power_status: str
    hci_dimensions: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    hci_timings: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    hci_quiz_score: Dict[str, Any] = field(default_factory=dict)
    hci_preference_q13: Dict[str, int] = field(default_factory=dict)
    ai_split_name: str = "N/A"
    ai_clip_count: int = 0
    ai_total_duration_sec: float = 0.0
    ai_per_class: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    ai_summary: Dict[str, Any] = field(default_factory=dict)
    generated_figures: List[str] = field(default_factory=list)


def analyze_hci_dataset(hci_records: List[Dict[str, Any]]) -> Dict[str, Any]:
    valid = [r for r in hci_records if bool(r.get("consent", False))]
    n = len(valid)
    ab_cnt = sum(1 for r in valid if str(r.get("order", "")).upper() == "AB")
    ba_cnt = sum(1 for r in valid if str(r.get("order", "")).upper() == "BA")

    if n == 0:
        power_status = "NO_DATA: Chưa có bản ghi User Study hợp lệ (N = 0)."
    elif n < TARGET_MIN_N:
        power_status = (
            f"UNDERPOWERED (N = {n} < {TARGET_MIN_N}): Quy mô mẫu thấp hơn mục tiêu 20–24 người; "
            "chỉ báo cáo xu hướng mô tả, không suy diễn khái quát hóa."
        )
    else:
        power_status = (
            f"TARGET_MET (N = {n}, AB={ab_cnt}, BA={ba_cnt}): Đạt mục tiêu 20–24 người tham gia; "
            "đủ điều kiện kiểm định so sánh bắt cặp AB/BA trên bối cảnh thử nghiệm."
        )

    dim_stats: Dict[str, Dict[str, Any]] = {}
    for key, label, q_keys in HCI_DIMENSIONS:
        a_scores: List[float] = []
        b_scores: List[float] = []
        for r in valid:
            la = r.get("likert_a", {})
            lb = r.get("likert_b", {})
            vals_a = [float(la[q]) for q in q_keys if q in la]
            vals_b = [float(lb[q]) for q in q_keys if q in lb]
            if len(vals_a) == len(q_keys) and len(vals_b) == len(q_keys):
                a_scores.append(statistics.mean(vals_a))
                b_scores.append(statistics.mean(vals_b))
        st = compute_paired_stats(a_scores, b_scores)
        st["label"] = label
        dim_stats[key] = st

    timing_stats: Dict[str, Dict[str, Any]] = {}
    for key, label in TASK_TIMING_KEYS:
        a_t: List[float] = []
        b_t: List[float] = []
        for r in valid:
            va = r.get("version_a", {})
            vb = r.get("version_b", {})
            if key in va and key in vb:
                a_t.append(float(va[key]))
                b_t.append(float(vb[key]))
        st = compute_paired_stats(a_t, b_t)
        st["label"] = label
        timing_stats[key] = st

    qa_scores: List[float] = []
    qb_scores: List[float] = []
    for r in valid:
        va = r.get("version_a", {})
        vb = r.get("version_b", {})
        if "quiz_score" in va and "quiz_score" in vb:
            qa_scores.append(float(va["quiz_score"]))
            qb_scores.append(float(vb["quiz_score"]))
    quiz_stats = compute_paired_stats(qa_scores, qb_scores)

    prefs = {"A": 0, "B": 0, "EQUAL": 0}
    for r in valid:
        p = str(r.get("preference_Q13", "")).upper()
        if p in prefs:
            prefs[p] += 1

    return {
        "has_hci_data": n > 0,
        "sample_size": n,
        "ab_count": ab_cnt,
        "ba_count": ba_cnt,
        "power_status": power_status,
        "dimensions": dim_stats,
        "timings": timing_stats,
        "quiz_score": quiz_stats,
        "preference_q13": prefs,
    }


def generate_figures(result: T28AnalysisResult, figures_dir: Path) -> List[str]:
    """Sinh tối đa 3 biểu đồ 300 DPI nếu matplotlib khả dụng và có dữ liệu thực đo."""
    if not HAS_MATPLOTLIB:
        return []

    figures_dir.mkdir(parents=True, exist_ok=True)
    saved_paths: List[str] = []

    # Biểu đồ 1: 4 khía cạnh HCI (Comprehension, Low Annoyance, Control, Fairness)
    if result.has_hci_data:
        labels = [
            "Mức hiểu\n(Comprehension)",
            "Độ ít phiền\n(Low Annoyance)",
            "Quyền kiểm soát\n(Control)",
            "Tính công bằng\n(Fairness)",
        ]
        keys = ["comprehension", "low_annoyance", "control", "fairness"]
        means_a = [result.hci_dimensions[k]["mean_a"] or 0.0 for k in keys]
        sds_a = [result.hci_dimensions[k]["sd_a"] or 0.0 for k in keys]
        means_b = [result.hci_dimensions[k]["mean_b"] or 0.0 for k in keys]
        sds_b = [result.hci_dimensions[k]["sd_b"] or 0.0 for k in keys]

        x = list(range(len(labels)))
        width = 0.35

        fig, ax = plt.subplots(figsize=(8.5, 4.8), dpi=300)
        rects_a = ax.bar(
            [i - width / 2 for i in x],
            means_a,
            width,
            yerr=sds_a,
            capsize=4,
            label="Phiên bản A (Baseline)",
            color="#94a3b8",
            edgecolor="#334155",
        )
        rects_b = ax.bar(
            [i + width / 2 for i in x],
            means_b,
            width,
            yerr=sds_b,
            capsize=4,
            label="Phiên bản B (HCI-Designed)",
            color="#2563eb",
            edgecolor="#1e3a8a",
        )

        ax.set_ylabel("Điểm trung bình Likert (1–5)", fontsize=10)
        ax.set_title(
            f"So sánh 4 tiêu chí trải nghiệm HCI giữa Bản A và Bản B (N = {result.hci_sample_size})",
            fontsize=11,
            fontweight="bold",
        )
        ax.set_xticks(x)
        ax.set_xticklabels(labels, fontsize=9.5)
        ax.set_ylim(0, 5.6)
        ax.grid(axis="y", linestyle="--", alpha=0.4)
        ax.legend(frameon=True, loc="upper left")

        for rect in rects_a:
            h = rect.get_height()
            ax.annotate(f"{h:.2f}", (rect.get_x() + rect.get_width() / 2, h + 0.12), ha="center", fontsize=8.5)
        for rect in rects_b:
            h = rect.get_height()
            ax.annotate(f"{h:.2f}", (rect.get_x() + rect.get_width() / 2, h + 0.12), ha="center", fontsize=8.5, fontweight="bold")

        fig.tight_layout()
        p1 = figures_dir / "fig1_hci_4dimensions_ab.png"
        fig.savefig(p1)
        plt.close(fig)
        saved_paths.append(p1.as_posix())

        # Biểu đồ 2: Task Timings T1, T2, T3 (giây)
        t_keys = ["T1_understand_sec", "T2_fp_handle_sec", "T3_camera_fix_sec"]
        t_labels = ["T1: Hiểu cảnh báo", "T2: Xử lý báo nhầm (FP)", "T3: Khắc phục lỗi camera"]
        ta_means = [result.hci_timings[k]["mean_a"] or 0.0 for k in t_keys]
        tb_means = [result.hci_timings[k]["mean_b"] or 0.0 for k in t_keys]

        if any(v > 0 for v in ta_means + tb_means):
            xt = list(range(len(t_labels)))
            fig, ax = plt.subplots(figsize=(8.0, 4.4), dpi=300)
            ra = ax.bar([i - width / 2 for i in xt], ta_means, width, label="Phiên bản A", color="#cbd5e1", edgecolor="#475569")
            rb = ax.bar([i + width / 2 for i in xt], tb_means, width, label="Phiên bản B", color="#0d9488", edgecolor="#115e59")
            ax.set_ylabel("Thời gian xử lý trung bình (giây)", fontsize=10)
            ax.set_title(
                f"Thời gian phản ứng & xử lý tình huống (Thấp hơn = Nhanh hơn, N = {result.hci_sample_size})",
                fontsize=11,
                fontweight="bold",
            )
            ax.set_xticks(xt)
            ax.set_xticklabels(t_labels, fontsize=9.5)
            ax.grid(axis="y", linestyle="--", alpha=0.4)
            ax.legend(frameon=True)
            for rect in list(ra) + list(rb):
                h = rect.get_height()
                ax.annotate(f"{h:.1f}s", (rect.get_x() + rect.get_width() / 2, h + 0.15), ha="center", fontsize=8.5)
            fig.tight_layout()
            p2 = figures_dir / "fig2_hci_task_timings_ab.png"
            fig.savefig(p2)
            plt.close(fig)
            saved_paths.append(p2.as_posix())

    # Biểu đồ 3: AI & RulesEngine Event-level Precision / Recall / F1
    if result.has_ai_data:
        prec = [float(result.ai_per_class.get(et, {}).get("precision") or 0.0) for et in CAMERA_EVENT_TYPES]
        rec = [float(result.ai_per_class.get(et, {}).get("recall") or 0.0) for et in CAMERA_EVENT_TYPES]
        f1 = [float(result.ai_per_class.get(et, {}).get("f1") or 0.0) for et in CAMERA_EVENT_TYPES]

        xa = list(range(len(CAMERA_EVENT_TYPES)))
        w3 = 0.25
        fig, ax = plt.subplots(figsize=(9.2, 4.6), dpi=300)
        ax.bar([i - w3 for i in xa], prec, w3, label="Precision", color="#3b82f6")
        ax.bar(xa, rec, w3, label="Recall", color="#10b981")
        ax.bar([i + w3 for i in xa], f1, w3, label="F1-score", color="#f59e0b")

        ax.set_ylabel("Điểm số (0.0 – 1.0)", fontsize=10)
        ax.set_title(
            f"Hiệu năng phát hiện hành vi theo loại Event (Split: {result.ai_split_name}, Clips: {result.ai_clip_count})",
            fontsize=11,
            fontweight="bold",
        )
        ax.set_xticks(xa)
        ax.set_xticklabels(CAMERA_EVENT_TYPES, fontsize=8.5, rotation=12)
        ax.set_ylim(0, 1.12)
        ax.grid(axis="y", linestyle="--", alpha=0.4)
        ax.legend(frameon=True, loc="upper right")
        fig.tight_layout()
        p3 = figures_dir / "fig3_ai_event_metrics.png"
        fig.savefig(p3)
        plt.close(fig)
        saved_paths.append(p3.as_posix())

    return saved_paths


def _fmt_mean_sd(st: Dict[str, Any]) -> str:
    if st.get("n", 0) == 0 or st.get("mean_a") is None:
        return "N/A"
    return f"{st['mean_a']:.2f} ± {st['sd_a']:.2f}"


def _fmt_mean_sd_b(st: Dict[str, Any]) -> str:
    if st.get("n", 0) == 0 or st.get("mean_b") is None:
        return "N/A"
    return f"{st['mean_b']:.2f} ± {st['sd_b']:.2f}"


def _fmt_num(val: Optional[float], digits: int = 4) -> str:
    return f"{val:.{digits}f}" if val is not None else "N/A"


def render_t28_markdown_report(result: T28AnalysisResult) -> str:
    lines: List[str] = [
        "# BÁO CÁO PHÂN TÍCH KẾT QUẢ ĐÁNH GIÁ HCI & AI (TASK T28)",
        "",
        "- **Đề tài:** Hệ thống giám sát trạng thái học tập và hỗ trợ phát hiện hành vi gian lận dựa trên AI (Nhóm 3 — HCI).",
        "- **Người phụ trách:** Nguyễn Đức Huy (Evaluation / HCI).",
        f"- **Trạng thái dữ liệu User Study (T27):** {result.hci_power_status}",
        f"- **Trạng thái dữ liệu AI / Rules Engine (T22):** {'Đã có dữ liệu gán nhãn thực đo' if result.has_ai_data else 'Chưa có dữ liệu test được gán nhãn (N/A — không tuyên bố độ chính xác)'}",
        "",
        "---",
        "",
        "## 1. Phân tích kết quả thực nghiệm HCI (AB/BA Counterbalanced User Study)",
        "",
        f"- **Quy mô mẫu hợp lệ (`Consent = Yes`):** `N = {result.hci_sample_size}` (Mục tiêu thiết kế: `20–24` người; phân bổ thứ tự: `AB = {result.hci_ab_count}`, `BA = {result.hci_ba_count}`).",
        "- **Thiết kế thực nghiệm:** Lặp trong cùng chủ thể (Within-Subject), cân bằng thứ tự AB/BA kết hợp hoán đổi bộ đề X/Y; cả hai phiên chạy trên cùng chuỗi 5 sự kiện giả lập cố định (`00:45 HEAD_TURNED`, `01:40 MOUTH_OPEN [FP]`, `02:35 FACE_NOT_DETECTED`, `03:30 TAB_HIDDEN`, `04:15 MULTIPLE_FACES`).",
        "",
        "### 1.1. Bảng so sánh 4 tiêu chí trải nghiệm (Thang Likert 1–5, điểm cao = tốt hơn)",
        "",
        "| Tiêu chí HCI | Câu hỏi | Bản A (Mean ± SD) | Bản B (Mean ± SD) | Chênh lệch (B − A) | Paired $t$ | $p$-value | Cohen's $d_z$ |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]

    for key, label, q_keys in HCI_DIMENSIONS:
        st = result.hci_dimensions.get(key, {})
        q_str = ", ".join(q_keys)
        diff_str = f"{st['mean_diff_b_minus_a']:+.2f}" if st.get("mean_diff_b_minus_a") is not None else "N/A"
        t_str = f"{st['t_stat']:.2f}" if st.get("t_stat") is not None else "N/A"
        p_str = f"{st['p_value']:.4f}" if st.get("p_value") is not None else "N/A"
        d_str = f"{st['cohens_dz']:.2f}" if st.get("cohens_dz") is not None else "N/A"
        lines.append(
            f"| **{label}** | `{q_str}` | {_fmt_mean_sd(st)} | {_fmt_mean_sd_b(st)} | "
            f"**{diff_str}** | {t_str} | {p_str} | {d_str} |"
        )

    lines.extend([
        "",
        "### 1.2. Bảng thời gian thao tác & Kết quả bài làm (Task Timings & Quiz Score)",
        "",
        "| Nhiệm vụ / Chỉ số | Bản A (Mean ± SD) | Bản B (Mean ± SD) | Chênh lệch (B − A) | Paired $t$ | $p$-value |",
        "| :--- | :---: | :---: | :---: | :---: | :---: |",
    ])

    for key, label in TASK_TIMING_KEYS:
        st = result.hci_timings.get(key, {})
        diff_str = f"{st['mean_diff_b_minus_a']:+.2f}s" if st.get("mean_diff_b_minus_a") is not None else "N/A"
        t_str = f"{st['t_stat']:.2f}" if st.get("t_stat") is not None else "N/A"
        p_str = f"{st['p_value']:.4f}" if st.get("p_value") is not None else "N/A"
        lines.append(
            f"| {label} | {_fmt_mean_sd(st)} | {_fmt_mean_sd_b(st)} | {diff_str} | {t_str} | {p_str} |"
        )

    qs = result.hci_quiz_score
    q_diff = f"{qs['mean_diff_b_minus_a']:+.2f}" if qs.get("mean_diff_b_minus_a") is not None else "N/A"
    lines.append(
        f"| Điểm bài trắc nghiệm (0–5 điểm) | {_fmt_mean_sd(qs)} | {_fmt_mean_sd_b(qs)} | {q_diff} | "
        f"{_fmt_num(qs.get('t_stat'), 2)} | {_fmt_num(qs.get('p_value'), 4)} |"
    )

    pref = result.hci_preference_q13
    lines.extend([
        "",
        f"- **Lựa chọn ưu tiên tổng thể (`Q13`):** Phiên bản B: **{pref.get('B', 0)}** | Phiên bản A: **{pref.get('A', 0)}** | Không khác biệt: **{pref.get('EQUAL', 0)}**.",
        "",
        "---",
        "",
        "## 2. Phân tích kết quả kỹ thuật AI & Rules Engine v1",
        "",
        f"- **Phân tập đánh giá:** `{result.ai_split_name}` | **Số clip hợp lệ:** `{result.ai_clip_count}` | **Tổng thời lượng:** `{result.ai_total_duration_sec:.1f}s`.",
        f"- **Tổng hợp Event-level (Temporal IoU $\\ge 0.50$):** Micro-Precision = `{_fmt_num(result.ai_summary.get('micro_precision'))}`, "
        f"Micro-Recall = `{_fmt_num(result.ai_summary.get('micro_recall'))}`, "
        f"Micro-F1 = `{_fmt_num(result.ai_summary.get('micro_f1'))}`, "
        f"Tổng FP/phút = `{_fmt_num(result.ai_summary.get('total_fp_per_minute'), 2)}`.",
        "",
        "| Loại sự kiện (`event_type`) | GT | Pred | TP | FP | FN | Precision | Recall | F1-score | FP / phút |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ])

    for et in CAMERA_EVENT_TYPES:
        c = result.ai_per_class.get(et, {})
        lines.append(
            f"| `{et}` | {c.get('gt_count', 0)} | {c.get('pred_count', 0)} | "
            f"{c.get('tp', 0)} | {c.get('fp', 0)} | {c.get('fn', 0)} | "
            f"{_fmt_num(c.get('precision'))} | {_fmt_num(c.get('recall'))} | "
            f"{_fmt_num(c.get('f1'))} | {_fmt_num(c.get('fp_per_minute'), 2)} |"
        )

    lines.extend([
        "",
        "---",
        "",
        "## 3. Biểu đồ trực quan hóa (Figures)",
        "",
    ])

    if result.generated_figures:
        for fig_path in result.generated_figures:
            lines.append(f"- Đã xuất biểu đồ: `{fig_path}`")
    else:
        lines.append("- *Chưa xuất file ảnh PNG (do chưa có dữ liệu thực đo đầu vào hoặc môi trường chưa cài `matplotlib`). Chạy lại `generate_t28_evaluation.py` sau khi nạp dữ liệu thật để tự động tạo 3 biểu đồ 300 DPI.*")

    lines.extend([
        "",
        "---",
        "",
        "## 4. Giới hạn suy diễn nhân quả & Hạn chế nghiên cứu (Limitations & Epistemic Guardrails)",
        "",
        "> **Cam kết khoa học (Task T28):** Báo cáo tuân thủ nghiêm ngặt nguyên tắc **không suy diễn nhân quả vượt quá phạm vi thiết kế thực nghiệm và nguồn lực dữ liệu hiện có**:",
        "",
        "1. **Không suy diễn hiệu quả ngăn chặn gian lận thực tế:** Thực nghiệm User Study đo lường phản ứng của người dùng trước các tình huống cảnh báo mô phỏng trong 5 phút làm bài trắc nghiệm kiến thức phổ thông. Kết quả cao hơn ở Bản B về *mức hiểu*, *quyền kiểm soát* và *tính công bằng* **không chứng minh** rằng hệ thống làm giảm tỷ lệ gian lận trong một kỳ thi thực tế có động cơ điểm số cao.",
        "2. **Không suy diễn tác động học tập dài hạn:** Điểm bài trắc nghiệm ngắn hạn (`0–5` câu) chỉ đóng vai trò biến kiểm soát để đảm bảo người tham gia có thực hiện nhiệm vụ chính, **không** phản ánh sự cải thiện kết quả học tập hay khả năng ghi nhớ kiến thức.",
        "3. **Giới hạn về cỡ mẫu và tính khái quát hóa:** Mục tiêu mẫu thiết kế là `20–24` sinh viên đại học. Nếu số mẫu thực tế thu thập được ít hơn `20`, các giá trị $p$-value chỉ mang tính tham khảo thăm dò; đồng thời mẫu sinh viên công nghệ không đại diện cho học sinh phổ thông, người lớn tuổi hoặc người dùng gặp khó khăn về thị giác/thao tác.",
        "4. **Giới hạn về tính chân thực sinh thái (Ecological Validity):** Kịch bản 5 sự kiện giả lập cố định giúp đảm bảo tính công bằng tuyệt đối giữa điều kiện A và B, nhưng chưa tái hiện được sự biến thiên tự nhiên về ánh sáng, góc camera, tiếng ồn môi trường và áp lực thời gian của một buổi học/thi kéo dài 60–120 phút.",
        "5. **Ranh giới giữa đánh giá giao diện và độ chính xác AI:** Trải nghiệm giao diện Bản B được đánh giá độc lập thông qua kịch bản kích hoạt chuẩn hóa; do đó, điểm hài lòng cao về UI **không thay thế** cho yêu cầu kiểm chứng Precision/Recall/F1 của mô hình `ai-core` trên tập `final_test` được gán nhãn đầy đủ.",
        "",
    ])
    return "\n".join(lines)


def build_t28_evaluation(
    hci_json_path: Optional[Path] = None,
    ai_metrics_json_path: Optional[Path] = None,
    figures_dir: Optional[Path] = DEFAULT_FIGURES_DIR,
) -> T28AnalysisResult:
    hci_records: List[Dict[str, Any]] = []
    if hci_json_path is not None and hci_json_path.exists():
        raw_hci = json.loads(hci_json_path.read_text(encoding="utf-8"))
        hci_records = raw_hci.get("participants", raw_hci) if isinstance(raw_hci, dict) else raw_hci

    hci_summary = analyze_hci_dataset(hci_records)

    has_ai = False
    ai_split = "N/A"
    ai_clips = 0
    ai_dur_sec = 0.0
    ai_per_class: Dict[str, Dict[str, Any]] = {}
    ai_sum: Dict[str, Any] = {}

    if ai_metrics_json_path is not None and ai_metrics_json_path.exists():
        raw_ai = json.loads(ai_metrics_json_path.read_text(encoding="utf-8"))
        has_ai = bool(raw_ai.get("has_labeled_evaluation", False))
        ai_split = str(raw_ai.get("split_name", "N/A"))
        ai_clips = len(raw_ai.get("evaluated_clip_ids", []))
        ai_dur_sec = float(raw_ai.get("total_duration_ms", 0)) / 1000.0
        ai_per_class = raw_ai.get("per_class", {})
        ai_sum = {
            "micro_precision": raw_ai.get("micro_precision"),
            "micro_recall": raw_ai.get("micro_recall"),
            "micro_f1": raw_ai.get("micro_f1"),
            "macro_f1": raw_ai.get("macro_f1"),
            "total_fp_per_minute": raw_ai.get("total_fp_per_minute"),
        }

    result = T28AnalysisResult(
        has_hci_data=hci_summary["has_hci_data"],
        has_ai_data=has_ai,
        hci_sample_size=hci_summary["sample_size"],
        hci_ab_count=hci_summary["ab_count"],
        hci_ba_count=hci_summary["ba_count"],
        hci_power_status=hci_summary["power_status"],
        hci_dimensions=hci_summary["dimensions"],
        hci_timings=hci_summary["timings"],
        hci_quiz_score=hci_summary["quiz_score"],
        hci_preference_q13=hci_summary["preference_q13"],
        ai_split_name=ai_split,
        ai_clip_count=ai_clips,
        ai_total_duration_sec=ai_dur_sec,
        ai_per_class=ai_per_class,
        ai_summary=ai_sum,
    )

    if figures_dir is not None:
        result.generated_figures = generate_figures(result, figures_dir)

    return result


def main() -> None:
    parser = argparse.ArgumentParser(description="Task T28 - Combined HCI & AI Evaluation Analyzer and Chart Generator")
    parser.add_argument("--hci-input", type=Path, default=Path("data/hci/user_study_responses.json"), help="File JSON dữ liệu ẩn danh T27")
    parser.add_argument("--ai-metrics", type=Path, default=Path("data/ai-signals/t22_metrics.json"), help="File JSON xuất từ evaluate_t22_report.py")
    parser.add_argument("--figures-dir", type=Path, default=DEFAULT_FIGURES_DIR, help="Thư mục lưu biểu đồ PNG")
    parser.add_argument("--report-md", type=Path, default=DEFAULT_REPORT_MD, help="Đường dẫn báo cáo Markdown đầu ra")
    parser.add_argument("--summary-json", type=Path, default=None, help="Đường dẫn xuất JSON tổng hợp (tùy chọn)")
    args = parser.parse_args()

    result = build_t28_evaluation(
        hci_json_path=args.hci_input,
        ai_metrics_json_path=args.ai_metrics,
        figures_dir=args.figures_dir,
    )

    md_text = render_t28_markdown_report(result)
    args.report_md.parent.mkdir(parents=True, exist_ok=True)
    with open(args.report_md, "w", encoding="utf-8", newline="\n") as f:
        f.write(md_text)

    if args.summary_json is not None:
        args.summary_json.parent.mkdir(parents=True, exist_ok=True)
        with open(args.summary_json, "w", encoding="utf-8", newline="\n") as f:
            json.dump(asdict(result), f, indent=2, ensure_ascii=False)
            f.write("\n")

    print(f"HCI Status: {result.hci_power_status}")
    print(f"AI Data Available: {result.has_ai_data}")
    print(f"Figures Generated: {len(result.generated_figures)}")
    print(f"T28 Evaluation Report written to: {args.report_md}")


if __name__ == "__main__":
    main()