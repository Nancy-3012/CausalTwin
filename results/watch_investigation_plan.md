# Does passive observation separate a healthy from a degraded cooler? Plan (written 2 Dec 2026, before the investigation run)

Question: when the engine cannot decide because the hidden cooler capacity is uncertain, does a few hours of NATURAL operation (no derate, no cost) produce data
that narrows the capacity interval and so lets the engine decide?

Design: development seeds 21 to 28 (not used in the pre-registered evaluation, which used 1000 to 1039; fresh seeds 2000 to 2039 are reserved for any later evaluation).
Scenarios S2, S4, S7. Ambiguous moments: the engine without TEST returns ABSTAIN with reason "effect bounds straddle the target" (a derate would work under the central estimate but the capacity
interval is too wide to be sure). For each, take the real observed data for the next W = 1, 2, 4 and 6 hours (no intervention) and measure:
(a) predictive information gain (bits) between the low and high ends of the capacity interval, from one-step-ahead prediction differences on the observed states;
(b) capacity interval width before and after;
(c) the engine's decision after watching (ACT / CLEAR / ABSTAIN) and, for ACT, the oracle outcome.

Decision rule, fixed now: implement a WATCH diagnostic only if, at W = 2 h, at least 30 percent of ambiguous moments show information gain of at least 0.10 bits (the declared epsilon) AND the median interval width falls by at least 50 percent in those moments. Otherwise TEST moves to future work and the product is ACT / ABSTAIN with effect bounds.
Any WATCH implementation is then pre-registered and evaluated on seeds 2000 to 2039 before it is claimed.
