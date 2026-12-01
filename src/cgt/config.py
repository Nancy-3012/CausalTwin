"""Declared settings. Thresholds are fixed BEFORE any evaluation and are not tuned on evaluation scenarios.

Values marked ASSUMPTION are operator settings or modelling choices, not facts about a real turbine.
"""
from dataclasses import dataclass

# Farm A column names (CARE to Compare, Wind Farm A). Source: feature_description.csv.
COL = {
    "time": "time_stamp",
    "asset": "asset_id",
    "split": "train_test",
    "status": "status_type_id",
    "ambient": "sensor_0_avg",       # ambient temperature, degrees C
    "wind": "wind_speed_3_avg",      # wind speed, m/s
    "oil": "sensor_12_avg",          # gearbox oil temperature, degrees C
    "hs_bearing": "sensor_11_avg",   # gearbox high-speed bearing temperature, degrees C
    "gen_rpm": "sensor_18_avg",      # generator rpm
    "power": "power_30_avg",         # grid power, scaled (about 0 to 1) in this dataset
}
STEP_MINUTES = 10


@dataclass(frozen=True)
class Policy:
    """Decision thresholds, declared up front (handoff section 8)."""
    oil_limit_c: float = 57.0          # ASSUMPTION: stand-in alarm limit between the 97th and 99th percentile of Farm A oil temperature (56 and 58 C); real limit unknown
    target_alarm_prob: float = 0.10    # ASSUMPTION: acceptable probability of crossing the limit in the horizon
    horizon_steps: int = 36            # 6 hours of 10-minute steps
    max_derate: float = 0.30           # ASSUMPTION: derate cap (fraction of power)
    min_robust_share: float = 0.80     # share of plausible graphs that must agree for ACT
    min_info_gain_bits: float = 0.10   # epsilon for TEST


POLICY = Policy()
