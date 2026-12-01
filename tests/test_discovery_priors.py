from cgt.discovery import link_assumptions, orient_with_priors, NODES_DEFAULT


def test_priors_forbid_edges_into_exogenous_and_out_of_sinks():
    la = link_assumptions(NODES_DEFAULT, tau_max=2, use_priors=True)
    idx = {n: i for i, n in enumerate(NODES_DEFAULT)}
    wind, power, bearing, oil = idx["wind"], idx["power"], idx["bearing"], idx["oil"]
    assert all(src == wind for (src, lag) in la[wind])             # wind has only its own past as parent
    assert (power, -1) not in la[wind] and (oil, 0) not in la[wind]
    assert all(src != bearing for j in la for (src, lag) in la[j])  # bearing is never a parent
    assert (wind, 0) in la[power]                                  # wind may cause power
    assert la[idx["ambient"]].keys() == {(idx["ambient"], -l) for l in (1, 2)}


def test_orientation_fixes_unoriented_and_reversed_links():
    edges = {("wind", "power", 0): ("o-o", 0.4, 0.0),
             ("oil", "bearing", 0): ("<--", 0.4, 0.0),       # PCMCI+ oriented against physics
             ("power", "oil", 1): ("-->", 0.09, 1e-9),
             ("ambient", "wind", 0): ("o-o", 0.1, 1e-3),      # exogenous pair: association, not causal
             ("oil", "wind", 0): ("-->", 0.1, 1e-3)}          # into an exogenous variable: violation
    d = orient_with_priors(edges)
    assert ("wind", "power", 0) in d and ("power", "wind", 0) not in d
    assert ("oil", "bearing", 0) in d and ("bearing", "oil", 0) not in d
    assert ("power", "oil", 1) in d
    assert not any(k[0] in ("ambient",) and k[1] == "wind" for k in d if k != "_violations")
    assert ("oil", "wind", 0) in d["_violations"]
