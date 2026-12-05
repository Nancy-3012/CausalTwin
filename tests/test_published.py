"""Published numbers must trace to results files, config constants or the engine. Offline; run by pytest."""
import json, os, re, sys
ROOT = os.path.dirname(os.path.dirname(__file__))
sys.path.insert(0, os.path.join(ROOT, "src"))
from cgt.config import Policy
from cgt import service
J = lambda *p: json.load(open(os.path.join(ROOT, *p)))
HTML = open(os.path.join(ROOT, "site", "index.html")).read()
JS = open(os.path.join(ROOT, "site", "app.js")).read()


def test_site_evaluations_are_the_results_files():
    d = J("site", "data", "demo_data.json")
    assert d["evaluation_v1"] == J("results", "metrics.json")
    assert d["evaluation_v2"] == J("results", "metrics_v2.json")
    assert d["evaluation_rep"] == J("results", "metrics_paired.json")
    assert d["r1_real"] == J("results", "r1_real_heldout.json")


def test_demo_js_and_json_hold_the_same_data():
    t = open(os.path.join(ROOT, "site", "data", "demo_data.js")).read()
    assert json.loads(t[t.index("{"):t.rindex("}") + 1]) == J("site", "data", "demo_data.json")


def test_policy_shown_on_site_is_the_engine_policy_and_the_limits_text_matches():
    p, d = Policy(), J("site", "data", "demo_data.json")["policy"]
    assert d["oil_limit_c"] == p.oil_limit_c and d["target_alarm_prob"] == p.target_alarm_prob and d["max_derate"] == p.max_derate
    assert "The 57 &deg;C limit, the 10% risk target and the 30% cut cap" in HTML
    assert (p.oil_limit_c, p.target_alarm_prob, p.max_derate) == (57.0, 0.10, 0.30)


def test_typed_constants_in_text_match_code():
    ev = open(os.path.join(ROOT, "scripts", "evaluate.py")).read()
    assert 'peak_drop"] < 0.3' in ev and "falls by less than 0.3 &deg;C" in HTML       # strict ineffective test
    assert "433 rows" in HTML and service.N_HIST == 433
    assert "about 53 to 56.5" in HTML and "20 &deg;C or more" in HTML                    # tested region (calibration.py defaults)
    src = open(os.path.join(ROOT, "src", "cgt", "calibration.py")).read()
    assert "lo_oil=53.0, hi_oil=56.5, min_amb=20.0" in src.replace("\n", " ")
    assert service.ENVELOPE == {"oil_c": (52.0, 58.0), "ambient_min_c": 19.0}


def test_limits_figure_and_energy_claim_are_computed_not_typed():
    assert "Math.round(E.methods.m3.ineffective_rate.value * 10)" in JS
    assert "E.methods.m3.energy_lost.value / E.methods.m2.energy_lost.value" in JS
    assert "every result number" in HTML.lower() and "none is typed by hand" not in HTML


def test_real_turbine_rounding_is_half_up():
    assert "r1(a.rmse_360min)" in JS and "r1(a.persistence_rmse_360min)" in JS and "toFixed(1) + \" \\u00b0C twin\"" not in JS


def test_energy_and_alarm_shares_quoted_in_docs_match_exact_metrics():
    m = J("results", "metrics.json")["methods"]
    less = round((1 - m["m3"]["energy_lost"]["value"] / m["m2"]["energy_lost"]["value"]) * 100)
    share = round(m["m3"]["overheating_avoided"]["value"] / m["m2"]["overheating_avoided"]["value"] * 100)
    readme = open(os.path.join(ROOT, "README.md")).read(); ev = open(os.path.join(ROOT, "results", "evaluation_v1.md")).read()
    assert (less, share) == (65, 76)
    assert f"gives up {less} percent less energy" in readme and f"avoids {share} percent as many alarms" in readme
    assert f"gives up {less} percent less energy" in ev and f"{share} percent as many alarms" in ev


def test_simulator_check_shows_forecast_beside_actual_energy_and_refusals_clear_stale_results():
    assert "Energy actually given up" in JS and "using power paths from similar past days" in JS
    assert 'Nothing is drawn in the demo above for this input' in JS and 'var wasLive = M().kind === "live"' in JS
    css = open(os.path.join(ROOT, "site", "style.css")).read()
    assert ".gwrap>*{min-width:0}" in css and "minmax(0,1fr)" in css                 # no sideways page scroll on phones
