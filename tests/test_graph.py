import hashlib, json, math, os, re, sys
ROOT = os.path.dirname(os.path.dirname(__file__))
sys.path.insert(0, os.path.join(ROOT, "src"))
from cgt.sim.gearbox import GROUND_TRUTH_EDGES


def _res():
    return json.load(open(os.path.join(ROOT, "results", "graph_stability.json")))


def _site():
    t = open(os.path.join(ROOT, "site", "data", "graph_data.js")).read()
    return json.loads(re.match(r"window\.GRAPH = (.*);\s*$", t, re.S).group(1))


def _finite(x):
    if isinstance(x, float): assert math.isfinite(x)
    elif isinstance(x, dict): [_finite(v) for v in x.values()]
    elif isinstance(x, list): [_finite(v) for v in x]


def test_preregistration_file_unchanged_since_the_run():
    h = hashlib.sha256(open(os.path.join(ROOT, "results", "PREREGISTRATION_graph.md"), "rb").read()).hexdigest()
    assert _res()["preregistration_sha256"] == h


def test_scored_links_are_the_simulators_observed_true_links():
    truth = {(s, t, l) for s, t, l, g, n in GROUND_TRUTH_EDGES if s != "derate" and s != "cooler_eff" and s != t}
    assert {tuple(x) for x in _res()["true_observed_links"]} == truth


def test_site_data_matches_results_and_is_finite():
    r, g = _res(), _site()
    _finite(g)
    assert g["preregistration_sha256"] == r["preregistration_sha256"]
    for sc, s in r["scenarios"].items():
        for rg, v in s["regimes"].items():
            gv = g["scenarios"][sc]["regimes"][rg]
            assert gv["true_found"] == v["true_found"] and gv["true_missed"] == v["true_missed"]
            assert gv["edges"] == [e for e in v["edges"] if e["freq"] >= 0.15]
            assert v["windows_used"] + v["windows_skipped"] == len(r["window_starts_day"])


def test_stability_arithmetic_and_stable_flag():
    for s in _res()["scenarios"].values():
        for v in s["regimes"].values():
            for e in v["edges"]:
                assert 0 < e["freq"] <= 1 and e["stable"] == (e["freq"] >= 0.80)
                assert e["source"] != e["target"] and e["lag"] in (0, 1, 2, 3)
            stable = {(e["source"], e["target"], e["lag"]) for e in v["edges"] if e["stable"]}
            assert {tuple(x) for x in v["extra_stable"]} == {k for k in stable if not any(e["true"] and (e["source"], e["target"], e["lag"]) == k for e in v["edges"])}


def test_physical_priors_hold_in_every_reported_edge():
    for s in _res()["scenarios"].values():
        for v in s["regimes"].values():
            for e in v["edges"]:
                assert e["target"] not in ("wind", "ambient")            # nothing causes the weather
                assert e["source"] not in ("bearing", "gen_rpm")         # effects have no children
