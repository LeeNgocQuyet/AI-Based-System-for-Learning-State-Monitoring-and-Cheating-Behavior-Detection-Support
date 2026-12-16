from __future__ import annotations

import json
from pathlib import Path

OUT_PATH = Path("data/hci/user_study_responses.json")


def prompt_likert(version_label: str) -> dict[str, int]:
    print(f"\n--- Nhập điểm Likert (1-5) cho Phiên bản {version_label} ---")
    scores = {}
    for i in range(1, 13):
        while True:
            val = input(f"  Q{i} (1-5): ").strip()
            if val in {"1", "2", "3", "4", "5"}:
                scores[f"Q{i}"] = int(val)
                break
            print("  Chỉ nhập số nguyên từ 1 đến 5.")
    return scores


def prompt_timings(version_label: str) -> dict[str, float]:
    print(f"\n--- Nhập thời gian thao tác (giây) & điểm bài cho Phiên bản {version_label} ---")
    return {
        "T1_understand_sec": float(input("  T1 - Hiểu lý do cảnh báo (giây): ").strip()),
        "T2_fp_handle_sec": float(input("  T2 - Xử lý báo nhầm FP (giây): ").strip()),
        "T3_camera_fix_sec": float(input("  T3 - Khắc phục lỗi camera (giây): ").strip()),
        "T4_quiz_time_sec": float(input("  T4 - Tổng thời gian làm 5 câu (giây): ").strip()),
        "quiz_score": int(input("  Điểm trắc nghiệm (0-5): ").strip()),
    }


def main() -> None:
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    if OUT_PATH.exists():
        data = json.loads(OUT_PATH.read_text(encoding="utf-8"))
    else:
        data = {"study_version": "1.0", "participants": []}

    pid = input("Mã ẩn danh (vd U01): ").strip().upper()
    consent = input("Đã xác nhận Consent? (y/n): ").strip().lower() == "y"
    order = input("Thứ tự chạy (AB hoặc BA): ").strip().upper()

    likert_a = prompt_likert("A")
    version_a = prompt_timings("A")
    likert_b = prompt_likert("B")
    version_b = prompt_timings("B")
    pref = input("\nQ13 - Ưu tiên phiên bản nào? (A / B / EQUAL): ").strip().upper()

    record = {
        "participant_id": pid,
        "consent": consent,
        "order": order,
        "likert_a": likert_a,
        "likert_b": likert_b,
        "version_a": version_a,
        "version_b": version_b,
        "preference_Q13": pref,
    }

    participants = [p for p in data["participants"] if p["participant_id"] != pid]
    participants.append(record)
    participants.sort(key=lambda x: x["participant_id"])
    data["participants"] = participants

    with open(OUT_PATH, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write("\n")

    print(f"\nĐã lưu {pid} vào {OUT_PATH} (Tổng mẫu hiện có: {len(participants)}).")


if __name__ == "__main__":
    main()