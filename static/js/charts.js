// charte graphique plotly institutionnelle sans neon et reactive au theme clair/sombre
window.AppCharts = (() => {
  const CONFIG = {
    responsive: true,
    displaylogo: false,
    displayModeBar: "hover",
    modeBarButtonsToRemove: ["lasso2d", "select2d", "autoScale2d", "toggleSpikelines", "pan2d"],
  };

  // renvoie la palette adaptee au theme actif (clair papier-ardoise ou sombre ardoise mat)
  function palette() {
    const dark = document.documentElement.getAttribute("data-theme") === "dark";
    if (dark) {
      return {
        text: "#E8ECF1",
        muted: "#8B95A5",
        grid: "rgba(232, 236, 241, 0.075)",
        axis: "#2B3342",
        zero: "#424D60",
        hoverBg: "#151921",
        hoverBorder: "#384252",
        c1: "#6BA3CE",
        c2: "#52A88E",
        c3: "#D4914A",
        c4: "#A688B8",
        c5: "#D46570",
        c6: "#8B95A5",
        r0Fill: "rgba(79, 163, 117, 0.08)",
        r1Fill: "rgba(107, 163, 206, 0.07)",
        r2Fill: "rgba(212, 101, 112, 0.16)",
        ddFill: "rgba(212, 101, 112, 0.16)",
        fanOuter: "rgba(107, 163, 206, 0.13)",
        fanInner: "rgba(107, 163, 206, 0.25)",
        corrScale: [[0, "#B8525E"], [0.5, "#1B212B"], [1, "#5C93BF"]],
      };
    }
    return {
      text: "#14171A",
      muted: "#6C7682",
      grid: "rgba(20, 23, 26, 0.065)",
      axis: "#E2DFD7",
      zero: "#B9B3A6",
      hoverBg: "#FFFFFF",
      hoverBorder: "#C7C2B6",
      c1: "#1B435D",
      c2: "#1F6E5C",
      c3: "#B45309",
      c4: "#6B4E71",
      c5: "#A61C2B",
      c6: "#78828E",
      r0Fill: "rgba(22, 101, 52, 0.045)",
      r1Fill: "rgba(43, 91, 132, 0.055)",
      r2Fill: "rgba(166, 28, 43, 0.115)",
      ddFill: "rgba(166, 28, 43, 0.12)",
      fanOuter: "rgba(27, 67, 93, 0.10)",
      fanInner: "rgba(27, 67, 93, 0.22)",
      corrScale: [[0, "#A61C2B"], [0.5, "#F6F5F1"], [1, "#1B435D"]],
    };
  }

  // cree une specification de police monospace uniforme pour les ticks et etiquettes
  function monoFont(color, size = 10.5) {
    return color ? { family: "IBM Plex Mono", size, color } : { family: "IBM Plex Mono", size };
  }

  // construit un axe plotly coherent avec grille, police monospace et titre optionnel
  function makeAxis(p, { titleText, titleSize = 11, tickColor, tickSize = 10.5, ...rest } = {}) {
    const ax = { gridcolor: p.grid, tickfont: monoFont(tickColor || p.muted, tickSize), ...rest };
    if (titleText) ax.title = { text: titleText, font: { size: titleSize, color: p.muted } };
    return ax;
  }

  // construit un axe temporel ou ordinal epure sans grille verticale
  function timeAxis(p, opts = {}) {
    return makeAxis(p, { showgrid: false, showline: true, linecolor: p.axis, ...opts });
  }

  // cree une ligne de reference horizontale ou verticale sur un graphique plotly
  function refLine(dir, val, color, { dash = "dash", width = 1, ref = "y" } = {}) {
    if (dir === "h") {
      return { type: "line", xref: "paper", yref: ref, x0: 0, x1: 1, y0: val, y1: val, line: { color, width, dash } };
    }
    return { type: "line", xref: "x", yref: "paper", x0: val, x1: val, y0: 0, y1: 1, line: { color, width, dash } };
  }

  // centralise l'identite visuelle du meta-moteur adaptatif et des 5 moteurs
  function optSpecs(p) {
    return [
      { key: "adaptive", label: "Adaptatif", color: p.text, symbol: "star" },
      { key: "hrp", label: "HRP", color: p.c2, symbol: "circle" },
      { key: "bl_ml", label: "BL-ML", color: p.c3, symbol: "diamond" },
      { key: "min_cvar", label: "Min-CVaR", color: p.c5, symbol: "square" },
      { key: "erc", label: "ERC", color: p.c4, symbol: "triangle-up" },
      { key: "markowitz", label: "Markowitz", color: p.c1, symbol: "cross" },
    ];
  }

  // construit le layout de base sobre commun a tous les graphiques
  function baseLayout(p, extra = {}) {
    return Object.assign(
      {
        paper_bgcolor: "rgba(0,0,0,0)",
        plot_bgcolor: "rgba(0,0,0,0)",
        font: { family: "IBM Plex Sans, -apple-system, sans-serif", size: 11.5, color: p.text },
        margin: { t: 28, r: 16, b: 34, l: 50 },
        hovermode: "x unified",
        hoverlabel: {
          bgcolor: p.hoverBg,
          bordercolor: p.hoverBorder,
          font: { family: "IBM Plex Mono, monospace", size: 11, color: p.text },
        },
        legend: {
          orientation: "h",
          x: 0,
          y: 1.08,
          xanchor: "left",
          bgcolor: "rgba(0,0,0,0)",
          font: { size: 11, color: p.muted },
        },
      },
      extra
    );
  }

  // construit un layout commun pour les graphiques en barres groupees par actif
  function groupedBarLayout(p) {
    return baseLayout(p, {
      barmode: "group",
      margin: { t: 28, r: 12, b: 32, l: 44 },
      xaxis: makeAxis(p, { showgrid: false, tickColor: p.text, tickSize: 11 }),
      yaxis: makeAxis(p, { ticksuffix: "%" }),
    });
  }

  // construit une trace heatmap annotee reutilisee pour la correlation et la surface put
  function heatmapTrace(p, x, y, z, text, hovertemplate, extra = {}) {
    return {
      type: "heatmap",
      x,
      y,
      z,
      colorscale: p.corrScale,
      text,
      texttemplate: "%{text}",
      textfont: monoFont(null, 10.5),
      showscale: false,
      hovertemplate,
      ...extra,
    };
  }

  // rend un graphique plotly avec la configuration interactive standard
  function plot(elId, traces, layout) {
    Plotly.react(elId, traces, layout, CONFIG);
  }

  // regroupe les dates consecutives d'un meme regime en bandes verticales nber
  function regimeShapes(dates, regimes, p, yref = "y domain") {
    const fills = { 0: p.r0Fill, 1: p.r1Fill, 2: p.r2Fill };
    const shapes = [];
    if (!dates.length) return shapes;
    let start = 0;
    for (let i = 1; i <= dates.length; i++) {
      if (i === dates.length || regimes[i] !== regimes[start]) {
        const reg = regimes[start];
        if (fills[reg]) {
          shapes.push({
            type: "rect",
            xref: "x",
            yref,
            x0: dates[start],
            x1: dates[Math.min(i, dates.length - 1)],
            y0: 0,
            y1: 1,
            fillcolor: fills[reg],
            line: { width: 0 },
            layer: "below",
          });
        }
        start = i;
      }
    }
    return shapes;
  }

  // trace le prix spy sur bandes nber + probabilites calibrees en 2 sous-panneaux
  function renderRegimes(elId, data, lang, zoomMonths = 0) {
    const p = palette();
    const s = data.ml.series;
    const t = window.APP_I18N[lang];
    const idx0 = zoomMonths > 0 && s.dates.length > 20 ? Math.max(0, s.dates.length - zoomMonths * 21) : 0;
    const dates = s.dates.slice(idx0);
    const spy = s.spy.slice(idx0);
    const regs = s.pred_regime.slice(idx0);

    const probSpecs = [
      { key: "p0", name: t.reg_0_short, line: { color: p.c2, width: 1.4 } },
      { key: "p1", name: t.reg_1_short, line: { color: p.c1, width: 1.2, dash: "dot" } },
      { key: "p2", name: t.reg_2_short, line: { color: p.c5, width: 1.5 } },
    ];
    const traces = [
      {
        x: dates, y: spy, type: "scatter", mode: "lines", name: "SPY ($)",
        line: { color: p.c1, width: 1.9 }, yaxis: "y",
        hovertemplate: "SPY: $%{y:.2f}<extra></extra>",
      },
      ...probSpecs.map((ps) => ({
        x: dates,
        y: s[ps.key].slice(idx0).map((v) => +(v * 100).toFixed(1)),
        type: "scatter",
        mode: "lines",
        name: ps.name,
        line: ps.line,
        yaxis: "y2",
        hovertemplate: `${ps.name}: %{y:.1f}%<extra></extra>`,
      })),
    ];

    const shapes = [
      ...regimeShapes(dates, regs, p, "y domain"),
      refLine("h", 50, p.zero, { dash: "dot", ref: "y2" }),
    ];

    const layout = baseLayout(p, {
      margin: { t: 28, r: 16, b: 30, l: 52 },
      shapes,
      xaxis: timeAxis(p),
      yaxis: makeAxis(p, { domain: [0.34, 1.0], tickprefix: "$" }),
      yaxis2: makeAxis(p, { domain: [0.0, 0.26], range: [0, 102], ticksuffix: "%", tickSize: 10 }),
    });
    plot(elId, traces, layout);
  }

  // trace l'importance des 14 premiers facteurs mda en barres monochromes sobres
  function renderFeatureImportance(elId, data) {
    const p = palette();
    const items = data.ml.feature_importance.slice(-14);
    const trace = {
      type: "bar",
      orientation: "h",
      x: items.map((d) => d.importance_pct),
      y: items.map((d) => d.feature),
      marker: { color: p.c1 },
      text: items.map((d) => `${d.importance_pct.toFixed(1)}%`),
      textposition: "outside",
      textfont: monoFont(p.muted, 10.5),
      hovertemplate: "%{y}: %{x:.2f}%<extra></extra>",
    };
    const maxX = Math.max(...items.map((d) => d.importance_pct), 5) * 1.24;
    const layout = baseLayout(p, {
      hovermode: "closest",
      showlegend: false,
      margin: { t: 10, r: 38, b: 28, l: 132 },
      xaxis: makeAxis(p, { range: [0, maxX], ticksuffix: "%", tickSize: 10 }),
      yaxis: makeAxis(p, { showgrid: false, tickColor: p.text }),
    });
    plot(elId, [trace], layout);
  }

  // trace la courbe de fiabilite (calibration probabiliste) face a la diagonale parfaite
  function renderCalibration(elId, data, lang) {
    const p = palette();
    const cc = data.ml.calibration_curve;
    const traces = [
      {
        x: [0, 100], y: [0, 100], mode: "lines", name: "Ideal",
        line: { color: p.zero, width: 1.2, dash: "dash" }, hoverinfo: "skip",
      },
      {
        x: cc.pred_prob.map((v) => +(v * 100).toFixed(1)),
        y: cc.obs_freq.map((v) => +(v * 100).toFixed(1)),
        mode: "lines+markers",
        name: "OOS",
        line: { color: p.c1, width: 2 },
        marker: { size: 6, color: p.c1 },
        hovertemplate: `${lang === "FR" ? "Prédit" : "Predicted"}: %{x:.1f}%<br>${lang === "FR" ? "Observé" : "Observed"}: %{y:.1f}%<extra></extra>`,
      },
    ];
    const layout = baseLayout(p, {
      hovermode: "closest",
      showlegend: false,
      margin: { t: 8, r: 10, b: 34, l: 42 },
      xaxis: makeAxis(p, { range: [0, 100], ticksuffix: "%", tickSize: 10, titleText: lang === "FR" ? "Prob. prédite" : "Predicted prob.", titleSize: 10.5 }),
      yaxis: makeAxis(p, { range: [0, 100], ticksuffix: "%", tickSize: 10 }),
    });
    plot(elId, traces, layout);
  }

  // trace la frontiere efficiente et positionne les 5 moteurs et les actifs individuels
  function renderFrontier(elId, data, mode, activeOpt, lang) {
    const p = palette();
    const ef = data.portfolio.efficient_frontier;
    const opts = data.portfolio.optimizers;

    const traces = [
      {
        x: ef.vols, y: ef.rets, mode: "lines",
        name: lang === "FR" ? "Frontière LW" : "LW Frontier",
        line: { color: p.zero, width: 1.6 },
        hovertemplate: "Vol: %{x:.2f}% · Ret: %{y:.2f}%<extra></extra>",
      },
      {
        x: ef.assets.map((a) => a.vol_pct),
        y: ef.assets.map((a) => a.ret_pct),
        text: ef.assets.map((a) => a.symbol),
        mode: "markers+text",
        textposition: "top center",
        textfont: monoFont(p.muted, 10),
        name: lang === "FR" ? "Actifs" : "Assets",
        marker: { size: 6, color: p.muted, opacity: 0.7 },
        hovertemplate: "<b>%{text}</b><br>Vol: %{x:.2f}% · Ret: %{y:.2f}%<extra></extra>",
      },
    ];

    optSpecs(p).forEach(({ key, label, color, symbol }) => {
      if (!opts[key]) return;
      const st = opts[key][mode];
      traces.push({
        x: [st.exp_vol_pct],
        y: [st.exp_return_pct],
        mode: "markers",
        name: label,
        marker: {
          size: key === activeOpt ? 13 : 9,
          color,
          symbol,
          line: { width: key === activeOpt ? 2 : 1, color: p.hoverBg },
        },
        hovertemplate: `<b>${label}</b><br>Vol: %{x:.2f}% · Ret: %{y:.2f}% · Sharpe: ${st.exp_sharpe}<extra></extra>`,
      });
    });

    const layout = baseLayout(p, {
      hovermode: "closest",
      margin: { t: 28, r: 16, b: 40, l: 50 },
      xaxis: makeAxis(p, { ticksuffix: "%", titleText: lang === "FR" ? "Volatilité annualisée (%)" : "Annualized Volatility (%)" }),
      yaxis: makeAxis(p, { ticksuffix: "%", titleText: lang === "FR" ? "Rendement attendu (%)" : "Expected Return (%)" }),
    });
    plot(elId, traces, layout);
  }

  // compare les poids des 5 moteurs par barres groupees (jamais de camembert)
  function renderAllocCompare(elId, data, mode) {
    const p = palette();
    const syms = data.portfolio.symbols;
    const opts = data.portfolio.optimizers;
    const traces = optSpecs(p).map(({ key, label, color }) => ({
      type: "bar",
      name: label,
      x: syms,
      y: syms.map((s) => +((opts[key][mode].weights[s] || 0) * 100).toFixed(1)),
      marker: { color },
      hovertemplate: `${label} · %{x}: %{y:.1f}%<extra></extra>`,
    }));
    plot(elId, traces, groupedBarLayout(p));
  }

  // compare capital alloue vs contribution volatilite et contribution cvar 95%
  function renderRiskContrib(elId, data, optKey, mode, lang) {
    const p = palette();
    const syms = data.portfolio.symbols;
    const st = data.portfolio.optimizers[optKey][mode];
    const barSpecs = [
      { field: "weights", name: lang === "FR" ? "Poids capital" : "Capital Weight", color: p.c1 },
      { field: "risk_contrib_vol", name: lang === "FR" ? "Contrib. Vol" : "Vol Risk Share", color: p.c3 },
      { field: "risk_contrib_cvar", name: lang === "FR" ? "Contrib. CVaR 95%" : "95% CVaR Share", color: p.c5 },
    ];
    const traces = barSpecs.map(({ field, name, color }) => ({
      type: "bar",
      name,
      x: syms,
      y: syms.map((s) => +((st[field][s] || 0) * 100).toFixed(1)),
      marker: { color },
    }));
    plot(elId, traces, groupedBarLayout(p));
  }

  // affiche la matrice de correlation ledoit-wolf en heatmap sobre
  function renderCorrelation(elId, data) {
    const p = palette();
    const corr = data.portfolio.correlation;
    const text = corr.matrix.map((row) => row.map((v) => v.toFixed(2)));
    const trace = heatmapTrace(p, corr.symbols, corr.symbols, corr.matrix, text, "%{y} / %{x}: %{z:.2f}<extra></extra>", {
      zmin: -1,
      zmax: 1,
    });
    const layout = baseLayout(p, {
      hovermode: "closest",
      margin: { t: 10, r: 10, b: 32, l: 46 },
      xaxis: makeAxis(p, { showgrid: false, tickColor: p.text, side: "bottom" }),
      yaxis: makeAxis(p, { showgrid: false, tickColor: p.text, autorange: "reversed" }),
    });
    plot(elId, [trace], layout);
  }

  // trace la courbe de richesse et le drawdown sous l'eau synchronises
  function renderBacktest(elId, data, visibleKeys, scaleType, lang) {
    const p = palette();
    const t = window.APP_I18N[lang];
    const bt = data.backtest;
    const styleMap = {
      active_engine: { color: p.c1, width: 2.3, dash: "solid" },
      bench_60_40: { color: p.c6, width: 1.5, dash: "dash" },
      bench_spy: { color: p.c6, width: 1.3, dash: "dot" },
    };
    optSpecs(p).forEach(({ key, color }) => {
      styleMap[key] = { color, width: key === "markowitz" ? 1.4 : 1.55, dash: key === "markowitz" ? "dashdot" : "solid" };
    });

    const traces = [];
    visibleKeys.forEach((k) => {
      const ser = bt.series[k];
      if (!ser) return;
      const label = t[`strat_${k}`] || k;
      traces.push({
        x: bt.dates, y: ser.wealth, type: "scatter", mode: "lines", name: label,
        line: styleMap[k] || { color: p.c6, width: 1.4, dash: "solid" }, yaxis: "y",
        hovertemplate: `${label}: %{y:.1f}<extra></extra>`,
      });
    });

    const act = bt.series.active_engine;
    const spy = bt.series.bench_spy;
    traces.push({
      x: bt.dates, y: act.drawdown, type: "scatter", mode: "lines",
      name: lang === "FR" ? "DD Moteur actif" : "Active DD",
      line: { color: p.c5, width: 1.5 }, fill: "tozeroy", fillcolor: p.ddFill,
      yaxis: "y2", showlegend: false,
      hovertemplate: "DD Active: %{y:.2f}%<extra></extra>",
    });
    if (spy) {
      traces.push({
        x: bt.dates, y: spy.drawdown, type: "scatter", mode: "lines",
        name: "DD SPY", line: { color: p.c6, width: 1.1, dash: "dot" },
        yaxis: "y2", showlegend: false,
        hovertemplate: "DD SPY: %{y:.2f}%<extra></extra>",
      });
    }

    const layout = baseLayout(p, {
      margin: { t: 28, r: 16, b: 30, l: 52 },
      xaxis: timeAxis(p),
      yaxis: makeAxis(p, { domain: [0.33, 1.0], type: scaleType }),
      yaxis2: makeAxis(p, { domain: [0.0, 0.25], ticksuffix: "%", tickSize: 10, zeroline: true, zerolinecolor: p.zero }),
    });
    plot(elId, traces, layout);
  }

  // trace le sharpe glissant sur 63 seances du moteur actif
  function renderRollingSharpe(elId, data) {
    const p = palette();
    const bt = data.backtest;
    const traces = [
      {
        x: bt.dates, y: bt.series.active_engine.rolling_sharpe, type: "scatter", mode: "lines",
        name: "Sharpe 63j", line: { color: p.c1, width: 1.8 },
        hovertemplate: "Sharpe 63d: %{y:.2f}<extra></extra>",
      },
    ];
    const layout = baseLayout(p, {
      showlegend: false,
      margin: { t: 10, r: 14, b: 30, l: 42 },
      shapes: [refLine("h", 0, p.zero)],
      xaxis: timeAxis(p, { tickSize: 10 }),
      yaxis: makeAxis(p, { tickSize: 10 }),
    });
    plot(elId, traces, layout);
  }

  // trace le turnover par rebalancement et le cout cumule des frictions en bps
  function renderTurnover(elId, data, lang) {
    const p = palette();
    const bt = data.backtest;
    const act = bt.series.active_engine;
    const traces = [
      {
        x: bt.dates, y: act.turnover, type: "bar",
        name: "Turnover (%)", marker: { color: p.c3, opacity: 0.72 }, yaxis: "y",
        hovertemplate: "Turnover: %{y:.1f}%<extra></extra>",
      },
      {
        x: bt.dates, y: act.cum_friction_bps, type: "scatter", mode: "lines",
        name: lang === "FR" ? "Frictions cumulées (bps)" : "Cum. Friction (bps)",
        line: { color: p.c5, width: 1.8 }, yaxis: "y2",
        hovertemplate: "Cum. cost: %{y:.1f} bps<extra></extra>",
      },
    ];
    const layout = baseLayout(p, {
      margin: { t: 28, r: 46, b: 30, l: 44 },
      xaxis: timeAxis(p, { tickSize: 10 }),
      yaxis: makeAxis(p, { ticksuffix: "%", tickSize: 10 }),
      yaxis2: makeAxis(p, { overlaying: "y", side: "right", showgrid: false, ticksuffix: " bps", tickColor: p.c5, tickSize: 10 }),
    });
    plot(elId, traces, layout);
  }

  // trace la comparaison historique portefeuille couvert put bsm-skew vs spy brut
  function renderOptionsSim(elId, data, lang) {
    const p = palette();
    const sim = data.options.hedge_sim;
    const flags = sim.active_flags.map((f) => (f ? 2 : -1));
    const traces = [
      {
        x: sim.dates, y: sim.hedged, type: "scatter", mode: "lines",
        name: lang === "FR" ? "Couvert Put BSM-Skew" : "BSM-Skew Put Hedged",
        line: { color: p.c1, width: 2.1 },
      },
      {
        x: sim.dates, y: sim.unhedged, type: "scatter", mode: "lines",
        name: lang === "FR" ? "SPY non couvert" : "Unhedged SPY",
        line: { color: p.c6, width: 1.5, dash: "dot" },
      },
    ];
    const layout = baseLayout(p, {
      shapes: regimeShapes(sim.dates, flags, p, "paper"),
      margin: { t: 28, r: 14, b: 30, l: 48 },
      xaxis: timeAxis(p, { tickSize: 10 }),
      yaxis: makeAxis(p),
    });
    plot(elId, traces, layout);
  }

  // trace le profil de payoff ou la heatmap spot x volatilite
  function renderPayoffOrSurface(elId, data, mode, lang) {
    const p = palette();
    const pf = data.options.payoff;
    if (mode === "surface") {
      const surf = pf.surface;
      const text = surf.put_pnl_pct_spot.map((r) => r.map((v) => `${v >= 0 ? "+" : ""}${v.toFixed(1)}%`));
      const trace = heatmapTrace(p, surf.spot_shocks, surf.vol_levels, surf.put_pnl_pct_spot, text, "Spot %{x} · Vol %{y}: %{z:+.2f}%<extra></extra>");
      const layout = baseLayout(p, {
        hovermode: "closest",
        margin: { t: 12, r: 12, b: 38, l: 50 },
        xaxis: makeAxis(p, { showgrid: false, tickColor: p.text, titleText: "Spot Shock" }),
        yaxis: makeAxis(p, { showgrid: false, tickColor: p.text, titleText: "ATM Vol" }),
      });
      plot(elId, [trace], layout);
      return;
    }

    const traces = [
      { x: pf.shocks_pct, y: pf.unhedged_pnl_pct, type: "scatter", mode: "lines", name: lang === "FR" ? "Nu (Spot)" : "Unhedged", line: { color: p.c6, width: 1.4, dash: "dot" } },
      { x: pf.shocks_pct, y: pf.hedged_expiry_pct, type: "scatter", mode: "lines", name: lang === "FR" ? "Couvert (Échéance)" : "Hedged (Expiry)", line: { color: p.c1, width: 2.0 } },
      { x: pf.shocks_pct, y: pf.hedged_midlife_pct, type: "scatter", mode: "lines", name: lang === "FR" ? "Couvert (Mi-vie + Vol)" : "Hedged (Mid-life + Vol)", line: { color: p.c2, width: 1.8, dash: "dash" } },
    ];
    const layout = baseLayout(p, {
      margin: { t: 28, r: 14, b: 38, l: 48 },
      xaxis: makeAxis(p, { ticksuffix: "%", zeroline: true, zerolinecolor: p.zero, titleText: lang === "FR" ? "Choc Spot (%)" : "Spot Shock (%)" }),
      yaxis: makeAxis(p, { ticksuffix: "%", zeroline: true, zerolinecolor: p.zero, titleText: "P&L (%)" }),
    });
    plot(elId, traces, layout);
  }

  // trace le fan chart monte carlo markovien 63j ou la distribution var/cvar
  function renderMonteCarlo(elId, data, mode, lang) {
    const p = palette();
    const rl = data.risk_lab;
    if (mode === "dist") {
      const dist = rl.distribution;
      const ms = rl.mc_summary;
      const traces = [
        {
          x: dist.bins_pct, y: dist.density_unhedged, type: "scatter", mode: "lines",
          name: lang === "FR" ? "Portefeuille nu" : "Unhedged",
          line: { color: p.c5, width: 1.8 }, fill: "tozeroy", fillcolor: p.ddFill,
        },
        {
          x: dist.bins_pct, y: dist.density_hedged, type: "scatter", mode: "lines",
          name: lang === "FR" ? "Couvert Put BSM" : "Put Hedged",
          line: { color: p.c1, width: 2.0 },
        },
      ];
      const shapes = [
        refLine("v", -ms.var_95_unhedged, p.c3, { dash: "dash", width: 1.3 }),
        refLine("v", -ms.cvar_95_unhedged, p.c5, { dash: "dot", width: 1.5 }),
      ];
      const annotations = [
        { x: -ms.var_95_unhedged, y: 0.96, yref: "paper", text: `VaR95 -${ms.var_95_unhedged}%`, showarrow: false, font: monoFont(p.c3, 10), xanchor: "right" },
        { x: -ms.cvar_95_unhedged, y: 0.84, yref: "paper", text: `CVaR95 -${ms.cvar_95_unhedged}%`, showarrow: false, font: monoFont(p.c5, 10), xanchor: "right" },
      ];
      const layout = baseLayout(p, {
        shapes,
        annotations,
        margin: { t: 28, r: 14, b: 38, l: 44 },
        xaxis: makeAxis(p, { ticksuffix: "%", titleText: lang === "FR" ? "Rendement 63j (%)" : "63d Return (%)" }),
        yaxis: makeAxis(p, { showticklabels: false }),
      });
      plot(elId, traces, layout);
      return;
    }

    const days = rl.days_axis;
    const fu = rl.fan_unhedged;
    const fh = rl.fan_hedged;
    const traces = [
      { x: days, y: fu.p95, type: "scatter", mode: "lines", line: { width: 0 }, showlegend: false, hoverinfo: "skip" },
      { x: days, y: fu.p5, type: "scatter", mode: "lines", line: { width: 0 }, fill: "tonexty", fillcolor: p.fanOuter, name: "P5–P95 (Nu)", hovertemplate: "P5 Nu: %{y:.1f}<extra></extra>" },
      { x: days, y: fu.p75, type: "scatter", mode: "lines", line: { width: 0 }, showlegend: false, hoverinfo: "skip" },
      { x: days, y: fu.p25, type: "scatter", mode: "lines", line: { width: 0 }, fill: "tonexty", fillcolor: p.fanInner, name: "P25–P75", hovertemplate: "P25 Nu: %{y:.1f}<extra></extra>" },
      { x: days, y: fu.p50, type: "scatter", mode: "lines", name: lang === "FR" ? "Médiane Nu" : "Unhedged P50", line: { color: p.c1, width: 2.0 } },
      { x: days, y: fh.p5, type: "scatter", mode: "lines", name: lang === "FR" ? "Queue P5 Couvert Put" : "Hedged Tail P5", line: { color: p.c2, width: 2.0, dash: "dash" } },
      { x: days, y: fu.p5, type: "scatter", mode: "lines", name: lang === "FR" ? "Queue P5 Nu" : "Unhedged Tail P5", line: { color: p.c5, width: 1.5, dash: "dot" } },
    ];
    const layout = baseLayout(p, {
      margin: { t: 28, r: 14, b: 36, l: 48 },
      xaxis: timeAxis(p, { titleText: lang === "FR" ? "Horizon (séances)" : "Horizon (sessions)" }),
      yaxis: makeAxis(p),
    });
    plot(elId, traces, layout);
  }

  return {
    renderRegimes,
    renderFeatureImportance,
    renderCalibration,
    renderFrontier,
    renderAllocCompare,
    renderRiskContrib,
    renderCorrelation,
    renderBacktest,
    renderRollingSharpe,
    renderTurnover,
    renderOptionsSim,
    renderPayoffOrSurface,
    renderMonteCarlo,
  };
})();
