import json, math, os

ROOT = os.path.dirname(os.path.dirname(__file__))


def _demo():
    return json.load(open(os.path.join(ROOT, "site", "data", "demo_data.json")))


def _no_nan(x):
    if isinstance(x, float):
        assert math.isfinite(x)
    elif isinstance(x, dict):
        [_no_nan(v) for v in x.values()]
    elif isinstance(x, list):
        [_no_nan(v) for v in x]


def test_demo_numbers_come_from_results_files():
    d = _demo()
    m = json.load(open(os.path.join(ROOT, "results", "metrics.json")))
    assert d["evaluation_v1"]["methods"]["m3"]["energy_lost"]["value"] == m["methods"]["m3"]["energy_lost"]["value"]
    r1 = json.load(open(os.path.join(ROOT, "results", "r1_real_heldout.json")))
    assert len(d["r1_real"]) == len(r1) == 5


def test_every_moment_has_a_complete_receipt_and_oracle_check():
    d = _demo()
    kinds = {m["kind"] for m in d["moments"]}
    assert {"act_success", "act_wasted", "abstain", "clear"} <= kinds
    for m in d["moments"]:
        assert m["decision"] in ("ACT", "ABSTAIN", "CLEAR")
        r = m["receipt"]
        assert r["candidates"] and r["capacity"] and r["safety_checks"]
        assert set(m["pred"]) == set(m["truth"]) == set(m["verification"])
        if m["decision"] == "ABSTAIN":
            assert r["derate"] is None
        if m["decision"] == "ACT":
            assert 0 < r["derate"] <= d["policy"]["max_derate"]
    _no_nan(d)


def test_the_wasted_cut_is_really_wasted_and_the_success_really_prevents_an_alarm():
    d = _demo()
    by = {m["kind"]: m for m in d["moments"]}
    w = by["act_wasted"]; v = w["verification"][str(w["receipt"]["derate"])]
    assert v["peak_without_c"] - v["peak_with_c"] < 0.3
    s = by["act_success"]; v = s["verification"][str(s["receipt"]["derate"])]
    assert v["alarm_without"] and not v["alarm_with"]
