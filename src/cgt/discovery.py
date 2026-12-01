"""Causal discovery wrapper (Tigramite PCMCI+, ParCorr) with physical priors.

Priors (physics, not data): nothing causes wind or ambient temperature; bearing and gen_rpm are effects only;
the actuator (derate) can only cause power. Contemporaneous and lagged links are both searched (tau_min = 0).
"""
from __future__ import annotations
import numpy as np, pandas as pd
from tigramite import data_processing as pp
from tigramite.pcmci import PCMCI
from tigramite.independence_tests.parcorr import ParCorr

NODES_DEFAULT = ["wind", "ambient", "power", "gen_rpm", "oil", "bearing"]
EXOGENOUS = {"wind", "ambient"}
SINKS = {"bearing", "gen_rpm"}          # may have parents, never children


def link_assumptions(nodes, tau_max, use_priors=True):
    """Tigramite link_assumptions: {target_idx: {(source_idx, -lag): '-?>'...}} meaning allowed/forbidden."""
    if not use_priors:
        return None
    idx = {n: i for i, n in enumerate(nodes)}
    la = {}
    for tn in nodes:
        j = idx[tn]; la[j] = {}
        for sn in nodes:
            i = idx[sn]
            for lag in range(0, tau_max + 1):
                if lag == 0 and i == j:
                    continue
                if tn in EXOGENOUS and sn != tn:      # nothing causes wind or ambient (own past allowed)
                    continue
                if sn in SINKS:                       # sinks have no children
                    continue
                la[j][(i, -lag)] = "-?>" if lag > 0 else "o?o"
    return la


def run_pcmci_plus(df: pd.DataFrame, nodes=None, tau_max=3, alpha=0.01, use_priors=True, standardize=True, seed=0, regime_mask=None):
    """regime_mask: boolean array, True where the sample belongs to the regime to analyse (conditioning on EXOGENOUS
    variables only, e.g. hot and windy, so no selection bias is introduced). Other rows are masked out."""
    nodes = nodes or NODES_DEFAULT
    X = df[nodes].to_numpy(dtype=float)
    if standardize:
        X = (X - X.mean(0)) / X.std(0)
    if regime_mask is None:
        dfm = pp.DataFrame(X, var_names=nodes)
    else:
        mask = np.repeat((~np.asarray(regime_mask, dtype=bool))[:, None], X.shape[1], axis=1)   # True = excluded
        dfm = pp.DataFrame(X, var_names=nodes, mask=mask)
    pc = PCMCI(dataframe=dfm, cond_ind_test=ParCorr(significance="analytic", mask_type="y" if regime_mask is not None else None), verbosity=0)
    res = pc.run_pcmciplus(tau_min=0, tau_max=tau_max, pc_alpha=alpha,
                           link_assumptions=link_assumptions(nodes, tau_max, use_priors))
    return res, nodes


def edges_from_result(res, nodes, alpha=0.01):
    """Return a set of (source, target, lag, mark) for significant links. mark in {'-->','o-o','<--','x-x'}."""
    g, p, v = res["graph"], res["p_matrix"], res["val_matrix"]
    out = {}
    n = len(nodes)
    for i in range(n):
        for j in range(n):
            for tau in range(g.shape[2]):
                m = g[i, j, tau]
                if m == "":
                    continue
                if tau == 0 and i > j:
                    continue                      # contemporaneous links appear twice; keep i<j
                out[(nodes[i], nodes[j], tau)] = (m, float(v[i, j, tau]), float(p[i, j, tau]))
    return out


def orient_with_priors(edges: dict) -> dict:
    """Apply physical orientation priors to PCMCI+ output. Returns {(source, target, lag): value} for directed links.

    Contemporaneous links PCMCI+ leaves unoriented ('o-o') or orients against physics are fixed by rules:
    exogenous variables (wind, ambient) are always the source; sinks (bearing, gen_rpm) are always the target.
    A link into an exogenous variable from another variable is reported as a violation, not drawn.
    """
    directed, violations = {}, []
    for (s, t, lag), (mark, val, p) in edges.items():
        if lag > 0:
            if mark == "-->":
                directed[(s, t, lag)] = val
            continue
        a, b = s, t
        if mark == "<--":
            a, b = t, s
        if b in EXOGENOUS and a != b:
            if a in EXOGENOUS:
                continue                               # association between two exogenous variables, not causal
            violations.append((a, b, 0)); continue
        if a in SINKS and b not in SINKS:
            a, b = b, a
        if mark in ("-->", "<--", "o-o", "o->", "<-o"):
            if a in EXOGENOUS or b in SINKS or mark in ("-->", "<--"):
                directed[(a, b, 0)] = val
    directed["_violations"] = violations
    return directed
