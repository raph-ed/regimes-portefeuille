// controleur principal de l'application : etat, api, 5 vues rangees, sous-onglets et guides
(() => {
  const UNIVERSE_META = [
    { sym: "SPY", cls: "US" },
    { sym: "QQQ", cls: "Tech" },
    { sym: "EZU", cls: "EU" },
    { sym: "VGK", cls: "Eur" },
    { sym: "GLD", cls: "Or" },
    { sym: "TLT", cls: "Oblig" },
    { sym: "SHY", cls: "Cash" },
  ];

  const savedLang = localStorage.getItem("app_lang");
  const savedTheme = localStorage.getItem("app_theme");
  const state = {
    lang: ["FR", "EN"].includes(savedLang) ? savedLang : "FR",
    theme: ["light", "dark"].includes(savedTheme) ? savedTheme : "light",
    view: "regimes",
    forceDemo: false,
    tickers: UNIVERSE_META.map((u) => u.sym),
    data: null,
    regimeZoom: 0,
    portOpt: "adaptive",
    portMode: "dynamic",
    btVisible: ["active_engine", "hrp", "bl_ml", "bench_60_40", "bench_spy"],
    btScale: "linear",
    btSort: { key: "sharpe", asc: false },
    payoffMode: "payoff",
    mcMode: "fan",
  };

  const $ = (id) => document.getElementById(id);
  const tr = (k) => window.appTr(state.lang, k);
  const escHtml = window.AppExplainer.escHtml;

  // formate un nombre signe et renvoie sa classe semantique
  function fmtSigned(val, dec = 2, suffix = "") {
    return `${val >= 0 ? "+" : ""}${val.toFixed(dec)}${suffix}`;
  }

  function signClass(val, eps = 0) {
    return val > eps ? "text-bull" : val < -eps ? "text-bear" : "muted";
  }

  // rend une barre inline compacte dans une cellule de tableau
  function inlineBar(widthPct, labelHtml, barCls = "") {
    const clamped = Math.min(Math.max(widthPct, 0), 100);
    return `<span class="inline-bar-cell"><span class="inline-track"><span class="inline-fill ${barCls}" style="width:${clamped}%"></span></span><b>${labelHtml}</b></span>`;
  }

  // rend un bandeau kpi unifie a partir d'une liste de cellules
  function renderKpiStrip(elId, cells) {
    $(elId).innerHTML = cells.map((c) => `
      <div class="kpi-cell">
        <div class="kpi-label">${c.label}</div>
        <div class="kpi-value ${c.valClass || ""}"${c.valStyle ? ` style="${c.valStyle}"` : ""}>${c.value}</div>
        ${c.extra || ""}
        <div class="kpi-sub ${c.subClass ?? "mono"}">${c.sub}</div>
      </div>
    `).join("");
  }

  // assemble un tableau financier institutionnel avec en-tete et pied optionnels
  function finTable(headers, tbodyHtml, tfootHtml = "", extraCls = "") {
    const thead = headers
      ? `<thead><tr>${headers.map((h) => (typeof h === "string" ? `<th>${h}</th>` : `<th class="${h.cls || ""}"${h.attrs || ""}>${h.lbl}</th>`)).join("")}</tr></thead>`
      : "";
    const tfoot = tfootHtml ? `<tfoot>${tfootHtml}</tfoot>` : "";
    return `<table class="fin-table ${extraCls}">${thead}<tbody>${tbodyHtml}</tbody>${tfoot}</table>`;
  }

  // active ou desactive un element dans une liste en garantissant un minimum d'elements
  function toggleInList(list, item, minCount) {
    if (list.includes(item)) return list.length <= minCount ? list : list.filter((x) => x !== item);
    return [...list, item];
  }

  // met a jour l'etat visuel actif d'un groupe de boutons segmentes
  function syncSegGroup(containerId, attr, value) {
    document.querySelectorAll(`#${containerId} .seg-btn`).forEach((b) => {
      b.classList.toggle("active", b.dataset[attr] === String(value));
    });
  }

  // branche un groupe de boutons segmentes sur un gestionnaire de changement
  function bindSegGroup(containerId, attr, onSelect) {
    document.querySelectorAll(`#${containerId} .seg-btn`).forEach((b) => {
      b.addEventListener("click", () => {
        syncSegGroup(containerId, attr, b.dataset[attr]);
        onSelect(b.dataset[attr]);
      });
    });
  }

  // affiche une notification discrete en bas a droite
  let toastTimer = null;
  function showToast(msg) {
    const el = $("toast");
    el.textContent = msg;
    el.classList.add("visible");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.classList.remove("visible"), 3000);
  }

  // active ou coupe la barre fine de chargement api
  function setLoading(flag) {
    $("progress-bar").classList.toggle("active", flag);
    $("workspace").classList.toggle("updating", flag);
    $("btn-run").disabled = flag;
  }

  // verifie qu'un conteneur de graphique est reellement visible avant rendu plotly
  function isVisible(elId) {
    const el = $(elId);
    return Boolean(el && el.offsetParent !== null);
  }

  // applique le theme clair ou sombre et redessine les graphiques visibles
  function applyTheme(theme) {
    state.theme = theme;
    localStorage.setItem("app_theme", theme);
    document.documentElement.setAttribute("data-theme", theme);
    $("icon-moon").style.display = theme === "dark" ? "none" : "block";
    $("icon-sun").style.display = theme === "dark" ? "block" : "none";
    if (state.data) renderActiveViewCharts();
  }

  // applique la langue choisie sur tous les textes, le titre navigateur et l'assistant
  function applyLang(lang) {
    state.lang = lang;
    localStorage.setItem("app_lang", lang);
    document.documentElement.lang = lang.toLowerCase();
    document.title = tr("app_title");
    syncSegGroup("lang-switch", "lang", lang);
    document.querySelectorAll("[data-i18n]").forEach((el) => {
      const key = el.dataset.i18n;
      if (window.APP_I18N[lang][key]) el.textContent = window.APP_I18N[lang][key];
    });
    $("methodology-content").innerHTML = tr("metho_html");
    if (window.AppAssistant) {
      window.AppAssistant.syncContext({ lang: state.lang, view: state.view });
    }
    if (state.data) renderAll();
  }

  // planifie le rendu et le redimensionnement des graphiques apres un changement d'onglet
  function scheduleChartRefresh() {
    if (!state.data) return;
    requestAnimationFrame(() => {
      renderActiveViewCharts();
      resizeVisibleCharts();
    });
  }

  // change la vue active et redimensionne les graphiques plotly visibles
  function switchView(viewName) {
    state.view = viewName;
    document.querySelectorAll(".nav-tab").forEach((b) => b.classList.toggle("active", b.dataset.view === viewName));
    document.querySelectorAll(".view").forEach((v) => v.classList.toggle("active", v.id === `view-${viewName}`));
    if (window.AppAssistant) window.AppAssistant.syncContext({ view: viewName });
    scheduleChartRefresh();
  }

  // bascule le rail de parametres et redimensionne les graphiques
  function toggleSidebar() {
    $("app-shell").classList.toggle("sidebar-collapsed");
    setTimeout(resizeVisibleCharts, 200);
  }

  // redimensionne les graphiques de l'onglet actif apres changement de layout
  function resizeVisibleCharts() {
    const activeSec = document.querySelector(".view.active");
    if (!activeSec) return;
    activeSec.querySelectorAll(".chart-box").forEach((box) => {
      if (box.data && box.offsetParent !== null) Plotly.Plots.resize(box);
    });
  }

  // met a jour le resume compact dans la ligne de l'accordeon reglages avances
  function updateAdvSummary() {
    const cap = $("input-max-weight").value;
    const vt = $("check-vol-target").checked ? "VT" : "noVT";
    const cost = (parseInt($("input-fee-bps").value, 10) || 0) + (parseInt($("input-slip-bps").value, 10) || 0);
    $("adv-summary-val").textContent = `${cap}% · ${vt} · ${cost}bps`;
  }

  // construit la grille de chips cliquables pour l'univers multi-actifs
  function renderTickerChips() {
    const box = $("ticker-grid");
    box.innerHTML = UNIVERSE_META.map((u) => {
      const active = state.tickers.includes(u.sym);
      return `<button type="button" class="ticker-chip ${active ? "active" : ""}" data-sym="${escHtml(u.sym)}">${escHtml(u.sym)}<small>${escHtml(u.cls)}</small></button>`;
    }).join("");
    $("universe-count").textContent = String(state.tickers.length);
    box.querySelectorAll(".ticker-chip").forEach((btn) => {
      btn.addEventListener("click", () => {
        const next = toggleInList(state.tickers, btn.dataset.sym, 2);
        if (next === state.tickers) return;
        state.tickers = next;
        renderTickerChips();
      });
    });
  }

  // branche les sous-onglets locaux a l'interieur des cartes et redessine plotly a la bascule
  function bindLocalTabs() {
    document.querySelectorAll(".seg-group[data-tabgroup]").forEach((group) => {
      const grpName = group.dataset.tabgroup;
      group.querySelectorAll(".seg-btn[data-tab]").forEach((btn) => {
        btn.addEventListener("click", () => {
          const targetId = btn.dataset.tab;
          group.querySelectorAll(".seg-btn").forEach((b) => b.classList.toggle("active", b === btn));
          document.querySelectorAll(`.tab-pane[data-tabgroup="${grpName}"]`).forEach((pane) => {
            pane.classList.toggle("active", pane.id === targetId);
          });
          scheduleChartRefresh();
        });
      });
    });
  }

  // exporte un tableau de lignes en fichier csv telechargeable
  function downloadCsv(filename, headers, rows) {
    const esc = (v) => `"${String(v ?? "").replace(/"/g, '""')}"`;
    const lines = [headers.map(esc).join(","), ...rows.map((r) => r.map(esc).join(","))];
    const blob = new Blob([lines.join("\n")], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(url);
    showToast(tr("toast_csv"));
  }

  // lance le pipeline quantitatif via post /api/run
  async function runAnalysis() {
    setLoading(true);
    try {
      const res = await fetch("/api/run", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          tickers: state.tickers,
          start_date: $("input-start-date").value,
          model_key: $("select-model").value,
          optimizer_key: $("select-optimizer").value,
          max_weight: parseFloat($("input-max-weight").value) / 100.0,
          vol_target_on: $("check-vol-target").checked,
          fee_bps: parseFloat($("input-fee-bps").value) || 0,
          slip_bps: parseFloat($("input-slip-bps").value) || 0,
          otm_pct: parseFloat($("input-otm").value) / 100.0,
          maturity_days: parseInt($("input-mat").value, 10) || 30,
          force_demo: state.forceDemo,
          force_refresh: false,
          save_to_db: true,
        }),
      });
      const json = await res.json();
      if (!res.ok || json.error) throw new Error(json.error || "Erreur serveur");
      state.data = json;
      state.portOpt = json.meta.optimizer_key;
      syncSegGroup("port-opt-switch", "opt", state.portOpt);
      renderAll();
      showToast(tr("toast_run_ok"));
    } catch (err) {
      showToast(`Error: ${err.message}`);
    } finally {
      setLoading(false);
    }
  }

  // met a jour toutes les vues, les explications simples et le contexte assistant
  function renderAll() {
    const d = state.data;
    if (!d) return;
    const m = d.meta;
    const srcName = m.is_demo ? "Markov Sim" : "Yahoo Finance";

    $("feed-badge").classList.toggle("demo", m.is_demo);
    $("feed-badge-text").textContent = `${srcName} · ${m.end_date}`;
    $("telemetry-text").textContent = `${m.elapsed_sec.toFixed(2)}s · ${m.n_sessions}j`;
    $("footer-run-info").textContent = `${srcName} · ${m.effective_start} → ${m.end_date}`;

    const notice = $("clamped-notice");
    notice.classList.toggle("visible", Boolean(m.start_clamped));
    if (m.start_clamped) notice.textContent = tr("clamped_msg").replace("{eff}", m.effective_start);

    renderView1Regimes();
    renderView2Portfolio();
    renderView3Backtest();
    renderView4Hedging();
    renderActiveViewCharts();

    if (window.AppExplainer) {
      window.AppExplainer.renderAll(d, state.portOpt, state.portMode, state.lang);
    }
    if (window.AppAssistant) {
      window.AppAssistant.syncContext({
        lang: state.lang,
        view: state.view,
        runId: m.run_id,
        portOpt: state.portOpt,
        portMode: state.portMode,
      });
    }
  }

  // dessine uniquement les graphiques actuellement visibles dans l'onglet et les sous-onglets actifs
  function renderActiveViewCharts() {
    if (!state.data) return;
    const c = window.AppCharts;
    if (state.view === "regimes") {
      if (isVisible("chart-regimes")) c.renderRegimes("chart-regimes", state.data, state.lang, state.regimeZoom);
      if (isVisible("chart-feat-imp")) c.renderFeatureImportance("chart-feat-imp", state.data);
      if (isVisible("chart-calib")) c.renderCalibration("chart-calib", state.data, state.lang);
    } else if (state.view === "portfolio") {
      if (isVisible("chart-frontier")) c.renderFrontier("chart-frontier", state.data, state.portMode, state.portOpt, state.lang);
      if (isVisible("chart-risk-contrib")) c.renderRiskContrib("chart-risk-contrib", state.data, state.portOpt, state.portMode, state.lang);
      if (isVisible("chart-alloc-compare")) c.renderAllocCompare("chart-alloc-compare", state.data, state.portMode);
      if (isVisible("chart-corr")) c.renderCorrelation("chart-corr", state.data);
    } else if (state.view === "backtest") {
      if (isVisible("chart-backtest")) c.renderBacktest("chart-backtest", state.data, state.btVisible, state.btScale, state.lang);
      if (isVisible("chart-roll-sharpe")) c.renderRollingSharpe("chart-roll-sharpe", state.data);
      if (isVisible("chart-turnover")) c.renderTurnover("chart-turnover", state.data, state.lang);
    } else if (state.view === "hedging") {
      if (isVisible("chart-opt-sim")) c.renderOptionsSim("chart-opt-sim", state.data, state.lang);
      if (isVisible("chart-payoff")) c.renderPayoffOrSurface("chart-payoff", state.data, state.payoffMode, state.lang);
      if (isVisible("chart-mc")) c.renderMonteCarlo("chart-mc", state.data, state.mcMode, state.lang);
    }
  }

  // construit la vue 1 (regimes ml, scores et matrices 3x3)
  function renderView1Regimes() {
    const d = state.data;
    const ml = d.ml;
    const met = ml.metrics;
    const reg = ml.current_regime;
    const regColors = { 0: "var(--sem-bull)", 1: "var(--sem-neutral)", 2: "var(--sem-bear)" };
    const p0 = (ml.last_probs.p0 * 100).toFixed(1);
    const p1 = (ml.last_probs.p1 * 100).toFixed(1);
    const p2 = (ml.last_probs.p2 * 100).toFixed(1);
    const actOpt = d.portfolio.optimizers[d.meta.optimizer_key].dynamic;

    $("v1-subtitle").textContent = `${d.meta.model_key.toUpperCase()} · ${d.meta.effective_start} → ${d.meta.end_date} · ${met.n_oos_days} OOS · T* = ${ml.live_temperature}`;
    $("calib-sub").textContent = `Brier ${met.brier_score.toFixed(3)} · Skill ${(met.brier_skill_score * 100).toFixed(1)}% · T* ${ml.live_temperature}`;

    renderKpiStrip("kpi-regimes", [
      {
        label: tr("kpi_regime"),
        value: `<span class="regime-dot" style="background:${regColors[reg] || "var(--sem-neutral)"}"></span>${escHtml(tr(`reg_${reg}`))}`,
        valStyle: "font-size:16px",
        sub: escHtml(tr(`reg_${reg}_desc`)),
        subClass: "",
      },
      {
        label: tr("kpi_probs"),
        value: `${Math.max(p0, p1, p2).toFixed(1)}%`,
        extra: `<div class="prob-bar"><div style="width:${p0}%;background:var(--sem-bull)"></div><div style="width:${p1}%;background:var(--sem-neutral)"></div><div style="width:${p2}%;background:var(--sem-bear)"></div></div>`,
        sub: `R0 ${p0}% · R1 ${p1}% · R2 ${p2}%`,
      },
      { label: tr("kpi_vix"), value: d.meta.last_vix.toFixed(2), sub: `SPY $${d.meta.last_spot.toFixed(2)}` },
      { label: tr("kpi_calib"), value: met.brier_score.toFixed(3), sub: `LogLoss ${met.log_loss.toFixed(2)} · F1 ${(met.macro_f1 * 100).toFixed(1)}%` },
      { label: tr("kpi_posture"), value: `${actOpt.equity_share_pct.toFixed(0)}% / ${(100 - actOpt.equity_share_pct).toFixed(0)}%`, sub: `${escHtml(d.meta.optimizer_key.toUpperCase())} · VolScale ${actOpt.vol_scale.toFixed(2)}×` },
    ]);

    const scoreRows = [
      ["Accuracy / Balanced", `${(met.accuracy * 100).toFixed(1)}% / ${(met.balanced_accuracy * 100).toFixed(1)}%`],
      ["Macro F1", `${(met.macro_f1 * 100).toFixed(1)}%`],
      ["Crisis Recall / Prec (R2)", `${(met.crisis_recall * 100).toFixed(1)}% / ${(met.crisis_precision * 100).toFixed(1)}%`],
      ["Brier / Skill (BSS)", `${met.brier_score.toFixed(4)} / ${(met.brier_skill_score * 100).toFixed(1)}%`],
      ["Log-Loss (OOS)", met.log_loss.toFixed(4)],
    ];
    $("ml-scores-table").innerHTML = finTable(null, scoreRows.map(([k, v]) => `<tr><td>${k}</td><td class="num">${v}</td></tr>`).join(""));

    const labels = [tr("reg_0_short"), tr("reg_1_short"), tr("reg_2_short")];
    const renderMatrix = (elId, extraHead, rowsHtml) => {
      $(elId).innerHTML = `<table class="matrix-table"><thead><tr><th></th>${labels.map((l) => `<th>${escHtml(l)}</th>`).join("")}${extraHead}</tr></thead><tbody>${rowsHtml}</tbody></table>`;
    };

    renderMatrix("confusion-matrix-box", "", ml.confusion_matrix.map((row, i) => {
      const sum = row.reduce((a, b) => a + b, 0) || 1;
      return `<tr><th>${escHtml(labels[i])}</th>${row.map((val, j) => `<td class="${i === j ? "diag" : ""} mono">${escHtml(val)}<span class="cell-sub">${((val / sum) * 100).toFixed(0)}%</span></td>`).join("")}</tr>`;
    }).join(""));

    renderMatrix("transition-matrix-box", `<th>${state.lang === "FR" ? "Séjour" : "Sojourn"}</th>`, ml.transition_matrix.map((row, i) => `
      <tr>
        <th>${escHtml(labels[i])}</th>
        ${row.map((val, j) => `<td class="${i === j ? "diag" : ""} mono">${(val * 100).toFixed(1)}%</td>`).join("")}
        <td class="mono">${ml.sojourn_days[i].toFixed(1)}j</td>
      </tr>
    `).join(""));
  }

  // construit la vue 2 (portefeuille multi-moteurs)
  function renderView2Portfolio() {
    const d = state.data;
    const po = d.portfolio;
    const cur = po.optimizers[state.portOpt][state.portMode];
    const stat = po.optimizers[state.portOpt].static;
    const optLabel = state.portOpt === "adaptive" ? tr("opt_adaptive_short") : state.portOpt.toUpperCase();

    // affiche le regime de correlation actions/obligations spy/tlt et le melange adaptatif
    const sbPill = $("stock-bond-pill");
    const sbCorr = po.stock_bond_corr;
    const sbMode = po.stock_bond_mode || "neutral";
    if (sbCorr !== null && sbCorr !== undefined) {
      const sbLbl = sbMode === "inflation_shock" ? tr("sb_inflation") : tr("sb_deflation");
      sbPill.textContent = `${sbLbl} (${sbCorr >= 0 ? "+" : ""}${sbCorr.toFixed(2)})`;
      sbPill.className = `status-pill ${sbMode === "inflation_shock" ? "active-bear" : ""}`;
    } else {
      sbPill.textContent = tr("sb_neutral");
      sbPill.className = "status-pill";
    }
    const blend = po.adaptive_blend;
    if (blend) {
      $("v2-subtitle").textContent = `${tr("v2_sub")} · Mix Adaptatif : BL-ML ${(blend.bl_ml * 100).toFixed(0)}% · HRP ${(blend.hrp * 100).toFixed(0)}% · CVaR ${(blend.min_cvar * 100).toFixed(0)}%`;
    }

    renderKpiStrip("kpi-portfolio", [
      { label: tr("kpi_exp_ret"), value: `${cur.exp_return_pct.toFixed(2)}%`, sub: `${escHtml(optLabel)} · ${escHtml(state.portMode)}` },
      { label: tr("kpi_exp_vol"), value: `${cur.exp_vol_pct.toFixed(2)}%`, sub: "Ledoit-Wolf 252j" },
      { label: tr("kpi_exp_sharpe"), value: cur.exp_sharpe.toFixed(2), sub: "Rf = 3.0%" },
      { label: tr("kpi_enp"), value: `${cur.enp.toFixed(2)} / ${po.symbols.length}`, sub: "1 / Σw²" },
    ]);
    $("risk-contrib-sub").textContent = `${optLabel} (${state.portMode}) · Euler Vol & CVaR 95%`;
    $("bl-meta-sub").textContent = `Black-Litterman (Dual Mom. + ML) : Entropy H = ${po.bl_entropy} · Risk Aversion δ_eff = ${po.bl_delta_eff}`;

    const opts = po.optimizers;
    const allOpts = [
      ["adaptive", "Adapt."],
      ["hrp", "HRP"],
      ["bl_ml", "BL-ML"],
      ["min_cvar", "CVaR"],
      ["erc", "ERC"],
      ["markowitz", "Mkw"],
    ];
    const rowsHtml = po.symbols.map((sym) => {
      const wCur = (cur.weights[sym] || 0) * 100;
      const delta = wCur - (stat.weights[sym] || 0) * 100;
      const rcVol = (cur.risk_contrib_vol[sym] || 0) * 100;
      const rcCvar = (cur.risk_contrib_cvar[sym] || 0) * 100;
      const optCells = allOpts.map(([k]) => {
        const pct = (opts[k][state.portMode].weights[sym] || 0) * 100;
        const activeCls = k === state.portOpt ? " col-active" : "";
        return `<td class="num${activeCls}">${pct.toFixed(1)}%</td>`;
      }).join("");
      return `
        <tr>
          <td class="mono" style="font-weight:600">${escHtml(sym)}</td>
          <td class="muted">${escHtml(d.meta.asset_classes[sym] || "")}</td>
          ${optCells}
          <td class="num">${rcVol.toFixed(1)}%</td>
          <td class="num">${rcCvar.toFixed(1)}%</td>
          <td class="num ${signClass(delta, 0.1)}">${fmtSigned(delta, 1, "%")}</td>
        </tr>
      `;
    }).join("");

    const allocHeaders = [
      "Actif",
      "Classe",
      ...allOpts.map(([k, lbl]) => ({ lbl, cls: k === state.portOpt ? "num col-active" : "num" })),
      { lbl: "Vol RC", cls: "num" },
      { lbl: "CVaR RC", cls: "num" },
      { lbl: "Δ Stat.", cls: "num" },
    ];
    const allocFoot = `<tr><td colspan="2">Total</td>${allOpts.map(([k]) => `<td class="num${k === state.portOpt ? " col-active" : ""}">100%</td>`).join("")}<td class="num">100%</td><td class="num">100%</td><td class="num">0.0%</td></tr>`;
    $("alloc-table-box").innerHTML = finTable(allocHeaders, rowsHtml, allocFoot, "compact");

    $("bl-table-box").innerHTML = finTable(
      ["Actif", { lbl: "Prior π", cls: "num" }, { lbl: "Vue ML (Q)", cls: "num" }, { lbl: "Posterior μ_BL", cls: "num" }, { lbl: "Tilt (bps)", cls: "num" }],
      po.bl_views.map((v) => `
        <tr>
          <td class="mono" style="font-weight:600">${escHtml(v.symbol)}</td>
          <td class="num">${v.prior_pi_pct.toFixed(2)}%</td>
          <td class="num">${v.ml_view_pct.toFixed(2)}%</td>
          <td class="num" style="font-weight:600">${v.posterior_pct.toFixed(2)}%</td>
          <td class="num ${signClass(v.tilt_bps)}">${fmtSigned(v.tilt_bps, 0)}</td>
        </tr>
      `).join("")
    );
  }

  // construit la vue 3 (backtest causal et tableau triable)
  function renderView3Backtest() {
    const d = state.data;
    const bt = d.backtest;
    const act = bt.metrics.find((r) => r.key === "active_engine") || bt.metrics[0];

    $("v3-subtitle").textContent = `${d.meta.effective_start} → ${d.meta.end_date} · ${d.meta.fee_bps} bps + ${d.meta.slip_bps} bps slip · Purge 25j · VolTarget ${d.meta.vol_target_on ? "ON" : "OFF"}`;
    $("bt-dsr-sub").textContent = `Deflated Sharpe Ratio calibré sur K = ${bt.n_trials_dsr} essais enregistrés localement`;

    renderKpiStrip("kpi-backtest", [
      { label: tr("kpi_cagr"), value: fmtSigned(act.cagr, 2, "%"), valClass: act.cagr >= 0 ? "text-bull" : "text-bear", sub: `Total ${fmtSigned(act.total_return, 1, "%")}` },
      { label: tr("kpi_sharpe"), value: act.sharpe.toFixed(2), sub: `PSR ${act.psr.toFixed(1)}% · DSR ${act.dsr.toFixed(1)}%` },
      { label: tr("kpi_mdd"), value: `${act.max_drawdown.toFixed(2)}%`, valClass: "text-bear", sub: `Calmar ${act.calmar.toFixed(2)} · CVaR95 ${act.cvar_95.toFixed(2)}%` },
      { label: tr("kpi_turn"), value: `${act.turnover_ann.toFixed(1)}%`, sub: "No-Trade L1 &lt; 4%" },
      { label: tr("kpi_fric"), value: act.friction_bps.toFixed(1), sub: `Sortino ${act.sortino.toFixed(2)}` },
    ]);

    const allKeys = ["active_engine", "adaptive", "hrp", "bl_ml", "min_cvar", "erc", "markowitz", "bench_60_40", "bench_spy"];
    const pillBox = $("bt-series-pills");
    pillBox.innerHTML = allKeys.map((k) => `<button type="button" class="pill ${state.btVisible.includes(k) ? "active" : ""}" data-sk="${k}">${escHtml(tr(`strat_${k}`))}</button>`).join("");
    pillBox.querySelectorAll(".pill").forEach((b) => {
      b.addEventListener("click", () => {
        const next = toggleInList(state.btVisible, b.dataset.sk, 1);
        if (next === state.btVisible) return;
        state.btVisible = next;
        renderView3Backtest();
        if (isVisible("chart-backtest")) window.AppCharts.renderBacktest("chart-backtest", state.data, state.btVisible, state.btScale, state.lang);
      });
    });

    renderBacktestTable();
  }

  // affiche le tableau comparatif de backtest avec tri par colonne
  function renderBacktestTable() {
    const rows = state.data.backtest.metrics.filter((r) => r.key !== "active_engine").slice();
    const { key, asc } = state.btSort;
    rows.sort((a, b) => (asc ? a[key] - b[key] : b[key] - a[key]));

    const cols = [
      { k: "cagr", lbl: "CAGR %", best: "max", dec: 2 },
      { k: "ann_vol", lbl: "Vol %", best: "min", dec: 2 },
      { k: "sharpe", lbl: "Sharpe", best: "max", dec: 2 },
      { k: "sortino", lbl: "Sortino", best: "max", dec: 2 },
      { k: "max_drawdown", lbl: "Max DD %", best: "max", dec: 2 },
      { k: "calmar", lbl: "Calmar", best: "max", dec: 2 },
      { k: "cvar_95", lbl: "CVaR 95%", best: "max", dec: 2 },
      { k: "turnover_ann", lbl: "Turn %/an", best: "min", dec: 1 },
      { k: "psr", lbl: "PSR %", best: "max", dec: 1 },
      { k: "dsr", lbl: "DSR %", best: "max", dec: 1 },
    ];
    const bestVals = {};
    cols.forEach((c) => {
      const vals = rows.map((r) => r[c.k]);
      bestVals[c.k] = c.best === "max" ? Math.max(...vals) : Math.min(...vals);
    });

    const headers = [
      "Stratégie",
      ...cols.map((c) => ({
        lbl: `${c.lbl}${state.btSort.key === c.k ? (state.btSort.asc ? " ▲" : " ▼") : ""}`,
        cls: "num sortable",
        attrs: ` data-sort="${c.k}"`,
      })),
    ];
    const tbody = rows.map((r) => `
      <tr class="${r.is_active ? "row-active" : ""}">
        <td style="font-weight:${r.is_active ? 600 : 500}">${escHtml(tr(`strat_${r.key}`))}${r.is_active ? " · ★" : ""}</td>
        ${cols.map((c) => `<td class="num ${r[c.k] === bestVals[c.k] ? "best-cell" : ""}">${r[c.k].toFixed(c.dec)}</td>`).join("")}
      </tr>
    `).join("");

    $("bt-table-box").innerHTML = finTable(headers, tbody);
    $("bt-table-box").querySelectorAll("th.sortable").forEach((th) => {
      th.addEventListener("click", () => {
        const k = th.dataset.sort;
        state.btSort = { key: k, asc: state.btSort.key === k ? !state.btSort.asc : false };
        renderBacktestTable();
      });
    });
  }

  // construit la vue 4 (options bsm-skew + stress macro + euler cvar)
  function renderView4Hedging() {
    const d = state.data;
    const g = d.options.greeks;
    const sim = d.options.hedge_sim;
    const rl = d.risk_lab;
    const ms = rl.mc_summary;

    const pill = $("hedge-status-pill");
    pill.textContent = d.options.hedge_currently_active ? tr("hedge_active") : tr("hedge_standby");
    pill.className = `status-pill ${d.options.hedge_currently_active ? "active-bear" : ""}`;

    renderKpiStrip("kpi-greeks", [
      { label: `Prime Put (${escHtml(g.maturity_days)}j · K=$${escHtml(g.strike)})`, value: `$${g.put_price.toFixed(2)}`, sub: `${g.put_cost_pct.toFixed(2)}% spot · Skew ${g.skew_vol_pct.toFixed(1)}%` },
      { label: "Delta (Δ)", value: g.delta.toFixed(3), sub: `Spot $${g.spot.toFixed(2)}` },
      { label: "Gamma (Γ)", value: g.gamma.toFixed(4), sub: "Convexité / $1" },
      { label: "Thêta (Θ) / Jour", value: g.theta.toFixed(3), valClass: "text-bear", sub: "Base 252j ouvrés" },
      { label: 'Vega (<span style="text-transform:none">ν</span>) / Vanna', value: g.vega.toFixed(3), sub: `Vanna ${g.vanna.toFixed(4)}` },
    ]);

    $("opt-sim-sub").textContent = `Max DD Nu ${sim.max_dd_unhedged_pct.toFixed(1)}% → Couvert ${sim.max_dd_hedged_pct.toFixed(1)}% (Δ ${fmtSigned(sim.dd_reduction_pct, 1)} pts · actif ${sim.active_pct_days}%)`;
    $("mc-fan-sub").textContent = `VaR95 -${ms.var_95_unhedged}% → -${ms.var_95_hedged}% · CVaR99 -${ms.cvar_99_unhedged}% → -${ms.cvar_99_hedged}%`;
    $("her-sub").textContent = `HER99 = ${ms.hedge_efficiency_99.toFixed(2)}× · Coût ann. ${ms.ann_hedge_cost_pct.toFixed(2)}%`;

    $("stress-macro-box").innerHTML = finTable(
      ["Scénario", { lbl: "Hor.", cls: "num" }, { lbl: "Nu", cls: "num" }, { lbl: "Couvert", cls: "num" }, { lbl: "Prot.", cls: "num" }],
      rl.macro_scenarios.map((sc) => {
        const pPos = sc.protection_pct >= 0;
        return `
          <tr>
            <td>${escHtml(tr(`sc_${sc.id}`))}</td>
            <td class="num">${escHtml(sc.horizon_days)}j</td>
            <td class="num ${sc.unhedged_pct < 0 ? "text-bear" : "text-bull"}">${fmtSigned(sc.unhedged_pct, 1, "%")}</td>
            <td class="num ${sc.hedged_pct < 0 ? "text-bear" : "text-bull"}">${fmtSigned(sc.hedged_pct, 1, "%")}</td>
            <td class="num"><b class="${pPos ? "text-bull" : "text-bear"}">${fmtSigned(sc.protection_pct, 1, "%")}</b></td>
          </tr>
        `;
      }).join(""),
      "",
      "compact wrap-first"
    );

    $("euler-cvar-box").innerHTML = finTable(
      ["Actif", { lbl: "Poids", cls: "num" }, { lbl: "MCVaR", cls: "num" }, { lbl: "Part CVaR 95%", cls: "num" }],
      rl.euler_cvar.map((row) => `
        <tr>
          <td class="mono" style="font-weight:600">${escHtml(row.symbol)}</td>
          <td class="num">${row.weight_pct.toFixed(1)}%</td>
          <td class="num">${row.marginal_cvar_pct.toFixed(1)}%</td>
          <td class="num">${inlineBar(row.cvar_share_pct, `${row.cvar_share_pct.toFixed(1)}%`, row.cvar_share_pct > row.weight_pct + 8 ? "bear" : "")}</td>
        </tr>
      `).join(""),
      "",
      "compact"
    );
  }

  // branche tous les ecouteurs ui et raccourcis clavier
  function bindEvents() {
    $("btn-toggle-sidebar").addEventListener("click", toggleSidebar);
    document.querySelectorAll(".nav-tab").forEach((b) => b.addEventListener("click", () => switchView(b.dataset.view)));
    $("btn-theme").addEventListener("click", () => applyTheme(state.theme === "dark" ? "light" : "dark"));

    bindSegGroup("lang-switch", "lang", (lang) => applyLang(lang));
    bindSegGroup("source-switch", "demo", (val) => { state.forceDemo = val === "true"; });
    bindSegGroup("regime-zoom", "months", (val) => {
      state.regimeZoom = parseInt(val, 10);
      if (state.data && isVisible("chart-regimes")) window.AppCharts.renderRegimes("chart-regimes", state.data, state.lang, state.regimeZoom);
    });
    const onPortfolioSwitch = (patch) => {
      Object.assign(state, patch);
      if (!state.data) return;
      renderView2Portfolio();
      renderActiveViewCharts();
      if (window.AppExplainer) window.AppExplainer.renderPortfolio(state.data, state.portOpt, state.portMode, state.lang);
      if (window.AppAssistant) window.AppAssistant.syncContext(patch);
    };
    bindSegGroup("port-opt-switch", "opt", (val) => onPortfolioSwitch({ portOpt: val }));
    bindSegGroup("port-mode-switch", "mode", (val) => onPortfolioSwitch({ portMode: val }));
    bindSegGroup("bt-scale-switch", "scale", (val) => {
      state.btScale = val;
      if (state.data && isVisible("chart-backtest")) window.AppCharts.renderBacktest("chart-backtest", state.data, state.btVisible, state.btScale, state.lang);
    });
    bindSegGroup("payoff-mode-switch", "pmode", (val) => {
      state.payoffMode = val;
      if (state.data && isVisible("chart-payoff")) window.AppCharts.renderPayoffOrSurface("chart-payoff", state.data, state.payoffMode, state.lang);
    });
    bindSegGroup("mc-view-switch", "mcv", (val) => {
      state.mcMode = val;
      if (state.data && isVisible("chart-mc")) window.AppCharts.renderMonteCarlo("chart-mc", state.data, state.mcMode, state.lang);
    });

    bindLocalTabs();

    document.querySelectorAll("#quick-dates button").forEach((b) => {
      b.addEventListener("click", () => {
        const d = new Date();
        d.setFullYear(d.getFullYear() - parseInt(b.dataset.years, 10));
        $("input-start-date").value = d.toISOString().slice(0, 10);
      });
    });

    [["input-max-weight", "val-max-weight", "%"], ["input-otm", "val-otm", "%"], ["input-mat", "val-mat", "j"]].forEach(([inId, outId, unit]) => {
      $(inId).addEventListener("input", (e) => {
        $(outId).textContent = `${e.target.value}${unit}`;
        updateAdvSummary();
      });
    });
    ["check-vol-target", "input-fee-bps", "input-slip-bps"].forEach((id) => {
      $(id).addEventListener("input", updateAdvSummary);
      $(id).addEventListener("change", updateAdvSummary);
    });

    $("btn-run").addEventListener("click", () => runAnalysis());
    $("btn-clear-cache").addEventListener("click", async () => {
      await fetch("/api/cache/clear", { method: "POST" });
      showToast(tr("toast_cache_cleared"));
    });

    $("btn-export-alloc").addEventListener("click", () => {
      if (!state.data) return;
      const po = state.data.portfolio;
      const cur = po.optimizers[state.portOpt][state.portMode];
      const rows = po.symbols.map((s) => [s, ((cur.weights[s] || 0) * 100).toFixed(2), ((cur.risk_contrib_vol[s] || 0) * 100).toFixed(2), ((cur.risk_contrib_cvar[s] || 0) * 100).toFixed(2)]);
      downloadCsv(`allocation_${state.portOpt}_${state.portMode}.csv`, ["Symbol", "Weight_Pct", "Vol_RC_Pct", "CVaR_RC_Pct"], rows);
    });

    $("btn-export-bt").addEventListener("click", () => {
      if (!state.data) return;
      const rows = state.data.backtest.metrics.filter((r) => r.key !== "active_engine").map((r) => [r.key, r.cagr, r.ann_vol, r.sharpe, r.sortino, r.max_drawdown, r.calmar, r.psr, r.dsr]);
      downloadCsv("backtest_metrics.csv", ["Strategy", "CAGR", "AnnVol", "Sharpe", "Sortino", "MaxDD", "Calmar", "PSR", "DSR"], rows);
    });

    // raccourcis clavier : cmd+enter, 1-5 pour les vues, [ rail gauche, ] assistant ia, escape
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && window.AppAssistant && window.AppAssistant.isOpen()) {
        window.AppAssistant.close();
        return;
      }
      const inInput = ["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement.tagName);
      if ((e.metaKey || e.ctrlKey) && e.key === "Enter" && document.activeElement !== $("ai-input")) {
        e.preventDefault();
        runAnalysis();
        return;
      }
      if (inInput) return;
      if (e.key === "[") toggleSidebar();
      if (e.key === "]" && window.AppAssistant) window.AppAssistant.toggle();
      const viewKeys = ["regimes", "portfolio", "backtest", "hedging", "methodology"];
      const num = parseInt(e.key, 10);
      if (num >= 1 && num <= 5) switchView(viewKeys[num - 1]);
    });
  }

  // initialise l'application, charge les modeles et lance la premiere analyse
  async function boot() {
    if (window.innerWidth <= 1040) $("app-shell").classList.add("sidebar-collapsed");
    renderTickerChips();
    updateAdvSummary();
    applyTheme(state.theme);
    applyLang(state.lang);
    bindEvents();
    if (window.AppAssistant) window.AppAssistant.init();

    try {
      const res = await fetch("/api/health");
      const info = await res.json();
      if (info.models && info.models.length) {
        const sel = $("select-model");
        sel.textContent = "";
        info.models.forEach((m) => {
          const opt = document.createElement("option");
          opt.value = m.key;
          opt.textContent = m.label;
          sel.appendChild(opt);
        });
      }
    } catch (_) {}

    await runAnalysis();
  }

  window.addEventListener("DOMContentLoaded", boot);
})();
