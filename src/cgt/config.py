"""Declared settings. Thresholds are fixed BEFORE any evaluation and are not tuned on evaluation scenarios.

Values marked ASSUMPTION are operator settings or modelling choices, not facts about a real turbine.
"""
from dataclasses import dataclass

COL = {
    "time": "time_stamp",
    "asset": "asset_id",
    "split": "train_test",
    "status": "status_type_id",
    "ambient": "sensor_0_avg",
    "wind": "wind_speed_3_avg",
    "oil": "sensor_12_avg",
    "hs_bearing": "sensor_11_avg",
    "gen_rpm": "sensor_18_avg",
    "power": "power_30_avg",
}
STEP_MINUTES = 10


@dataclass(frozen=True)
class Policy:
    """Decision thresholds, declared up front (handoff section 8)."""
    oil_limit_c: float = 57.0
    target_alarm_prob: float = 0.10
    horizon_steps: int = 36
    max_derate: float = 0.30
    min_robust_share: float = 0.80
    min_info_gain_bits: float = 0.10


POLICY = Policy()
