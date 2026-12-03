# For judges: where to check each criterion in one click

Live demo: https://causaltwin-site.vercel.app (no login). Repository: https://github.com/Nancy-3012/CausalTwin

The idea in one line: a causal digital twin that predicts what a power cut will really do to gearbox oil temperature, recommends the smallest safe cut with its energy cost, and says "no recommendation" when the evidence is thin.

| Criterion (weight) | Strongest evidence | Where |
|---|---|---|
| Technical (25) | Grey-box thermal model with a capacity-limited cooler, a decision gate (act, clear or abstain) and a pre-registered evaluation. 200 simulated runs, 2,400 decisions. The gate gives up 65 percent less energy than always acting. | `ARCHITECTURE.md`, `results/PREREGISTRATION.md`, `results/evaluation_v1.md`, `results/metrics.json` |
| Innovation (20) | The system declines to act when its own evidence is thin, and separates correlation from intervention. A correlation model that ignores this avoids none of the alarms. | Demo tab "A cut that does not help"; table in `README.md` section Results |
| Impact (20) | Wrong cuts cost energy or the gearbox. The twin reports the energy cost of every cut. Real held-out turbines: 6 h oil error 2.3 to 3.0 C against 5.1 to 5.9 C for repeating the last reading. | `results/r1_real_heldout.md`, demo section "Real turbines" |
| UX (15) | Four precomputed cases and a live "Your situation" tool that calls the real engine. Sliders show forecast bands for every cut. Refusals are shown plainly. | Demo "Try it" section; `POST /api/analyze` |
| Feasibility (10) | Runs on 2 vCPU and 8 GB with no GPU and no LLM. Fit takes 2.4 s, the engine about 0.3 s. 74 tests pass from a clean install. | `README.md` section Reproduce; `pytest` |
| Presentation (10) | Deck and video as linked in the submission form. | Submission form |

## Run it yourself in three commands

    pip install -r requirements-lock.txt && pip install -e . pytest
    pytest
    python scripts/serve.py        # http://localhost:8000

## What is real and what is simulated

Every simulated number is labelled SIMULATED on the page and in the README. The only real-data result is the 6 h temperature forecast on five held-out turbines of CARE to Compare Wind Farm A. No real turbine data contains a power cut, so the effect of a cut is checked only in the simulator. Full list of limits: `README.md`, section Limits. Every number and where it comes from: `CLAIMS.md`.
