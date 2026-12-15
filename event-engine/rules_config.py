from dataclasses import dataclass, field


@dataclass
class TemporalRuleConfig:
    event_type: str
    onset_sec: float      # Thời gian duy trì tối thiểu để xác nhận sự kiện
    offset_sec: float     # Thời gian ổn định trở lại để đóng sự kiện
    cooldown_sec: float   # Thời gian nghỉ sau khi đóng sự kiện
    pending_grace_sec: float = 0.0  # Chịu đựng mất tín hiệu thoáng qua trong lúc PENDING


@dataclass
class EngineConfig:
    engine_version: str = "1.0.0"

    # Hệ số làm mượt EMA (0 < alpha <= 1)
    ema_alpha: float = 0.4
    # Thời gian chịu đựng khi mất landmarks thoáng qua (giây)
    landmark_grace_sec: float = 0.5
    # Phát sự kiện ngay khi đạt onset_sec (dùng cho luồng cảnh báo webcam trực tiếp)
    emit_on_onset: bool = False

    # Ngưỡng vật lý (Hysteresis: ngưỡng vào != ngưỡng thoát để chống nhấp nháy)
    ear_onset_threshold: float = 0.20
    ear_offset_threshold: float = 0.25

    mar_onset_threshold: float = 0.60
    mar_offset_threshold: float = 0.40

    yaw_onset_deg: float = 30.0
    yaw_offset_deg: float = 15.0
    pitch_onset_deg: float = 25.0
    pitch_offset_deg: float = 15.0

    # 5 quy tắc khớp đúng enum trong shared/schemas/event.schema.json
    eyes_closed: TemporalRuleConfig = field(
        default_factory=lambda: TemporalRuleConfig(
            event_type="EYES_CLOSED",
            onset_sec=3.0,
            offset_sec=2.0,
            cooldown_sec=5.0,
        )
    )
    mouth_open: TemporalRuleConfig = field(
        default_factory=lambda: TemporalRuleConfig(
            event_type="MOUTH_OPEN",
            onset_sec=2.0,
            offset_sec=1.5,
            cooldown_sec=8.0,
        )
    )
    head_turned: TemporalRuleConfig = field(
        default_factory=lambda: TemporalRuleConfig(
            event_type="HEAD_TURNED",
            onset_sec=5.0,
            offset_sec=2.0,
            cooldown_sec=5.0,
        )
    )
    head_nod: TemporalRuleConfig = field(
        default_factory=lambda: TemporalRuleConfig(
            event_type="HEAD_NOD",
            onset_sec=1.2,
            offset_sec=1.5,
            cooldown_sec=5.0,
        )
    )
    face_not_detected: TemporalRuleConfig = field(
        default_factory=lambda: TemporalRuleConfig(
            event_type="FACE_NOT_DETECTED",
            onset_sec=2.5,
            offset_sec=2.0,
            cooldown_sec=5.0,
        )
    )
    multiple_faces: TemporalRuleConfig = field(
        default_factory=lambda: TemporalRuleConfig(
            event_type="MULTIPLE_FACES",
            onset_sec=2.5,
            offset_sec=2.0,
            cooldown_sec=5.0,
        )
    )
    phone_detected: TemporalRuleConfig = field(
        default_factory=lambda: TemporalRuleConfig(
            event_type="PHONE_DETECTED",
            onset_sec=1.0,
            offset_sec=1.0,
            cooldown_sec=5.0,
        )
    )

    @classmethod
    def for_live_webcam(cls, inner_lip_mar: bool = True) -> "EngineConfig":
        """Tạo cấu hình tối ưu cho cảnh báo trực tiếp từ webcam (phát tại onset + khớp thang MAR môi trong)."""
        cfg = cls(
            emit_on_onset=True,
            head_turned=TemporalRuleConfig(
                event_type="HEAD_TURNED",
                onset_sec=3.0,
                offset_sec=1.5,
                cooldown_sec=5.0,
            ),
            face_not_detected=TemporalRuleConfig(
                event_type="FACE_NOT_DETECTED",
                onset_sec=2.0,
                offset_sec=1.5,
                cooldown_sec=5.0,
            ),
            multiple_faces=TemporalRuleConfig(
                event_type="MULTIPLE_FACES",
                onset_sec=1.5,
                offset_sec=1.5,
                cooldown_sec=5.0,
            ),
            phone_detected=TemporalRuleConfig(
                event_type="PHONE_DETECTED",
                onset_sec=0.7,
                offset_sec=1.0,
                cooldown_sec=5.0,
                pending_grace_sec=0.45,
            ),
        )
        if inner_lip_mar:
            cfg.mar_onset_threshold = 0.18
            cfg.mar_offset_threshold = 0.10
        return cfg
