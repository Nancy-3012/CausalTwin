"""Loader for CARE to Compare, Wind Farm A (EDP open data). Raw files are NOT stored in this repo.

Download the dataset (Zenodo, CC BY-SA 4.0 on the record read) and set CGT_FARMA_DIR to the
'Wind Farm A' folder that contains datasets/, event_info.csv and feature_description.csv.
"""
import os
import pandas as pd
from ..config import COL


def farma_dir() -> str:
    d = os.environ.get("CGT_FARMA_DIR")
    if not d or not os.path.isdir(d):
        raise FileNotFoundError("Set CGT_FARMA_DIR to the 'Wind Farm A' folder (see README).")
    return d


def event_info(base: str | None = None) -> pd.DataFrame:
    base = base or farma_dir()
    return pd.read_csv(os.path.join(base, "event_info.csv"), sep=";")


def load_dataset(event_id: int, base: str | None = None) -> pd.DataFrame:
    base = base or farma_dir()
    d = pd.read_csv(os.path.join(base, "datasets", f"{event_id}.csv"), sep=";")
    d[COL["time"]] = pd.to_datetime(d[COL["time"]])
    return d


def normal_operation(d: pd.DataFrame) -> pd.DataFrame:
    """Status 0 only (normal production). Farm A contains no derated status (1), see handoff E3."""
    return d[d[COL["status"]] == 0]


def contiguous_segments(d: pd.DataFrame, min_len: int = 36):
    """Yield runs of consecutive 10-minute rows with no gap, for dynamic (lagged) fitting."""
    t = d[COL["time"]].values
    gaps = (t[1:] - t[:-1]) != pd.Timedelta(minutes=10).to_timedelta64()
    idx = [0] + list((gaps.nonzero()[0] + 1)) + [len(d)]
    for a, b in zip(idx[:-1], idx[1:]):
        if b - a >= min_len:
            yield d.iloc[a:b]
