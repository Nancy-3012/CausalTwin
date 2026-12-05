(function () {
  "use strict";
  var D = window.DEMO, NS = "http://www.w3.org/2000/svg";
  var GRID = D.derate_grid, POL = D.policy;
  var KIND = {
    live: "Your situation", act_success: "A cut that works", act_wasted: "A cut that does not help", abstain: "Too uncertain to act", clear: "No action needed"
  };
  var st = { mi: 0, di: 0, model: "causal", verify: false, anim: null, first: true };
  var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var $ = function (id) { return document.getElementById(id); };
  var pct = function (x, d) { return (x * 100).toFixed(d == null ? 0 : d) + "%"; };
  function el(tag, attrs, parent, text) {
    var e = document.createElementNS(NS, tag);
    for (var k in attrs) e.setAttribute(k, attrs[k]);
    if (text != null) e.textContent = text;
    if (parent) parent.appendChild(e); return e;
  }
  function h(tag, attrs, html) { var e = document.createElement(tag); for (var k in (attrs || {})) e.setAttribute(k, attrs[k]); if (html != null) e.innerHTML = html; return e; }
  var M = function () { return D.moments[st.mi]; };
  var dval = function () { return GRID[st.di]; };
  var key = function (d) { var s = String(d); return s.indexOf(".") < 0 ? s + ".0" : s; };
  function cand(m, d) { return m.receipt.candidates.filter(function (c) { return Math.abs(c.derate - d) < 1e-9; })[0]; }

  /* ---------- moment tabs ---------- */
  function buildTabs() {
    var box = $("moments"); box.innerHTML = "";
    D.moments.forEach(function (m, i) {
      var b = h("button", { type: "button", role: "tab", "data-d": m.decision, "aria-selected": i === st.mi ? "true" : "false" });
      b.innerHTML = '<span class="dot"></span>' + KIND[m.kind];
      b.addEventListener("click", function () { selectMoment(i); });
      box.appendChild(b);
    });
  }
  function selectMoment(i) {
    st.mi = i; st.verify = false; $("verify").setAttribute("aria-pressed", "false"); $("verify").textContent = "Check against the simulator"; $("verify-out").textContent = "";
    Array.prototype.forEach.call($("moments").children, function (b, k) { b.setAttribute("aria-selected", k === i ? "true" : "false"); });
    var m = M(), rec = m.receipt.derate;
    st.di = (m.decision === "ACT" && rec != null) ? GRID.indexOf(rec) : 0;
    $("derate").value = st.di;
    $("badge").textContent = m.kind === "live" ? (m.scenario === "LIVE_data" ? "Your data, no ground truth" : "Simulated situation you built") : "Simulated data, scenario " + m.scenario.split("_")[0];
    $("verify").hidden = !m.truth; $("editlive").hidden = m.kind !== "live";
    buildMarks(); render(true); renderReceipt();
  }

  /* ---------- slider marks ---------- */
  function buildMarks() {
    var box = $("marks"); box.innerHTML = "";
    var m = M(), n = GRID.length - 1;
    for (var i = 0; i <= n; i += 2) {
      var s = h("span", {}, pct(GRID[i])); s.style.left = (i / n * 100) + "%"; box.appendChild(s);
    }
    if (m.decision === "ACT" && m.receipt.derate != null) {
      var r = h("span", { class: "rec" }, "twin: " + pct(m.receipt.derate, m.receipt.derate * 1000 % 10 ? 1 : 0)); r.style.left = (GRID.indexOf(m.receipt.derate) / n * 100) + "%"; r.style.top = "1.15rem"; box.appendChild(r);
    }
    var c = m.correlation.recommended_derate;
    var cr = h("span", { class: "cor" }, "correlation model: " + pct(c, 0)); cr.style.left = (GRID.indexOf(c) / n * 100) + "%"; cr.style.top = (m.decision === "ACT" ? "2.25rem" : "1.15rem"); box.appendChild(cr);
    Array.prototype.forEach.call(box.children, function (x) { if (x.style.left === "0%") x.style.transform = "translateX(0)"; });
    box.parentNode.style.paddingBottom = "3.3rem";
  }

  /* ---------- chart ---------- */
  var W = 960, H = 440, L = 56, R = 24, T = 18, B = 46;
  function scales(m) {
    var allY = m.past.oil.slice(); allY.push(m.limit_c + 2);
    GRID.forEach(function (d) { var p = m.pred[key(d)]; allY = allY.concat(p[0], p[2]); });
    var ymin = Math.floor(Math.min.apply(null, allY) - 2), ymax = Math.ceil(Math.max.apply(null, allY) + 1);
    if (st.verify) { allY = allY.concat(m.truth[key(0)], m.truth[key(dval())]); ymax = Math.max(ymax, Math.ceil(Math.max.apply(null, allY) + 1)); }
    var x = function (hr) { return L + (hr + 24) / 30 * (W - L - R); };
    var y = function (v) { return T + (ymax - v) / (ymax - ymin) * (H - T - B); };
    return { x: x, y: y, ymin: ymin, ymax: ymax };
  }
  function path(xs, ys, S, close) {
    var p = xs.map(function (v, i) { return (i ? "L" : "M") + S.x(v).toFixed(1) + " " + S.y(ys[i]).toFixed(1); }).join("");
    return p;
  }
  function band(xs, lo, hi, S) {
    var up = xs.map(function (v, i) { return (i ? "L" : "M") + S.x(v).toFixed(1) + " " + S.y(hi[i]).toFixed(1); }).join("");
    var dn = xs.slice().reverse().map(function (v, i) { var j = xs.length - 1 - i; return "L" + S.x(v).toFixed(1) + " " + S.y(lo[j]).toFixed(1); }).join("");
    return up + dn + "Z";
  }
  var cur = null;   // currently displayed band arrays (for tweening)
  function render(initial) {
    var m = M(), svg = $("chart"), d = dval(), S = scales(m);
    var target = m.pred[key(d)];
    var oilNow = m.past.oil[m.past.oil.length - 1];
    var fx = [0].concat(m.future_hours);
    function frame(p) {   // p: {lo, med, hi}
      svg.innerHTML = "";
      var defs = el("defs", {}, svg), cp = el("clipPath", { id: "fc" }, defs), cr = el("rect", { x: S.x(0), y: 0, width: initial && !reduce ? 0 : W, height: H }, cp);
      el("rect", { x: L, y: T, width: W - L - R, height: S.y(m.limit_c) - T, fill: "#F3E2BF", opacity: ".55" }, svg);
      for (var v = Math.ceil(S.ymin / 2) * 2; v <= S.ymax; v += 2) {
        el("line", { x1: L, x2: W - R, y1: S.y(v), y2: S.y(v), stroke: "#C3D0CE", "stroke-width": v % 4 === 0 ? 1 : .5 }, svg);
        if (v % 4 === 0) el("text", { x: L - 8, y: S.y(v) + 4, "text-anchor": "end" }, svg, v + "°");
      }
      [-24, -18, -12, -6, 0, 6].forEach(function (hr) { el("text", { x: S.x(hr), y: H - 22, "text-anchor": "middle" }, svg, hr === 0 ? "now" : (hr > 0 ? "+" + hr + " h" : "−" + (-hr) + " h")); });
      el("line", { x1: S.x(0), x2: S.x(0), y1: T, y2: H - B, stroke: "#0F2236", "stroke-width": 1, "stroke-dasharray": "2 3" }, svg);
      // power context strip
      var pw = m.past.power, base = H - B, hh = 54;
      var pp = "M" + S.x(m.past.hours[0]) + " " + base + m.past.hours.map(function (hr, i) { return "L" + S.x(hr).toFixed(1) + " " + (base - pw[i] * hh).toFixed(1); }).join("") + "L" + S.x(0) + " " + base + "Z";
      el("path", { d: pp, fill: "#1F8A83", opacity: ".16" }, svg);
      el("text", { x: L + 6, y: base - 6, "font-size": 12 }, svg, "power, share of rated");
      // limit
      el("line", { x1: L, x2: W - R, y1: S.y(m.limit_c), y2: S.y(m.limit_c), stroke: "#C77D0A", "stroke-width": 2, "stroke-dasharray": "7 5" }, svg);
      el("text", { x: L + 6, y: S.y(m.limit_c) - 7, class: "limit-label" }, svg, m.limit_c + " °C limit (assumed)");
      // observed oil
      el("path", { d: path(m.past.hours, m.past.oil, S), fill: "none", stroke: "#0F2236", "stroke-width": 2, "stroke-linejoin": "round" }, svg);
      el("circle", { cx: S.x(0), cy: S.y(oilNow), r: 4.5, fill: "#0F2236" }, svg);
      var g = el("g", { "clip-path": "url(#fc)" }, svg);
      if (st.model === "causal") {
        var base0 = m.pred[key(0)][1];
        if (d !== 0) el("path", { d: path(fx, [oilNow].concat(base0), S), fill: "none", stroke: "#566677", "stroke-width": 1.5, "stroke-dasharray": "5 4" }, g);
        el("path", { d: band(fx, [oilNow].concat(p.lo), [oilNow].concat(p.hi), S), fill: "#1F8A83", opacity: ".24" }, g);
        el("path", { d: path(fx, [oilNow].concat(p.med), S), fill: "none", stroke: "#1F8A83", "stroke-width": 3, "stroke-linecap": "round" }, g);
      } else {
        var pk = m.correlation.peak_pred_by_derate[key(d)], pk0 = m.correlation.peak_pred_by_derate[key(0)];
        el("line", { x1: S.x(0), x2: S.x(6), y1: S.y(pk), y2: S.y(pk), stroke: "#8A5300", "stroke-width": 3 }, g);
        el("text", { x: S.x(0.2), y: S.y(pk) + (pk > m.limit_c - 2.5 ? 18 : -9), fill: "#8A5300", style: "fill:#8A5300;font-weight:600" }, g, "Correlation model: peak " + pk.toFixed(1) + " °C");
        if (Math.abs(pk - pk0) > 0.01) el("line", { x1: S.x(0), x2: S.x(6), y1: S.y(pk0), y2: S.y(pk0), stroke: "#566677", "stroke-width": 1.3, "stroke-dasharray": "5 4" }, g);
      }
      if (st.verify) {
        var t0 = m.truth[key(0)], td = m.truth[key(d)];
        el("path", { d: path(fx, [oilNow].concat(t0), S), fill: "none", stroke: "#C77D0A", "stroke-width": 2.2 }, svg);
        if (d !== 0) el("path", { d: path(fx, [oilNow].concat(td), S), fill: "none", stroke: "#0F2236", "stroke-width": 2.4, "stroke-dasharray": "2 4", "stroke-linecap": "round" }, svg);
        el("text", { x: S.x(6) - 4, y: S.y(t0[t0.length - 1]) - 8, "text-anchor": "end", style: "fill:#8A5300;font-weight:600" }, svg, "simulator: no cut");
        if (d !== 0) el("text", { x: S.x(6) - 4, y: S.y(td[td.length - 1]) + 17, "text-anchor": "end", style: "fill:#0F2236;font-weight:600" }, svg, "simulator: " + pct(d) + " cut");
      }
      if (initial && !reduce) return cr;
      return cr;
    }
    // tween
    if (st.anim) cancelAnimationFrame(st.anim);
    var from = cur || { lo: target[0], med: target[1], hi: target[2] }, to = { lo: target[0], med: target[1], hi: target[2] };
    var t0 = performance.now(), dur = initial ? 0 : (reduce ? 0 : 220);
    function tick(now) {
      var k = dur ? Math.max(0, Math.min(1, (now - t0) / dur)) : 1, e = k < 1 ? 1 - Math.pow(1 - k, 3) : 1;
      var mix = function (a, b) { return a.map(function (v, i) { return v + (b[i] - v) * e; }); };
      var p = { lo: mix(from.lo, to.lo), med: mix(from.med, to.med), hi: mix(from.hi, to.hi) };
      frame(p);
      if (k < 1) st.anim = requestAnimationFrame(tick); else cur = to;
    }
    if (initial && !reduce) {
      cur = to; frame(to); var rect = $("chart").querySelector("clipPath rect"), t1 = performance.now();
      (function reveal(now) { var k = Math.max(0, Math.min(1, (now - t1) / 1100)), e = 1 - Math.pow(1 - k, 3); var r = $("chart").querySelector("clipPath rect"); if (r) r.setAttribute("width", (W * e).toFixed(1)); if (k < 1) requestAnimationFrame(reveal); else { frame(to); var r2 = $("chart").querySelector("clipPath rect"); if (r2) r2.setAttribute("width", W); if (st.first) { st.first = false; } } })(t1);
    } else { st.anim = requestAnimationFrame(tick); }
    $("chart-desc").textContent = "Observed oil temperature for the last 24 hours, then the forecast for the next 6 hours with a power cut of " + pct(d) + ". The limit is " + m.limit_c + " degrees.";
    renderControl(); renderVerdict();
  }
  function renderControl() {
    var m = M(), d = dval();
    $("derate-out").textContent = pct(d, d * 1000 % 10 ? 1 : 0); $("derate").setAttribute("aria-valuetext", $("derate-out").textContent + " power cut");
    var hint;
    if (st.model === "corr") {
      var a = m.correlation.peak_pred_by_derate[key(0)], b = m.correlation.peak_pred_by_derate[key(d)];
      hint = "Learns from past data only. Predicted peak " + b.toFixed(1) + " °C at this cut vs " + a.toFixed(1) + " °C with none. Recommends " + pct(m.correlation.recommended_derate) + ".";
    } else if (m.decision === "ACT") hint = "Drag to try other cuts. The twin picks the smallest safe one.";
    else if (m.decision === "ABSTAIN") hint = "Drag to try cuts. None passes the safety test, so it recommends none.";
    else hint = "Oil stays under the limit. Drag to see what a cut changes.";
    $("derate-hint").textContent = hint;
  }

  /* ---------- verdict panel ---------- */
  function renderVerdict() {
    var m = M(), r = m.receipt, d = dval(), c = cand(m, d), c0 = cand(m, 0), box = $("verdict");
    box.className = "verdict " + (m.decision === "ABSTAIN" ? "abstain" : m.decision === "CLEAR" ? "clear" : "");
    var meets = c.p_central <= POL.target_alarm_prob && c.robust_share >= POL.min_robust_share;
    var html = "";
    if (m.decision === "ACT") {
      html += '<p class="v-state">Recommendation</p><p class="v-head">Cut power by ' + pct(r.derate, r.derate * 1000 % 10 ? 1 : 0) + '.</p>';
    } else if (m.decision === "ABSTAIN") {
      html += '<p class="v-state">No recommendation</p><p class="v-head">The twin will not suggest a cut. Schedule an inspection.</p>';
    } else {
      html += '<p class="v-state">No action needed</p><p class="v-head">Alarm risk is already within target.</p>';
    }
    html += '<ul class="v-facts">' +
      '<li><span>Alarm risk with no cut</span><b>' + pct(c0.p_central) + ' (worst case ' + pct(c0.p_worst) + ')</b></li>' +
      (d === 0 ? '<li><span>Drag the slider to try a cut</span><b></b></li>' :
      '<li><span>Alarm risk at a ' + pct(d, d * 1000 % 10 ? 1 : 0) + ' cut</span><b>' + pct(c.p_central) + ' (worst case ' + pct(c.p_worst) + ')</b></li>' +
      '<li><span>Explanations that agree</span><b>' + pct(c.robust_share) + '</b></li>' +
      '<li><span>Energy given up</span><b>' + pct(c.energy_cost, 1) + '</b></li>' +
      '<li><span>Meets the ' + pct(POL.target_alarm_prob) + ' target with enough agreement</span><b>' + (meets ? "yes" : "no") + '</b></li>') + '</ul>';
    var why;
    if (m.decision === "ABSTAIN") {
      why = r.why.indexOf("cannot reach") >= 0 || r.why.indexOf("even the central") >= 0
        ? "Even the largest allowed cut leaves the risk too high."
        : "The data cannot tell a worn cooler from a healthy one, so any cut is a guess.";
    } else if (m.decision === "ACT") why = "Smallest cut that reaches the target in at least " + pct(POL.min_robust_share) + " of plausible explanations.";
    else why = "Cutting would only waste energy." + (c0.p_worst > POL.target_alarm_prob ? " Worst case is above target, so keep watching." : "");
    html += '<p class="v-why">' + why + '</p>';
    html += '<ul class="v-checks">' + r.safety_checks.map(function (s) { return '<li class="' + (s.passed ? "" : "fail") + '">' + s.check.replace(/predicted peak stays below limit with the target probability in every plausible hypothesis share/, "forecast stays under the limit with the target probability") + '</li>'; }).join("") + '</ul>';
    box.innerHTML = html;
  }

  /* ---------- evidence receipt ---------- */
  function renderReceipt() {
    var m = M(), r = m.receipt, body = $("receipt-body"); body.innerHTML = "";
    var wrap = h("div", { class: "rcols" });
    var rows = r.candidates.filter(function (c, i) { return i % 2 === 0; }).map(function (c) {
      var cls = (m.decision === "ACT" && Math.abs(c.derate - r.derate) < 1e-9) ? "pick" : (Math.abs(c.derate - m.correlation.recommended_derate) < 1e-9 && m.correlation.recommended_derate > 0 ? "corr" : "");
      return '<tr class="' + cls + '"><td>' + pct(c.derate) + '</td><td>' + pct(c.p_central) + '</td><td>' + pct(c.p_worst) + '</td><td>' + pct(c.robust_share) + '</td><td>' + pct(c.energy_cost, 1) + '</td></tr>';
    }).join("");
    var left = h("div", { class: "tablewrap" }, '<table><caption class="sr">Candidate power cuts</caption><thead><tr><th>Power cut</th><th>Alarm risk</th><th>Worst plausible case</th><th>Explanations that agree</th><th>Energy given up</th></tr></thead><tbody>' + rows + '</tbody></table>');
    var cap = r.capacity, right = h("div");
    var comp = (r.competing_explanations || []).length ? '<h3>Competing explanations</h3><ul>' + r.competing_explanations.map(function (c) { return '<li>' + c.hypothesis + ' (cooler capacity about ' + c.capacity + ' °C)</li>'; }).join("") + '</ul>' : "";
    right.innerHTML = '<h3>What the twin inferred</h3><ul><li>Hidden cooler capacity: about ' + cap.estimate + ' °C of cooling, plausibly between ' + cap.plausible_low + ' and ' + cap.plausible_high + ' °C. A wide range means the cooler cannot be pinned down from the data.</li>' +
      '<li>Estimated from the last 3 days of oil temperature, power and ambient temperature only. The simulator\'s true values are never used for the decision.</li></ul>' + comp +
      '<h3 style="margin-top:1.2rem">How to read the table</h3><ul><li>Alarm risk: chance the oil crosses ' + m.limit_c + ' °C within 6 hours.</li><li>Teal row: the twin\'s choice. Amber row: the correlation model\'s choice, when it picks a cut.</li></ul>';
    wrap.appendChild(left); wrap.appendChild(right); body.appendChild(wrap);
  }

  /* ---------- scoreboard ---------- */
  var NAMES = { m1: "Correlation model", m2: "Causal, always acts", m3: "The twin (causal + gate)" };
  var DESC = { m1: "Copies past patterns. The usual approach.", m2: "Knows what a cut does, but cuts whenever it can.", m3: "Knows what a cut does, and acts only when its explanations agree." };
  function bar(svgW, rows, max, unit, ref) {
    var rh = 30, w = svgW, hgt = rows.length * rh + 2, s = el("svg", { viewBox: "0 0 " + w + " " + hgt, role: "img", "aria-label": "Bar chart" });
    var X = function (v) { return 4 + v / max * (w - 70); };
    rows.forEach(function (r, i) {
      var y = i * rh + 4;
      el("rect", { x: 4, y: y, width: Math.max(1, X(r.v) - 4), height: 20, fill: r.color, rx: 2 }, s);
      if (r.ci) { el("line", { x1: X(r.ci[0]), x2: X(r.ci[1]), y1: y + 10, y2: y + 10, stroke: "#0F2236", "stroke-width": 1.6 }, s); el("line", { x1: X(r.ci[0]), x2: X(r.ci[0]), y1: y + 4, y2: y + 16, stroke: "#0F2236" }, s); el("line", { x1: X(r.ci[1]), x2: X(r.ci[1]), y1: y + 4, y2: y + 16, stroke: "#0F2236" }, s); }
      el("text", { x: X(r.ci ? r.ci[1] : r.v) + 8, y: y + 15, style: "font-size:15px;font-weight:700;fill:#0F2236" }, s, r.v.toFixed(1) + unit);
    });
    return s;
  }
  function renderScore(which) {
    var E = which === "v2" ? D.evaluation_v2 : which === "rep" ? D.evaluation_rep : D.evaluation_v1, body = $("score-body"); body.innerHTML = "";
    var NOTE = { v1: "Pre-registered: thresholds, methods and hypotheses were committed before the runs. Seeds 1000 to 1039.", rep: "The same engine on fresh seeds 2000 to 2039. Chosen after seeing the alternative fit below, so exploratory, not pre-registered. It reproduces Evaluation 1 closely.", v2: "Pre-registered. A second model fit (trained on 6-hour forecast errors) predicts real turbine temperatures better, yet made the decisions worse here: it abstains twice as often and cuts power wrongly in healthy-cooler runs. The product does not use it." };
    var Em = E.methods, saveE = Math.round((1 - Em.m3.energy_lost.value / Em.m2.energy_lost.value) * 100), okTwin = Math.round((1 - Em.m3.overheating_remaining.value) * 100), okNone = Math.round((1 - E.reference_no_action_alarm_rate[0]) * 100);
    $("score-sub").innerHTML = '<span class="howto" style="display:block"><b>How to read this section</b><br>' +
      'A <b>moment</b> is one situation where the gearbox oil is close to its limit. We replayed ' + E.n_moments.toLocaleString("en-US") + ' of them (' + E.n_runs + ' simulated runs) in a simulator, where we know what really happens. In each moment a method can cut power or leave things alone.' +
      '<span class="keyline"><span><b>' + okTwin + '%</b> of moments stay under the limit with the twin (' + okNone + '% with no action).</span><span><b>' + saveE + '% less</b> electricity lost than a method that always cuts power.</span></span>' +
      '<span style="display:block;margin-top:.6rem">Its cuts are not individually more effective (' + Math.round(Em.m3.ineffective_rate.value * 100) + '% barely help, against ' + Math.round(Em.m2.ineffective_rate.value * 100) + '%). The gain is in choosing when to act. ' + NOTE[which] + '</span></span>';
    var grid = h("div", { class: "scoregrid" });
    var a = h("div"); a.appendChild(h("h3", {}, "How often the oil still goes over the limit (lower is better)"));
    var rowsA = [{ v: E.reference_no_action_alarm_rate[0] * 100, ci: E.reference_no_action_alarm_rate[1].map(function (x) { return x * 100; }), color: "#9AA7B2" }];
    ["m1", "m2", "m3"].forEach(function (k) { var o = E.methods[k].overheating_remaining; rowsA.push({ v: o.value * 100, ci: o.ci95.map(function (x) { return x * 100; }), color: k === "m3" ? "#1F8A83" : k === "m2" ? "#6FB5AF" : "#C9D2D8" }); });
    var labelsA = ["No action", NAMES.m1, NAMES.m2, NAMES.m3];
    var wrapA = h("div", { class: "bars" });
    rowsA.forEach(function (r, i) { wrapA.appendChild(h("div", { class: "lbl" }, labelsA[i])); var d = h("div"); d.appendChild(bar(300, [r], 30, "%")); wrapA.appendChild(d); });
    a.appendChild(wrapA); a.appendChild(h("p", { class: "note barnote" }, "Read a bar as: out of 100 moments, how many end with oil over the limit. The thin line is the 95% interval: the range the true value probably lies in."));
    var b = h("div"); b.appendChild(h("h3", {}, "How much electricity is lost by cutting power (lower is better)"));
    var wrapB = h("div", { class: "bars" });
    ["m1", "m2", "m3"].forEach(function (k) { var o = E.methods[k].energy_lost; wrapB.appendChild(h("div", { class: "lbl" }, NAMES[k])); var d = h("div"); d.appendChild(bar(300, [{ v: o.value * 100, ci: o.ci95.map(function (x) { return x * 100; }), color: k === "m3" ? "#1F8A83" : k === "m2" ? "#6FB5AF" : "#C9D2D8" }], 4, "%")); wrapB.appendChild(d); });
    b.appendChild(wrapB); b.appendChild(h("p", { class: "note barnote" }, "The twin gives up " + pct(E.methods.m3.energy_lost.value, 1) + " against " + pct(E.methods.m2.energy_lost.value, 1) + " for always cutting: " + Math.round((1 - E.methods.m3.energy_lost.value / E.methods.m2.energy_lost.value) * 100) + "% less.")); grid.appendChild(a); grid.appendChild(b); body.appendChild(grid);
    Array.prototype.forEach.call(grid.querySelectorAll(".bars > div"), function (dv) { var l = dv.previousElementSibling, sv = dv.querySelector("svg"), tx = dv.querySelector("text"); if (l && sv && tx) sv.setAttribute("aria-label", l.textContent + ": " + tx.textContent); });
    var T = '<div class="tablewrap" style="margin-top:2rem;max-width:64rem"><table><thead><tr><th>Method</th><th>Overheating prevented</th><th>Recommends a cut in</th><th>Cuts that barely help</th><th>Says "too uncertain" in</th></tr></thead><tbody>';
    ["m1", "m2", "m3"].forEach(function (k) { var o = E.methods[k]; T += '<tr' + (k === "m3" ? ' class="pick"' : "") + '><td>' + NAMES[k] + '<span class="sd">' + DESC[k] + '</span></td><td>' + pct(o.overheating_avoided.value, 1) + ' of moments</td><td>' + pct(o.action_rate.value) + ' of moments</td><td>' + pct(o.ineffective_rate.value) + ' of its cuts</td><td>' + pct(o.abstain_rate.value) + ' of moments</td></tr>'; });
    T += '</tbody></table></div><ul class="colkey"><li><b>Overheating prevented:</b> the share of all moments where the method stopped an overheating that would have happened without it.</li><li><b>Recommends a cut in:</b> how often it advises cutting power.</li><li><b>Cuts that barely help:</b> of the cuts it recommends, how many lower the 6-hour peak oil temperature by less than 0.3 °C.</li><li><b>Says "too uncertain":</b> how often it recommends nothing because its explanations disagree or the evidence is thin.</li></ul>';
    var PLAIN = { H1: "the gate's cuts are less often ineffective than both other methods", H2: "the gate avoids at least 60% as many alarms as the always-acting model", H3: "adding a test step does not hurt", H4: "in healthy-cooler scenarios the gate rarely cuts (10% of moments or fewer)", H5: "when a cut can prevent an alarm, the gate makes an effective cut at least 40% of the time", H6: "the correlation model does not beat the gate", H7: "the gate gives up at most 60% of the always-acting model's energy", H8: "this fit avoids about as many alarms as Evaluation 1 (within 2 points)" };
    var hy = E.hypotheses_pass, keys = Object.keys(hy), ok = keys.filter(function (k) { return hy[k]; }).length, failed = keys.filter(function (k) { return !hy[k]; }).map(function (k) { return PLAIN[k.split(" ")[0]] || k; });
    T += '<p class="note"><b>We wrote down ' + keys.length + ' predictions before running the test. ' + ok + ' came true.</b>' + (failed.length ? ' The one that did not: ' + failed.join("; ") + '.' : "") + '</p>' +
         '<p class="note">The gate gives up about ' + Math.round((1 - E.methods.m3.energy_lost.value / E.methods.m2.energy_lost.value) * 100) + '% less energy than a twin that always cuts, and leaves slightly more moments overheating (' + pct(E.methods.m3.overheating_remaining.value, 1) + ' against ' + pct(E.methods.m2.overheating_remaining.value, 1) + '). That is the trade: a little less protection for much less lost electricity. The correlation model prevents almost nothing.</p>';
    body.appendChild(h("div", {}, T));
  }
  function buildEvalTabs() {
    var seg = $("evalseg"), list = [["v1", "Evaluation 1"]]; if (D.evaluation_rep) list.push(["rep", "Replication, fresh seeds"]); if (D.evaluation_v2) list.push(["v2", "Alternative model fit"]);
    list.forEach(function (it, i) { var b = h("button", { type: "button", "aria-pressed": i === 0 ? "true" : "false" }, it[1]); b.addEventListener("click", function () { Array.prototype.forEach.call(seg.children, function (x) { x.setAttribute("aria-pressed", "false"); }); b.setAttribute("aria-pressed", "true"); renderScore(it[0]); }); seg.appendChild(b); });
    renderScore(list[0][0]);
  }

  /* ---------- real data ---------- */
  var r1 = function (x) { return (Math.round(x * 10 + 1e-9) / 10).toFixed(1); }; // stored values have 2 decimals; round half up so 2.15 reads 2.2
  function renderReal() {
    var body = $("real-body"); if (!D.r1_real) return; body.innerHTML = "";
    (function () { var tw = [], pe = []; D.r1_real.forEach(function (t) { if (t.near_limit) { tw.push(t.near_limit.rmse_360min); pe.push(t.near_limit.persistence_rmse_360min); } }); if (!tw.length) return;
      var lo = function (v) { return r1(Math.min.apply(null, v)); }, hi = function (v) { return r1(Math.max.apply(null, v)); };
      body.appendChild(h("p", { class: "takeaway" }, "Near the limit, on " + tw.length + " held-out real turbines, the 6 hour forecast is off by " + lo(tw) + " to " + hi(tw) + " °C. Repeating the current temperature is off by " + lo(pe) + " to " + hi(pe) + " °C.")); })();
    function barRows(g, lbl, tw, pe, n, aria) {
      g.appendChild(h("div", { class: "lbl" }, lbl)); var d = h("div"), s = el("svg", { viewBox: "0 0 560 56", role: "img", "aria-label": aria }), X = function (v) { return 4 + v / 7 * 300; };
      el("rect", { x: 4, y: 4, width: X(tw) - 4, height: 19, fill: "#1F8A83", rx: 2 }, s); el("text", { x: X(tw) + 7, y: 18, style: "font-size:14px;font-weight:700;fill:#0F2236" }, s, r1(tw) + " °C twin");
      el("rect", { x: 4, y: 28, width: X(pe) - 4, height: 19, fill: "#B8C3CB", rx: 2 }, s); el("text", { x: X(pe) + 7, y: 42, style: "font-size:14px;fill:#566677" }, s, r1(pe) + " °C if we just repeat the current temperature");
      d.appendChild(s); g.appendChild(d);
    }
    var nearTw = 0, nearPe = 0, sum = h("div", { class: "bars sumbars" });
    [["all", "all hours"], ["near_limit", "oil near the limit"]].forEach(function (p) {
      var T = [], P = []; D.r1_real.forEach(function (t) { if (t[p[0]]) { T.push(t[p[0]].rmse_360min); P.push(t[p[0]].persistence_rmse_360min); } }); if (!T.length) return;
      var m = function (v) { return v.reduce(function (x, y) { return x + y; }, 0) / v.length; };
      barRows(sum, "Average of " + T.length + " turbines<small>" + p[1] + "</small>", m(T), m(P), T.length, "Average forecast error across " + T.length + " turbines, " + p[1]);
      if (p[0] === "near_limit") nearTw = m(T), nearPe = m(P);
    });
    body.appendChild(sum);
    if (nearTw) body.appendChild(h("p", { class: "note" }, "Repeating the current temperature also does better near the limit, but the twin\u2019s error is still about " + Math.round(nearTw / nearPe * 100) + "% of it (" + r1(nearTw) + " against " + r1(nearPe) + " °C on average)."));
    var grid = h("div", { class: "bars" });
    D.r1_real.forEach(function (t) {
      [["all", "all hours"], ["near_limit", "oil near the limit"]].forEach(function (p) {
        var a = t[p[0]]; if (!a) return;
        var lbl = h("div", { class: "lbl" }, "Turbine " + t.held_out_asset + "<small>" + p[1] + ", " + a.windows + " forecasts</small>"); grid.appendChild(lbl);
        var d = h("div");
        var s = el("svg", { viewBox: "0 0 560 56", role: "img", "aria-label": "Forecast error for turbine " + t.held_out_asset + ", " + p[1] });
        var X = function (v) { return 4 + v / 7 * 300; };
        el("rect", { x: 4, y: 4, width: X(a.rmse_360min) - 4, height: 19, fill: "#1F8A83", rx: 2 }, s); el("text", { x: X(a.rmse_360min) + 7, y: 18, style: "font-size:14px;font-weight:700;fill:#0F2236" }, s, r1(a.rmse_360min) + " °C twin");
        el("rect", { x: 4, y: 28, width: X(a.persistence_rmse_360min) - 4, height: 19, fill: "#B8C3CB", rx: 2 }, s); el("text", { x: X(a.persistence_rmse_360min) + 7, y: 42, style: "font-size:14px;fill:#566677" }, s, r1(a.persistence_rmse_360min) + " °C if we just repeat the current temperature");
        d.appendChild(s); grid.appendChild(d);
      });
    });
    var det = h("details", { class: "more" }); det.appendChild(h("summary", {}, "Each turbine on its own")); det.appendChild(grid); body.appendChild(det);
  }

  /* ---------- events ---------- */
  $("derate").addEventListener("input", function (e) { st.di = +e.target.value; if (st.verify) $("verify-out").textContent = verifyText(); render(false); });
  Array.prototype.forEach.call($("modelseg").children, function (b) {
    b.addEventListener("click", function () { st.model = b.getAttribute("data-model"); Array.prototype.forEach.call($("modelseg").children, function (x) { x.setAttribute("aria-pressed", x === b ? "true" : "false"); }); render(false); });
  });
  function verifyText() {
    var m = M(), d = dval(), v = m.verification[key(d)], v0 = m.verification[key(0)];
    if (d === 0) return "With no cut, the simulator's true peak is " + v0.peak_without_c.toFixed(1) + " °C" + (v0.alarm_without ? ": the limit is crossed." : ": the limit is not crossed.");
    var t = "Simulator truth at a " + pct(d, d * 1000 % 10 ? 1 : 0) + " cut: peak " + v.peak_with_c.toFixed(1) + " °C against " + v.peak_without_c.toFixed(1) + " °C with no cut. ";
    t += v.alarm_without && !v.alarm_with ? "The cut avoids an alarm. " : (v.alarm_without && v.alarm_with ? "The limit is still crossed. " : "No alarm either way, so the cut gains nothing. ");
    var c = cand(m, d); return t + "Energy actually given up " + pct(v.energy_lost, 1) + (c ? " (the twin forecast " + pct(c.energy_cost, 1) + " using power paths from similar past days)." : ".");
  }
  $("verify").addEventListener("click", function () {
    st.verify = !st.verify; this.setAttribute("aria-pressed", String(st.verify)); this.textContent = st.verify ? "Hide simulator truth" : "Check against the simulator";
    $("verify-out").textContent = st.verify ? verifyText() : ""; render(false);
  });
  window.addEventListener("resize", function () { });

  (function heroCards() {
    var E = D.evaluation_v1 || D.evaluation_v2, t = $("trio"); if (!t) return;
    var p = function (x) { return Math.round(x * 100) + "%"; };
    var none = E.reference_no_action_alarm_rate[0], g = E.methods.m3, al = E.methods.m2;
    var save = Math.round((1 - g.energy_lost.value / al.energy_lost.value) * 100);
    var safeNone = 1 - none, safeTwin = 1 - g.overheating_remaining.value;
    [["No action", p(safeNone), "of moments stay safe without any action.", ""],
     ["With the twin", p(safeTwin), "of moments stay safe, about " + Math.round(safeTwin * 7) + " in 7. It acts only when its explanations agree, and abstains " + pct(g.abstain_rate.value, 1) + " of the time.", "hl"],
     ["Energy cost", save + "% less", "energy lost than a twin that always cuts power (simulated).", ""]].forEach(function (c) {
      var d = h("div", { class: "tcard " + c[3] }); d.appendChild(h("div", { class: "tl" }, c[0])); d.appendChild(h("div", { class: "tn" }, c[1])); d.appendChild(h("p", { class: "td" }, c[2])); t.appendChild(d);
    });
    $("trio-note").textContent = "Simulated data: " + E.n_runs + " runs, " + E.n_moments.toLocaleString("en-US") + " moments, calibrated on real Wind Farm A.";
  })();

  (function limitsNumber() {
    var E = D.evaluation_v1 || D.evaluation_v2, n = $("ineff"), ef = $("effprev"); if (ef) ef.textContent = Math.round(E.methods.m3.effective_among_preventable.value * 100) + "%"; if (n) n.textContent = Math.round(E.methods.m3.ineffective_rate.value * 10) + " in 10";
  })();

  /* ---------- live analysis (POST /api/analyze runs the real engine) ---------- */
  var PRESETS = [
    { name: "Hot day, power rising, cooler slightly worn", p: { ambient_c: 31, power_pct: 89, cooler_pct: 86, hour: 12, seed: 118, outlook: "rising" } },
    { name: "Hot afternoon, healthy cooler", p: { ambient_c: 33, power_pct: 71, cooler_pct: 96, hour: 12, seed: 105, outlook: "steady" } },
    { name: "Worn cooler, hard to read", p: { ambient_c: 27, power_pct: 75, cooler_pct: 79, hour: 11, seed: 101, outlook: "steady" } },
    { name: "A cut that turns out unneeded", p: { ambient_c: 31, power_pct: 80, cooler_pct: 89, hour: 15, seed: 104, outlook: "steady" } }
  ];
  var FIELDS = { ambient_c: ["f-amb", "o-amb", " °C"], power_pct: ["f-pow", "o-pow", "%"], cooler_pct: ["f-cool", "o-cool", "%"], seed: ["f-seed", "o-seed", ""] };
  function syncOut() { for (var k in FIELDS) $(FIELDS[k][1]).textContent = $(FIELDS[k][0]).value + FIELDS[k][2]; }
  function setForm(p) { for (var k in FIELDS) $(FIELDS[k][0]).value = p[k]; $("f-out").value = p.outlook; $("f-hour").value = p.hour; syncOut(); }
  function readForm() { var p = { mode: "situation", outlook: $("f-out").value, hour: +$("f-hour").value }; for (var k in FIELDS) p[k] = +$(FIELDS[k][0]).value; return p; }
  function status(msg, err) { var n = $("try-status"); n.textContent = msg; n.className = "try-status" + (err ? " err" : ""); }
  function busy(on) { ["go-build", "go-random", "go-data"].forEach(function (id) { $(id).disabled = on; }); }
  function showResult(j) {
    var line = "Analysed in " + j.seconds.toFixed(1) + " s. Oil now " + Math.round(j.oil_now) + " °C, ambient " + Math.round(j.ambient_now) + " °C, power " + Math.round(j.power_now_share * 100) + "% of rated.";
    if (!j.moment) {
      var wasLive = M().kind === "live";
      D.moments = D.moments.filter(function (m) { return m.kind !== "live"; }); buildTabs(); if (wasLive) selectMoment(0);   // never leave an older answer on screen under a refusal
      status(line + " Nothing is drawn in the demo above for this input."); var box = $("try-result"); box.innerHTML = ""; var d = h("div", { class: "try-res" }); d.appendChild(h("h3")).textContent = "No recommendation";
      d.appendChild(h("p")).textContent = j.headline || j.why; box.appendChild(d); return;
    }
    status(line + " The answer is open in the demo above.");
    (function () { var mm = j.moment || {}, n = $("try-status"), dec = mm.decision, cls = dec === "ABSTAIN" ? "abstain" : dec === "CLEAR" ? "clear" : "", txt = dec === "ACT" && mm.receipt ? "Result: cut power by " + pct(mm.receipt.derate, mm.receipt.derate * 1000 % 10 ? 1 : 0) : dec === "ABSTAIN" ? "Result: no recommendation, too uncertain" : "Result: no action needed";
      var sp = document.createElement("span"); sp.className = "res " + cls; sp.textContent = txt; n.insertBefore(sp, n.firstChild); })();
    D.moments = D.moments.filter(function (m) { return m.kind !== "live"; }); D.moments.push(j.moment);
    buildTabs(); selectMoment(D.moments.length - 1);
    var tgt = $("moments") || $("stage"); window.scrollTo({ top: Math.max(0, tgt.getBoundingClientRect().top + window.pageYOffset - 110), behavior: reduce ? "auto" : "smooth" });
  }
  function analyse(payload) {
    status("Analysing..."); $("try-result").innerHTML = ""; busy(true);
    fetch("/api/analyze", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) })
      .then(function (r) { return r.json().then(function (j) { return { ok: r.ok, j: j }; }); })
      .then(function (x) { if (!x.ok || !x.j.ok) status((x.j && x.j.error) || "The analysis failed.", true); else showResult(x.j); })
      .catch(function () { status("Live analysis is not reachable here. The examples above still work. To run it yourself: python scripts/serve.py", true); })
      .then(function () { busy(false); });
  }
  (function initTry() {
    var hrs = ""; for (var i = 0; i < 24; i++) hrs += '<option value="' + i + '">' + (i < 10 ? "0" : "") + i + ":00</option>";
    $("f-hour").innerHTML = hrs; $("d-hour").innerHTML = hrs; $("d-hour").value = 12;
    PRESETS.forEach(function (pr) { var b = h("button", { type: "button" }); b.textContent = pr.name; b.addEventListener("click", function () { setForm(pr.p); var p = readForm(); analyse(p); }); $("presets").appendChild(b); });
    setForm(PRESETS[0].p);
    ["f-amb", "f-pow", "f-cool", "f-seed"].forEach(function (id) { $(id).addEventListener("input", syncOut); });
    $("go-build").addEventListener("click", function () { analyse(readForm()); });
    $("go-random").addEventListener("click", function () { $("f-seed").value = Math.floor(Math.random() * 1000); syncOut(); analyse(readForm()); });
    Array.prototype.forEach.call($("tryseg").children, function (b) {
      b.addEventListener("click", function () {
        var t = b.getAttribute("data-t"); Array.prototype.forEach.call($("tryseg").children, function (x) { x.setAttribute("aria-pressed", x === b ? "true" : "false"); });
        $("try-build").hidden = t !== "build"; $("try-data").hidden = t !== "data";
      });
    });
    function trim(t) { var L = t.replace(/\r/g, "").trim().split("\n"); return L.length > 700 ? [L[0]].concat(L.slice(-650)).join("\n") : L.join("\n"); }
    $("load-sample").addEventListener("click", function () {
      fetch("data/sample_input.csv").then(function (r) { return r.text(); }).then(function (t) { $("csv").value = t; status("Sample loaded: 433 rows of simulated readings. Press Analyse my data."); })
        .catch(function () { status("Could not load the sample file.", true); });
    });
    $("csv-file").addEventListener("change", function (e) {
      var f = e.target.files[0]; if (!f) return;
      if (f.size > 5e6) { status("That file is too large. Use the last 3 days only.", true); return; }
      var fr = new FileReader(); fr.onload = function () { $("csv").value = trim(String(fr.result)); status("File loaded: " + f.name + ". Press Analyse my data."); }; fr.readAsText(f);
    });
    $("go-data").addEventListener("click", function () { analyse({ mode: "data", csv: trim($("csv").value), hour: +$("d-hour").value }); });
  })();

  /* ---------- causal graph panel (precomputed by scripts/graph_stability.py; SIMULATED) ---------- */
  (function causalGraph() {
    var G = window.GRAPH, svg = $("graph-svg"); if (!G || !svg) return;
    var NAMES = { wind: "Wind", ambient: "Ambient", power: "Power", oil: "Oil temp", bearing: "Bearing temp", gen_rpm: "Generator speed", derate: "Power cut", cooler: "Cooler capacity" };
    var POS = { derate: [80, 44], wind: [80, 176], ambient: [80, 318], power: [320, 96], cooler: [320, 412], oil: [560, 270], gen_rpm: [680, 44], bearing: [680, 412] };
    var SUB = { derate: "set by the operator", cooler: "never observed", oil: "what must stay cool", wind: "weather", ambient: "weather" };
    var SCN = { S7_competing_causes: "Worn cooler", S5_hot_summer: "Healthy cooler" }, RGN = { ALL: "All weather", MILD: "Mild (under 26 °C)", HOT_WINDY: "Hot and windy" };
    var sel = { sc: Object.keys(G.scenarios)[0], rg: "ALL" }, W = 116, H = 46;
    var TRUE = {}; G.true_observed_links.forEach(function (l) { TRUE[l.join("|")] = 1; });
    var lagTxt = function (l) { return l ? "+" + (l * 10) + " min" : "same time"; };
    function seg(boxId, items, key) {
      var box = $(boxId); box.innerHTML = "";
      items.forEach(function (it) {
        var b = h("button", { type: "button", "aria-pressed": String(sel[key] === it[0]) }); b.textContent = it[1];
        b.addEventListener("click", function () { sel[key] = it[0]; draw(); }); box.appendChild(b);
      });
    }
    function edgePath(a, b, bend) {
      var x1 = POS[a][0], y1 = POS[a][1], x2 = POS[b][0], y2 = POS[b][1], dx = x2 - x1, dy = y2 - y1, len = Math.sqrt(dx * dx + dy * dy) || 1;
      var ux = dx / len, uy = dy / len, sx = x1 + ux * (W / 2 + 2) * (Math.abs(ux) > Math.abs(uy) * 0.6 ? 1 : 0.35), sy = y1 + uy * (H / 2 + 2) * (Math.abs(uy) >= Math.abs(ux) * 0.6 ? 1 : 0.4);
      var ex = x2 - ux * (W / 2 + 6) * (Math.abs(ux) > Math.abs(uy) * 0.6 ? 1 : 0.35), ey = y2 - uy * (H / 2 + 6) * (Math.abs(uy) >= Math.abs(ux) * 0.6 ? 1 : 0.4);
      var mx = (sx + ex) / 2 - uy * bend, my = (sy + ey) / 2 + ux * bend;
      return { d: "M" + sx + "," + sy + " Q" + mx + "," + my + " " + ex + "," + ey, lx: 0.25 * sx + 0.5 * mx + 0.25 * ex, ly: 0.25 * sy + 0.5 * my + 0.25 * ey };
    }
    function draw() {
      seg("gseg-sc", Object.keys(G.scenarios).map(function (k) { return [k, SCN[k] || k]; }), "sc");
      seg("gseg-rg", ["ALL", "MILD", "HOT_WINDY"].map(function (k) { return [k, RGN[k]]; }), "rg");
      var R = G.scenarios[sel.sc].regimes[sel.rg]; svg.innerHTML = "";
      svg.appendChild(el("title", { id: "graph-title" }, null, "Causal graph: " + SCN[sel.sc] + ", " + RGN[sel.rg]));
      svg.appendChild(el("desc", { id: "graph-desc" }, null, "Links are listed on the page linked below the picture, See every link, visualised."));
      var defs = el("defs", {}, svg);
      [["t", "#145F5A"], ["a", "#C77D0A"], ["g", "#8794A0"]].forEach(function (m) { var mk = el("marker", { id: "ah-" + m[0], viewBox: "0 0 10 10", refX: 9, refY: 5, markerWidth: 11, markerHeight: 11, markerUnits: "userSpaceOnUse", orient: "auto-start-reverse" }, defs); el("path", { d: "M0,0 L10,5 L0,10 z", fill: m[1] }, mk); });
      var pairCount = {}, labels = [];
      function addEdge(a, b, o) {
        var k = a + b, n = pairCount[k] = (pairCount[k] || 0) + 1, bend = (n - 1) * 38 * (n % 2 ? 1 : -1) + (o.bend || 0);
        var P = edgePath(a, b, bend), path = el("path", { d: P.d, class: "gedge", stroke: o.color, "stroke-width": o.w, "stroke-dasharray": o.dash || "none", "marker-end": "url(#ah-" + o.mk + ")", opacity: o.op || 1 }, svg);
        if (o.key) path.setAttribute("data-k", o.key);
        if (o.label) labels.push([P.lx, P.ly - 3, o.label]);
      }
      // by-design links (known mechanics, not discovered)
      addEdge("derate", "power", { color: "#145F5A", w: 2.5, mk: "t", label: "by design" });
      addEdge("cooler", "oil", { color: "#5B6B79", w: 2.6, dash: "5 4", mk: "g", label: "hidden cause" });
      // discovered links
      var drawn = 0;
      R.edges.forEach(function (e) {
        if (e.freq < 0.5) return; drawn++;
        var isTrue = e.true, col = isTrue ? "#145F5A" : "#C77D0A", w = 1.5 + 3.5 * Math.min(Math.abs(e.median_partial_corr), 1);
        addEdge(e.source, e.target, { key: e.source + "|" + e.target + "|" + e.lag, color: col, w: w, mk: isTrue ? "t" : "a", dash: e.stable ? "none" : "6 4", op: e.stable ? 1 : 0.7, label: Math.round(e.freq * 100) + "%" + (e.lag ? " (+" + e.lag * 10 + "m)" : "") });
      });
      R.true_missed.forEach(function (l) { addEdge(l[0], l[1], { key: l[0] + "|" + l[1] + "|" + l[2], color: "#66767F", w: 1.8, dash: "2 5", mk: "g", label: "missed", bend: 14 }); });
      Object.keys(POS).forEach(function (n) {
        var cls = "gnode" + (n === "cooler" ? " hidden" : "") + (n === "derate" ? " lever" : "") + (n === "oil" ? " target" : ""), g = el("g", { class: cls, transform: "translate(" + (POS[n][0] - W / 2) + "," + (POS[n][1] - H / 2) + ")" }, svg);
        el("rect", { width: W, height: H, rx: 8 }, g); el("text", { x: W / 2, y: SUB[n] ? 20 : 28 }, g, NAMES[n]); if (SUB[n]) el("text", { x: W / 2, y: 36, class: "sub" }, g, SUB[n]);
      });
      labels.forEach(function (l) { el("text", { x: l[0], y: l[1], class: "glabel" }, svg, l[2]); });
      el("text", { x: 12, y: 468, style: "font-size:12px;font-weight:700;fill:#8A5300;text-anchor:start" }, svg, "SIMULATED DATA. \u201cTrue\u201d means the simulator\u2019s known graph, not a real turbine.");
      // key
      $("gkey").innerHTML = '<span><i style="border-color:#145F5A"></i>matches the simulator’s true graph</span><span><i style="border-color:#C77D0A"></i>extra link, not in the true graph</span><span><i style="border-color:#8794A0;border-top-style:dotted"></i>true link the search missed or hidden cause</span><span>solid: seen in at least ' + Math.round(G.stable_threshold * 100) + '% of windows; dashed: 50 to ' + Math.round(G.stable_threshold * 100) + '%; thicker means a stronger link</span>';
      // side panel
      var po = R.edges.filter(function (e) { return e.source === "power" && e.target === "oil" && e.lag === 1; })[0], n = R.windows_used, side = $("gside"), nTrue = G.true_observed_links.length;
      var html = '<h3>' + SCN[sel.sc] + ', ' + RGN[sel.rg].toLowerCase() + '</h3>';
      html += '<p class="big">' + R.true_found.length + ' of ' + nTrue + ' true links found reliably, ' + R.extra_stable.length + ' extra.</p><p class="gwhy">The search is informative, not authoritative. That is why the engine keeps a fixed structure and uses this graph as a check.</p>';
      html += '<p class="gwhy"><b>Why this matters for a power cut.</b> The twin asks whether changing power can lower the future gearbox temperature. It does not treat a correlation as proof that a cut will work: the recommendation comes from the forecast model and the simulator check, and this graph shows where the data support a power effect at all.</p>';
      html += '<p>Power into oil, the link a power cut relies on: ' + (po ? '<b>seen in ' + Math.round(po.freq * n) + ' of ' + n + ' windows</b>' + (po.stable ? ' (reliable)' : ' (not reliable)') : '<b>never seen</b>') + '.</p>';
      html += '<p>' + (sel.rg === "ALL" ? "" : "This regime covers about " + Math.round(R.regime_share_mean * 100) + "% of the readings" + (R.windows_skipped ? "; " + R.windows_skipped + " of " + (n + R.windows_skipped) + " windows had too few of them and were skipped" : "") + ". ") + 'Bearing temperature and generator speed move with the oil, but they are effects: changing them changes nothing. The only lever is the power cut.</p>';
            html += '<p class="linkbtn"><a class="cta" href="links.html">See every link, visualised</a></p>';
      side.innerHTML = html;
      Array.prototype.forEach.call(side.querySelectorAll(".lrow"), function (li) {
        function on() { svg.classList.add("dim"); Array.prototype.forEach.call(svg.querySelectorAll("path.gedge"), function (p) { p.classList.toggle("hl", p.getAttribute("data-k") === li.getAttribute("data-k")); }); }
        function off() { svg.classList.remove("dim"); Array.prototype.forEach.call(svg.querySelectorAll("path.hl"), function (p) { p.classList.remove("hl"); }); }
        li.addEventListener("mouseenter", on); li.addEventListener("focus", on); li.addEventListener("mouseleave", off); li.addEventListener("blur", off);
      });
    }
    draw();
    var H_ = G.hypotheses, hy = $("gside").parentNode.parentNode, note = h("div", { class: "ghyp" });
    function met(b) { return b ? "met" : "not met"; }
    note.innerHTML = "<p><b>Declared before the run</b> (hash " + G.preregistration_sha256.slice(0, 10) + "): " + "worn cooler in hot, windy weather shows power into oil reliably (<b>" + met(H_.H1_S7_hot_windy_power_to_oil_stable_positive) + "</b>); worn cooler over all weather does not (<b>" + met(H_.H2_S7_all_power_to_oil_not_stable) + "</b>); healthy cooler in hot, windy weather does not (<b>" + met(H_.H3_S5_hot_windy_power_to_oil_not_stable) + "</b>).</p>" +
      "<p>The search uses physical rules (nothing causes the weather; bearing and generator speed are effects) and linear tests, which add some extra links because power depends non-linearly on wind. It also misses ambient temperature into oil in every regime, a link the engine does use. So the engine does not take its structure from this graph: it uses a fixed one (power and ambient into oil through a capacity-limited cooler), and this panel shows where the data do and do not back it. One simulated run per cooler; no real-turbine graph has been computed.</p>";
    var det = h("details", { class: "more" }); det.appendChild(h("summary", {}, "How the graph was made and what it misses")); det.appendChild(note); hy.appendChild(det);
  })();
  buildTabs(); buildEvalTabs(); renderReal();
  // start on the success case; glide the slider from 0 to the twin's choice
  (function boot() {
    var m = D.moments[0]; st.mi = 0;
    selectMoment(0);
    if (!reduce && m.decision === "ACT") { var target = st.di; st.di = 0; $("derate").value = 0; render(true); setTimeout(function () { var i = 0; var iv = setInterval(function () { i++; st.di = i; $("derate").value = i; render(false); if (i >= target) clearInterval(iv); }, 70); }, 1250); }
  })();
})();
