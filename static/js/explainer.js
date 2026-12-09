// vulgarisation pedagogique dynamique en fin de chaque vue, reliee aux vrais chiffres affiches
window.AppExplainer = (() => {
  // dictionnaire des 24 facteurs ml traduits en mots simples du quotidien
  const FEATURE_EXPLAIN = {
    dist_sma50: {
      fr: "l'écart du prix par rapport à sa moyenne des 50 derniers jours (~2 mois) — comme un élastique qui montre si la Bourse s'est envolée ou a décroché de son rythme récent",
      en: "the gap between today's price and its 50-day (~2-month) average — like a rubber band showing if stocks stretched too far from their recent pace",
    },
    dist_sma200: {
      fr: "l'écart par rapport à la moyenne des 200 derniers jours (~1 an), la grande tendance de fond du marché",
      en: "the distance from the 200-day (~1-year) average, the market's long-term trend line",
    },
    ratio_sma50_200: {
      fr: "la comparaison entre la tendance récente (50j) et la tendance longue (200j), qui indique si le vent est en train de tourner",
      en: "the comparison between the 50-day short trend and 200-day long trend, signaling whether the wind is shifting",
    },
    mom_vol_5d: {
      fr: "l'élan du marché sur 5 jours corrigé de son agitation habituelle",
      en: "the 5-day price momentum adjusted for normal daily choppiness",
    },
    mom_vol_21d: {
      fr: "l'élan du marché sur 1 mois corrigé de ses secousses habituelles (savoir si ça accélère vraiment ou si ça vibre juste)",
      en: "the 1-month market speed adjusted for normal bumpiness",
    },
    mom_vol_63d: {
      fr: "l'élan du marché sur 3 mois rapporté à sa volatilité — mesure la solidité d'une hausse ou d'une baisse",
      en: "the 3-month market momentum scaled by volatility — measuring how steady a move really is",
    },
    mom_vol_126d: {
      fr: "l'élan du marché sur 6 mois corrigé des secousses habituelles",
      en: "the 6-month volatility-adjusted trend strength",
    },
    rsi_14: {
      fr: "le thermomètre d'essoufflement sur 14 jours (RSI), qui repère quand acheteurs ou vendeurs ont poussé trop fort trop vite",
      en: "the 14-day overheating gauge (RSI), spotting when buyers or sellers pushed too far too fast",
    },
    dd_63d: {
      fr: "la baisse actuelle par rapport au plus haut des 3 derniers mois — mesure la profondeur d'un trou d'air en cours",
      en: "the current drop from the 3-month peak — measuring how deep a pullback is right now",
    },
    dd_252d: {
      fr: "la baisse actuelle par rapport au sommet de l'année écoulée",
      en: "the current decline from the 1-year high",
    },
    vol_21d: {
      fr: "l'ampleur des secousses quotidiennes sur le dernier mois (la taille des montagnes russes)",
      en: "the size of daily price swings over the past month (how bumpy the ride is)",
    },
    vol_ratio_10_63: {
      fr: "l'accélération de la nervosité (agitation des 10 derniers jours face aux 3 derniers mois — repère une mer qui se creuse soudain)",
      en: "a sudden jump in choppiness (last 10 days vs last 3 months — spotting a calm sea turning rough)",
    },
    downside_vol_share: {
      fr: "la part des secousses qui provient uniquement des journées de baisse, et non des rebonds",
      en: "the share of turbulence coming specifically from down days rather than rallies",
    },
    skew_63d: {
      fr: "l'asymétrie des variations sur 3 mois — repère si les grosses surprises récentes sont surtout des chutes brutales",
      en: "3-month return asymmetry — checking whether big recent surprises are mostly sharp drops",
    },
    kurt_63d: {
      fr: "la fréquence des journées extrêmes sur 3 mois (mouvements anormalement violents)",
      en: "how often extreme outlier days occurred over the past 3 months",
    },
    vix_zscore_126: {
      fr: "le niveau de peur du marché (indice VIX) comparé à sa norme des 6 derniers mois",
      en: "the market fear gauge (VIX) compared to its 6-month normal range",
    },
    vix_stretch_20: {
      fr: "un bond soudain de l'indice de peur (VIX) par rapport au mois écoulé",
      en: "a sudden spike in the VIX fear gauge compared to the past month",
    },
    vrp_spread: {
      fr: "la prime d'assurance du marché (l'écart entre la peur anticipée par le VIX et les secousses réelles)",
      en: "the volatility insurance premium (gap between VIX fear and actual swings)",
    },
    vix_chg_5d: {
      fr: "la montée ou détente rapide de la peur (VIX) sur les 5 derniers jours",
      en: "the 5-day surge or drop in the VIX fear gauge",
    },
    autocorr_1_42d: {
      fr: "la persistance d'un jour sur l'autre (si une hausse ou une baisse a tendance à continuer le lendemain)",
      en: "day-to-day persistence (whether up or down days tend to repeat the next day)",
    },
    variance_ratio_5d: {
      fr: "la régularité du trajet sur 5 jours (tendance propre en ligne droite vs allers-retours nerveux)",
      en: "5-day path smoothness (steady trend vs choppy back-and-forth)",
    },
    spy_tlt_mom_21d: {
      fr: "le match sur 1 mois entre actions américaines (SPY) et obligations d'État (TLT) — montre si l'argent fuit vers la sécurité",
      en: "the 1-month race between US stocks (SPY) and Treasury bonds (TLT) — showing if money is fleeing to safety",
    },
    spy_tlt_corr_63d: {
      fr: "le lien entre actions et obligations sur 3 mois — vérifie si les obligations amortissent encore les baisses boursières",
      en: "the 3-month link between stocks and bonds — checking whether bonds still cushion stock drops",
    },
    gld_spy_mom_21d: {
      fr: "le match sur 1 mois entre l'or (GLD) et les actions (SPY) — un signal classique de recherche de valeur refuge",
      en: "the 1-month race between gold (GLD) and stocks (SPY) — a classic flight-to-safety signal",
    },
    mean_pairwise_corr: {
      fr: "la tendance de tous les actifs à bouger ensemble — quand tout chute en même temps, la diversification protège moins",
      en: "the tendency of all assets to move together — when everything falls at once, diversification weakens",
    },
    absorption_ratio: {
      fr: "la fragilité globale du marché — mesure si tous les actifs sont tirés par une seule vague, comme des dominos trop serrés",
      en: "systemic fragility — measuring if one single shock drives every asset at once, like tightly packed dominoes",
    },
    cross_dispersion_21d: {
      fr: "l'écart de performance entre les actifs sur 1 mois (vivent-ils chacun leur vie ou marchent-ils tous au pas ?)",
      en: "the performance spread across assets over 1 month",
    },
  };

  // echappe tout texte dynamique avant insertion html (partage avec app.js)
  function escHtml(v) {
    return String(v ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  // met en valeur une valeur numerique dans une phrase simple
  const val = (v) => `<span class="explain-val">${escHtml(v)}</span>`;
  const pct1 = (x) => `${((x || 0) * 100).toFixed(1)}%`;
  const signed = (v, d = 0, s = "") => `${v >= 0 ? "+" : ""}${v.toFixed(d)}${s}`;

  // traduit un nom de feature technique en description accessible
  function describeFeature(name, lang) {
    const entry = FEATURE_EXPLAIN[name];
    if (entry) return lang === "FR" ? entry.fr : entry.en;
    return lang === "FR"
      ? "un indicateur statistique calculé uniquement sur l'historique passé du marché"
      : "a statistical market indicator computed strictly from past data";
  }

  // assemble une carte pedagogique repliable avec 4 fiches et un lien vers l'assistant ia
  function renderCard(slotId, lang, items) {
    const slot = document.getElementById(slotId);
    if (!slot) return;
    const title = lang === "FR" ? "Comprendre cette page simplement" : "In Plain English";
    const sub = lang === "FR"
      ? "Les graphiques et chiffres ci-dessus expliqués avec des mots de tous les jours"
      : "The charts and numbers above explained in everyday words";
    const cta = lang === "FR" ? "Une question sur un chiffre ? Ouvrir l'Assistant IA →" : "Have a question about a number? Open AI Assistant →";

    slot.innerHTML = `
      <details class="explain-card" open>
        <summary>
          <div class="explain-head">
            <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5">
              <path d="M2.5 3.5h4.2c.8 0 1.3.5 1.3 1.3v8.2c0-.6-.5-1.1-1.3-1.1H2.5V3.5Zm11 0H9.3c-.8 0-1.3.5-1.3 1.3v8.2c0-.6.5-1.1 1.3-1.1h4.2V3.5Z" stroke-linejoin="round"/>
            </svg>
            <div>
              <h2 class="explain-title">${title}</h2>
              <p class="explain-sub">${sub}</p>
            </div>
          </div>
          <span class="explain-chevron">›</span>
        </summary>
        <div class="explain-grid">
          ${items.map((it) => `<div class="explain-item"><h3>${it.title}</h3><p>${it.body}</p></div>`).join("")}
        </div>
        <div class="explain-footer">
          <button type="button" class="explain-ai-link">${cta}</button>
        </div>
      </details>
    `;

    const link = slot.querySelector(".explain-ai-link");
    if (link) {
      link.addEventListener("click", () => {
        if (window.AppAssistant) window.AppAssistant.open();
      });
    }
  }

  // genere les 4 explications simples de la vue 1 (regimes ml + facteur n1 mda oos)
  function renderRegimes(data, lang) {
    const ml = data.ml;
    const met = ml.metrics;
    const reg = ml.current_regime;
    const p0 = pct1(ml.last_probs.p0);
    const p1 = pct1(ml.last_probs.p1);
    const p2 = pct1(ml.last_probs.p2);
    const maxP = Math.max(ml.last_probs.p0, ml.last_probs.p1, ml.last_probs.p2) * 100;
    const actOpt = data.portfolio.optimizers[data.meta.optimizer_key].dynamic;
    const eqPct = actOpt.equity_share_pct.toFixed(0);
    const defPct = (100 - actOpt.equity_share_pct).toFixed(0);

    // trie par importance decroissante pour trouver le vrai n1 et n2
    const ranked = [...ml.feature_importance].sort((a, b) => b.importance_pct - a.importance_pct);
    const top1 = ranked[0] || { feature: "dist_sma50", importance_pct: 0 };
    const top2 = ranked[1] || { feature: "vol_21d", importance_pct: 0 };
    const stayPct = (ml.transition_matrix[reg][reg] * 100).toFixed(0);
    const soj = ml.sojourn_days;

    if (lang === "FR") {
      const weather = { 0: "Soleil (R0 · hausse calme)", 1: "Nuageux (R1 · hésitant)", 2: "Orage (R2 · stress élevé)" }[reg];
      const skillText = met.brier_skill_score > 0
        ? `positif (${val(signed(met.brier_skill_score * 100, 1, "%"))}), donc il fait mieux qu'une moyenne fixe`
        : `proche de zéro (${val(`${(met.brier_skill_score * 100).toFixed(1)}%`)}), ce qui incite à rester prudent sur ses signaux`;

      renderCard("explain-regimes", lang, [
        {
          title: "La météo actuelle du marché",
          body: `Imaginez un bulletin météo de la Bourse en 3 temps : soleil (R0), nuageux (R1) ou orage (R2). Aujourd'hui, le modèle lit ${val(weather)} avec ${val(`${maxP.toFixed(1)}%`)} de conviction (détail : R0 ${val(p0)}, R1 ${val(p1)}, R2 ${val(p2)}). En conséquence, le portefeuille vise ${val(`${eqPct}%`)} d'actions et ${val(`${defPct}%`)} d'actifs refuges.`,
        },
        {
          title: `Facteurs MDA OOS : pourquoi « ${escHtml(top1.feature)} » est n°1`,
          body: `Pour savoir quels indices comptent vraiment, on « cache » chaque indicateur un par un sur des jours jamais vus : plus le modèle se trompe sans lui, plus son score % monte. Ici, ${val(top1.feature)} arrive en tête (${val(`${top1.importance_pct.toFixed(1)}%`)}) : cela veut dire que ${describeFeature(top1.feature, "FR")} est l'indice qui aide le plus le modèle. En n°2, ${val(top2.feature)} (${val(`${top2.importance_pct.toFixed(1)}%`)}) suit : ${describeFeature(top2.feature, "FR")}.`,
        },
        {
          title: "Le modèle est-il fiable ? (Brier & Confusion)",
          body: `Un bon présentateur météo qui annonce 70 % de pluie doit avoir raison ~7 fois sur 10 : c'est la courbe de calibration (plus elle colle à la diagonale, mieux c'est). Sur ${val(`${met.n_oos_days} séances`)} jamais vues, il tombe juste ${val(pct1(met.accuracy))} du temps et repère ${val(pct1(met.crisis_recall))} des phases de crise. Son score Brier (${val(met.brier_score.toFixed(3))}, 0 = parfait) a un avantage ${skillText}.`,
        },
        {
          title: "Combien de temps dure chaque phase ? (Markov)",
          body: `La matrice de Markov regarde à quelle fréquence la météo change d'un jour au lendemain. Si le marché est dans son état actuel, il a ${val(`${stayPct}%`)} de chances d'y rester demain. En moyenne, une phase dure ${val(`${soj[0].toFixed(1)}j`)} en hausse, ${val(`${soj[1].toFixed(1)}j`)} en neutre et ${val(`${soj[2].toFixed(1)}j`)} en crise.`,
        },
      ]);
      return;
    }

    const weather = { 0: "Sunny (R0 · calm uptrend)", 1: "Cloudy (R1 · sideways)", 2: "Stormy (R2 · stress)" }[reg];
    const skillText = met.brier_skill_score > 0
      ? `positive (${val(signed(met.brier_skill_score * 100, 1, "%"))}), beating a fixed historical baseline`
      : `near zero (${val(`${(met.brier_skill_score * 100).toFixed(1)}%`)}), meaning signals should be treated cautiously`;

    renderCard("explain-regimes", lang, [
      {
        title: "Today's market weather",
        body: `Think of a 3-state stock weather forecast: sunny (R0), cloudy (R1), or stormy (R2). Today the model sees ${val(weather)} at ${val(`${maxP.toFixed(1)}%`)} probability (R0 ${val(p0)}, R1 ${val(p1)}, R2 ${val(p2)}). Accordingly, the portfolio leans ${val(`${eqPct}%`)} equities / ${val(`${defPct}%`)} defensive.`,
      },
      {
        title: `OOS MDA factors: why "${escHtml(top1.feature)}" ranks #1`,
        body: `To measure what truly helps, we scramble one indicator at a time on unseen days: the more accuracy drops, the higher its % rank. Here ${val(top1.feature)} is #1 (${val(`${top1.importance_pct.toFixed(1)}%`)}) — meaning ${describeFeature(top1.feature, "EN")} helps the model most. Runner-up is ${val(top2.feature)} (${val(`${top2.importance_pct.toFixed(1)}%`)}): ${describeFeature(top2.feature, "EN")}.`,
      },
      {
        title: "Can we trust these probabilities? (Brier & Confusion)",
        body: `When a forecaster says 70% chance of rain, it should rain about 7 out of 10 times — that is the calibration diagonal. Over ${val(`${met.n_oos_days} unseen days`)}, accuracy is ${val(pct1(met.accuracy))} and crisis recall is ${val(pct1(met.crisis_recall))}. The Brier score (${val(met.brier_score.toFixed(3))}, lower is better) shows skill ${skillText}.`,
      },
      {
        title: "How long does each regime last? (Markov)",
        body: `The Markov matrix measures how sticky regimes are from one day to the next. Today's regime has a ${val(`${stayPct}%`)} chance of persisting tomorrow. Average duration is ${val(`${soj[0].toFixed(1)}d`)} in Bull, ${val(`${soj[1].toFixed(1)}d`)} in Neutral, and ${val(`${soj[2].toFixed(1)}d`)} in Stress.`,
      },
    ]);
  }

  // genere les 4 explications simples de la vue 2 (portefeuille) selon le moteur clique
  function renderPortfolio(data, portOpt, portMode, lang) {
    const po = data.portfolio;
    const cur = po.optimizers[portOpt][portMode];
    const syms = po.symbols;
    const sortedW = [...syms].sort((a, b) => (cur.weights[b] || 0) - (cur.weights[a] || 0));
    const topW = sortedW[0];
    const sortedCvar = [...syms].sort((a, b) => (cur.risk_contrib_cvar[b] || 0) - (cur.risk_contrib_cvar[a] || 0));
    const topR = sortedCvar[0];
    const lowR = sortedCvar[sortedCvar.length - 1];

    // trouve la paire la plus correlee et la plus independante
    const cm = po.correlation.matrix;
    let maxPair = { a: syms[0], b: syms[0], v: -2 };
    let minPair = { a: syms[0], b: syms[0], v: 2 };
    for (let i = 0; i < syms.length; i++) {
      for (let j = i + 1; j < syms.length; j++) {
        if (cm[i][j] > maxPair.v) maxPair = { a: syms[i], b: syms[j], v: cm[i][j] };
        if (cm[i][j] < minPair.v) minPair = { a: syms[i], b: syms[j], v: cm[i][j] };
      }
    }

    const sortedBl = [...po.bl_views].sort((a, b) => b.tilt_bps - a.tilt_bps);
    const bestTilt = sortedBl[0];
    const tiltVal = `${bestTilt.symbol} ${signed(bestTilt.tilt_bps, 0, " bps")}`;
    const blend = po.adaptive_blend || { bl_ml: 0.34, hrp: 0.33, min_cvar: 0.33 };
    const sbCorr = po.stock_bond_corr;
    const sbShock = po.stock_bond_mode === "inflation_shock";

    if (lang === "FR") {
      const sbText = sbCorr === null || sbCorr === undefined
        ? "TLT n'étant pas sélectionné, le détecteur actions/obligations est inactif."
        : sbShock
          ? `Alerte choc taux (corrélation SPY/TLT = ${val(signed(sbCorr, 2))}) : les obligations longues chutent en même temps que les actions (comme en 2022), donc le moteur déplace automatiquement une grande part de TLT vers le cash court (SHY) et l'or (GLD).`
          : `Mode normal (corrélation SPY/TLT = ${val(signed(sbCorr, 2))}) : les obligations longues (TLT) jouent bien leur rôle d'amortisseur quand les actions baissent.`;

      renderCard("explain-portfolio", lang, [
        {
          title: "Comment votre panier est rempli aujourd'hui",
          body: `Avec le moteur ${val(portOpt.toUpperCase())} (${portMode === "dynamic" ? "ajusté à la météo IA" : "statique"}), l'actif principal est ${val(topW)} à ${val(pct1(cur.weights[topW]))}. Au total, ${val(`${cur.equity_share_pct.toFixed(0)}%`)} vont en actions et l'indice ENP vaut ${val(`${cur.enp.toFixed(1)} / ${syms.length}`)} — comme répartir votre argent sur environ ${val(cur.enp.toFixed(1))} vrais paniers indépendants.`,
        },
        {
          title: "Le Méta-moteur Adaptatif & le Dual Momentum",
          body: `Au lieu d'une seule recette figée, <b>Adaptatif</b> dose en ce moment ${val(`${(blend.bl_ml * 100).toFixed(0)}%`)} de <b>BL-ML</b> (qui utilise le <i>Dual Momentum</i> : privilégier les actifs qui montent sur 6 mois tout en écartant ceux qui rapportent moins que le cash SHY, plus fort coup de pouce : ${val(tiltVal)}), ${val(`${(blend.hrp * 100).toFixed(0)}%`)} de <b>HRP</b> (anti-doublons) et ${val(`${(blend.min_cvar * 100).toFixed(0)}%`)} de <b>Min-CVaR</b> (bouclier anti-krach).`,
        },
        {
          title: "Détecteur Actions / Obligations (SPY vs TLT) & Corrélations",
          body: `${sbText} Sur tout l'univers, ${val(`${maxPair.a}/${maxPair.b}`)} (${val(maxPair.v.toFixed(2))}) bougent presque ensemble, tandis que ${val(`${minPair.a}/${minPair.b}`)} (${val(minPair.v.toFixed(2))}) diversifient le mieux.`,
        },
        {
          title: "Euros placés vs Risque réel de krach (CVaR)",
          body: `Mettre 20 € dans un actif nerveux secoue bien plus que 20 € dans un actif calme. Ici, ${val(topR)} pèse ${val(pct1(cur.weights[topR]))} du capital mais génère ${val(pct1(cur.risk_contrib_cvar[topR]))} du risque extrême CVaR (contre ${val(lowR)} : ${val(pct1(cur.weights[lowR]))} pour ${val(pct1(cur.risk_contrib_cvar[lowR]))} du risque). Attendu : ${val(`${cur.exp_return_pct.toFixed(1)}%`)}/an pour ${val(`${cur.exp_vol_pct.toFixed(1)}%`)} de volatilité.`,
        },
      ]);
      return;
    }

    const sbTextEn = sbCorr === null || sbCorr === undefined
      ? "TLT is not in the active universe, so the stock-bond correlation guard is idle."
      : sbShock
        ? `Rate-shock alert (SPY/TLT corr = ${val(signed(sbCorr, 2))}): long bonds are falling alongside stocks (2022-style), so the engine shifts defensive weight out of TLT into short Treasuries (SHY) and gold (GLD).`
        : `Normal deflation hedge (SPY/TLT corr = ${val(signed(sbCorr, 2))}): long bonds (TLT) still cushion equity drawdowns.`;

    renderCard("explain-portfolio", lang, [
      {
        title: "How your basket is split today",
        body: `Under ${val(portOpt.toUpperCase())} (${escHtml(portMode)}), the largest holding is ${val(topW)} at ${val(pct1(cur.weights[topW]))}. Overall, ${val(`${cur.equity_share_pct.toFixed(0)}%`)} is in equities, with ENP ${val(`${cur.enp.toFixed(1)} / ${syms.length}`)} — roughly equivalent to ${val(cur.enp.toFixed(1))} equal-sized baskets.`,
      },
      {
        title: "Adaptive Meta-Engine & Dual Momentum",
        body: `Rather than relying on one static optimizer, <b>Adaptive</b> currently blends ${val(`${(blend.bl_ml * 100).toFixed(0)}%`)} <b>BL-ML</b> (using <i>Dual Momentum</i>: favoring 6-month winners while filtering out equities lagging cash SHY, top tilt: ${val(tiltVal)}), ${val(`${(blend.hrp * 100).toFixed(0)}%`)} <b>HRP</b> (cluster diversification), and ${val(`${(blend.min_cvar * 100).toFixed(0)}%`)} <b>Min-CVaR</b> (tail-risk shield).`,
      },
      {
        title: "Stock / Bond Guard (SPY vs TLT) & Correlations",
        body: `${sbTextEn} Across all assets, ${val(`${maxPair.a}/${maxPair.b}`)} (${val(maxPair.v.toFixed(2))}) move almost in lockstep, while ${val(`${minPair.a}/${minPair.b}`)} (${val(minPair.v.toFixed(2))}) offer the strongest diversification.`,
      },
      {
        title: "Money invested vs real crash risk (CVaR)",
        body: `Putting $20 in a volatile equity shakes the portfolio far more than $20 in short bills. Here ${val(topR)} holds ${val(pct1(cur.weights[topR]))} of capital yet drives ${val(pct1(cur.risk_contrib_cvar[topR]))} of 95% CVaR risk (vs ${val(lowR)}: ${val(pct1(cur.weights[lowR]))} for ${val(pct1(cur.risk_contrib_cvar[lowR]))}). Ex-ante: ${val(`${cur.exp_return_pct.toFixed(1)}%`)}/yr for ${val(`${cur.exp_vol_pct.toFixed(1)}%`)} vol.`,
      },
    ]);
  }

  // genere les 4 explications simples de la vue 3 (backtest)
  function renderBacktest(data, lang) {
    const bt = data.backtest;
    const act = bt.metrics.find((r) => r.key === "active_engine") || bt.metrics[0];
    const b60 = bt.metrics.find((r) => r.key === "bench_60_40") || act;
    const spy = bt.metrics.find((r) => r.key === "bench_spy") || act;
    const endAct = (100 + act.total_return).toFixed(1);
    const end60 = (100 + b60.total_return).toFixed(1);
    const endSpy = (100 + spy.total_return).toFixed(1);
    const trough = (100 + act.max_drawdown).toFixed(1);
    const costPer1k = (act.friction_bps / 10).toFixed(2);

    if (lang === "FR") {
      renderCard("explain-backtest", lang, [
        {
          title: "Que sont devenus 100 € placés au départ ?",
          body: `Du ${val(data.meta.effective_start)} au ${val(data.meta.end_date)}, 100 € placés sur le moteur actif deviennent ${val(`${endAct} €`)} (soit ${val(signed(act.cagr, 2, "%/an"))} net de frais), contre ${val(`${end60} €`)} sur un portefeuille classique 60/40 et ${val(`${endSpy} €`)} sur l'indice SPY seul.`,
        },
        {
          title: "La pire chute encaissée (Max Drawdown)",
          body: `Le drawdown mesure combien on perd temporairement depuis le dernier sommet — c'est la courbe rouge « sous l'eau ». Au pire moment, 100 € sur le moteur actif sont redescendus à ${val(`${trough} €`)} (${val(`${act.max_drawdown.toFixed(1)}%`)}), face à une baisse maximale de ${val(`${spy.max_drawdown.toFixed(1)}%`)} sur SPY seul.`,
        },
        {
          title: "Sharpe & DSR : vrai talent ou coup de chance ?",
          body: `Le ratio de Sharpe (${val(act.sharpe.toFixed(2))}) mesure le gain obtenu pour chaque dose de stress subie (au-dessus de 1,0 c'est solide). Le <b>DSR</b> (${val(`${act.dsr.toFixed(1)}%`)} sur ${val(`${bt.n_trials_dsr} essais`)}) corrige l'effet « chance » : plus on teste de réglages différents, plus le DSR exige de preuves avant de conclure que la stratégie est vraiment robuste.`,
        },
        {
          title: "Le poids réel des frais (Turnover)",
          body: `Changer de portefeuille tous les jours coûterait cher en courtage. Ici, la stratégie renouvelle ${val(`${act.turnover_ann.toFixed(0)}%`)} du portefeuille par an, ce qui coûte environ ${val(`${act.friction_bps.toFixed(1)} bps/an`)} — soit ${val(`${costPer1k} €`)} par an pour 1 000 € investis, grâce à la zone morte qui ignore les petits ajustements (< 4 %).`,
        },
      ]);
      return;
    }

    renderCard("explain-backtest", lang, [
      {
        title: "What happened to $100 invested at the start?",
        body: `From ${val(data.meta.effective_start)} to ${val(data.meta.end_date)}, $100 in the active engine became ${val(`$${endAct}`)} (${val(signed(act.cagr, 2, "%/yr"))} net of costs), compared with ${val(`$${end60}`)} in a classic 60/40 mix and ${val(`$${endSpy}`)} in SPY alone.`,
      },
      {
        title: "The worst drop along the way (Max Drawdown)",
        body: `Drawdown is the temporary drop from a previous peak — shown by the red underwater area. At its worst point, $100 in the active engine dipped to ${val(`$${trough}`)} (${val(`${act.max_drawdown.toFixed(1)}%`)}), compared to a ${val(`${spy.max_drawdown.toFixed(1)}%`)} worst drop in SPY alone.`,
      },
      {
        title: "Sharpe & DSR: genuine skill or lucky streak?",
        body: `Sharpe (${val(act.sharpe.toFixed(2))}) measures reward per unit of volatility stress (above 1.0 is strong). <b>DSR</b> (${val(`${act.dsr.toFixed(1)}%`)} across ${val(`${bt.n_trials_dsr} runs`)}) discounts luck: the more variations you test, the tougher DSR gets before crediting genuine edge.`,
      },
      {
        title: "How much trading costs really take (Turnover)",
        body: `Excessive trading eats returns. Here the engine turns over ${val(`${act.turnover_ann.toFixed(0)}%`)} per year, costing ${val(`${act.friction_bps.toFixed(1)} bps/yr`)} — roughly ${val(`$${costPer1k}`)} per year on every $1,000 invested, kept in check by the 4% no-trade buffer.`,
      },
    ]);
  }

  // genere les 4 explications simples de la vue 4 (options & stress-test)
  function renderHedging(data, lang) {
    const g = data.options.greeks;
    const sim = data.options.hedge_sim;
    const rl = data.risk_lab;
    const ms = rl.mc_summary;
    const worst = [...rl.macro_scenarios].sort((a, b) => a.unhedged_pct - b.unhedged_pct)[0];
    const topEuler = [...rl.euler_cvar].sort((a, b) => b.cvar_share_pct - a.cvar_share_pct)[0];
    const otmPct = Math.round(data.meta.otm_pct * 100);
    const worstLabel = window.appTr(lang, `sc_${worst.id}`);

    if (lang === "FR") {
      renderCard("explain-hedging", lang, [
        {
          title: "Le Put : une assurance anti-krach avec franchise",
          body: `Un Put OTM ${val(`${otmPct}%`)} fonctionne comme une assurance auto : tant que SPY ne chute pas sous la franchise (${val(`$${g.strike}`)}), il ne paie rien ; au-delà, il absorbe la chute. Il coûte ${val(`$${g.put_price.toFixed(2)}`)} (${val(`${g.put_cost_pct.toFixed(2)}%`)} du prix SPY) pour ${val(`${g.maturity_days}j`)}. En historique, il n'est activé que ${val(`${sim.active_pct_days}%`)} du temps (quand le stress monte), réduisant le pire krach de ${val(`${sim.max_dd_unhedged_pct.toFixed(1)}%`)} à ${val(`${sim.max_dd_hedged_pct.toFixed(1)}%`)}.`,
        },
        {
          title: "Les 4 « Grecques » sans jargon",
          body: `<b>Delta (${val(g.delta.toFixed(2))})</b> : si SPY baisse de 1 $, le Put gagne tout de suite ~${val(`$${Math.abs(g.delta).toFixed(2)}`)} · <b>Gamma (${val(g.gamma.toFixed(4))})</b> : plus la chute accélère, plus la protection grossit vite · <b>Thêta (${val(`${g.theta.toFixed(2)} $/j`)})</b> : l'usure quotidienne de l'assurance si rien ne bouge · <b>Véga (${val(`+$${g.vega.toFixed(2)}`)})</b> : bonus si la peur (VIX) grimpe de +1 point.`,
        },
        {
          title: "3 000 futurs simulés (Monte Carlo, VaR & CVaR)",
          body: `On simule 3 000 scénarios réalistes sur les 3 prochains mois (${val(`${rl.horizon_days}j`)}). Dans 95 % des cas (VaR 95 %), la perte reste sous ${val(`-${ms.var_95_unhedged}%`)} sans Put, et descend à ${val(`-${ms.var_95_hedged}%`)} avec Put. Dans les 1 % pires scénarios catastrophes (CVaR 99 %), la perte moyenne passe de ${val(`-${ms.cvar_99_unhedged}%`)} à ${val(`-${ms.cvar_99_hedged}%`)}.`,
        },
        {
          title: "Pire choc macro & actif le plus risqué",
          body: `Dans le scénario le plus sévère (${val(worstLabel)}), le portefeuille nu perdrait ${val(`${worst.unhedged_pct.toFixed(1)}%`)}, ramené à ${val(`${worst.hedged_pct.toFixed(1)}%`)} grâce au Put (coussin de ${val(signed(worst.protection_pct, 1, " pts"))}). Côté actifs, ${val(topEuler.symbol)} porte à lui seul ${val(`${topEuler.cvar_share_pct.toFixed(1)}%`)} du risque extrême à 3 mois.`,
        },
      ]);
      return;
    }

    renderCard("explain-hedging", lang, [
      {
        title: "A Put option: crash insurance with a deductible",
        body: `A ${val(`${otmPct}%`)} OTM Put works like car insurance: small dips above the ${val(`$${g.strike}`)} deductible aren't covered, while big crashes are absorbed. It costs ${val(`$${g.put_price.toFixed(2)}`)} (${val(`${g.put_cost_pct.toFixed(2)}%`)} of SPY) for ${val(`${g.maturity_days}d`)}. Historically it is active only ${val(`${sim.active_pct_days}%`)} of sessions, cutting max drawdown from ${val(`${sim.max_dd_unhedged_pct.toFixed(1)}%`)} to ${val(`${sim.max_dd_hedged_pct.toFixed(1)}%`)}.`,
      },
      {
        title: "The 4 Greeks in plain English",
        body: `<b>Delta (${val(g.delta.toFixed(2))})</b>: a $1 SPY drop adds ~${val(`$${Math.abs(g.delta).toFixed(2)}`)} right away · <b>Gamma (${val(g.gamma.toFixed(4))})</b>: protection accelerates as losses deepen · <b>Theta (${val(`$${g.theta.toFixed(2)}/d`)})</b>: daily time decay if markets stay flat · <b>Vega (${val(`+$${g.vega.toFixed(2)}`)})</b>: gain for each +1 point jump in fear (VIX).`,
      },
      {
        title: "3,000 simulated futures (Monte Carlo, VaR & CVaR)",
        body: `We simulate 3,000 realistic 3-month paths (${val(`${rl.horizon_days}d`)}). In 95% of futures (95% VaR), losses stay within ${val(`-${ms.var_95_unhedged}%`)} unhedged vs ${val(`-${ms.var_95_hedged}%`)} hedged. Across the worst 1% tail events (99% CVaR), average loss improves from ${val(`-${ms.cvar_99_unhedged}%`)} to ${val(`-${ms.cvar_99_hedged}%`)}.`,
      },
      {
        title: "Worst macro shock & main tail-risk driver",
        body: `Under the toughest stress test (${val(worstLabel)}), the unhedged portfolio drops ${val(`${worst.unhedged_pct.toFixed(1)}%`)} vs ${val(`${worst.hedged_pct.toFixed(1)}%`)} with the Put (${val(signed(worst.protection_pct, 1, " pts"))} cushion). By asset, ${val(topEuler.symbol)} drives ${val(`${topEuler.cvar_share_pct.toFixed(1)}%`)} of 3-month tail risk.`,
      },
    ]);
  }

  // genere les 4 explications simples de la vue 5 (methodologie)
  function renderMethodology(data, lang) {
    const m = data.meta;
    const met = data.ml.metrics;
    const src = m.is_demo ? "Markov Sim" : "Yahoo Finance";

    if (lang === "FR") {
      renderCard("explain-methodology", lang, [
        {
          title: "1. Ne jamais regarder le corrigé à l'avance",
          body: `Beaucoup d'outils financiers trichent sans le vouloir en utilisant des données futures. Ici, chaque décision du jour t ne connaît que le passé, avec une zone tampon de ${val("25 séances")} avant chaque test. Sur la source ${val(src)}, le modèle a été jugé sur ${val(`${met.n_oos_days} séances`)} totalement neuves.`,
        },
        {
          title: "2. Un curseur progressif, pas du « tout ou rien »",
          body: `Plutôt que de vendre 100 % des actions au moindre nuage, le moteur ${val(m.model_key.toUpperCase())} combiné à ${val(m.optimizer_key.toUpperCase())} fait glisser doucement la part d'actions selon les probabilités, puis ajuste l'exposition si la volatilité s'emballe.`,
        },
        {
          title: "3. Prévoir l'imprévu et payer l'assurance comptant",
          body: `En Bourse, les krachs sont plus violents qu'une courbe en cloche classique : nos simulations utilisent donc des lois Student-t à queues épaisses. Et l'option Put est payée directement sur le capital, sans levier caché.`,
        },
        {
          title: "4. Une boussole, pas une boule de cristal",
          body: `Même avec des frais simulés de ${val(`${m.fee_bps + m.slip_bps} bps`)} et un DSR corrigé des essais multiples, aucun algorithme ne prédit l'avenir avec certitude. Utilisez cet outil pour comprendre vos risques, jamais comme conseil financier automatique.`,
        },
      ]);
      return;
    }

    renderCard("explain-methodology", lang, [
      {
        title: "1. Never peek at the answer key",
        body: `Many finance tools accidentally leak future data. Here every decision on day t sees only past data, with a ${val("25-session")} purge buffer before every test. On ${val(src)}, the model was evaluated strictly across ${val(`${met.n_oos_days} unseen sessions`)}.`,
      },
      {
        title: "2. A smooth dimmer switch, not all-or-nothing",
        body: `Instead of dumping 100% of stocks at the first cloud, ${val(m.model_key.toUpperCase())} paired with ${val(m.optimizer_key.toUpperCase())} smoothly tilts equity exposure using calibrated probabilities and scales down when volatility spikes.`,
      },
      {
        title: "3. Plan for fat tails and pay insurance upfront",
        body: `Real crashes are sharper than a bell curve, so simulations use heavy-tailed Student-t shocks. Protective Puts are funded directly out of capital with zero hidden leverage.`,
      },
      {
        title: "4. A compass, not a crystal ball",
        body: `Even with ${val(`${m.fee_bps + m.slip_bps} bps`)} simulated trading costs and a multiple-testing DSR penalty, no model predicts the future with certainty. Use this workbench to understand risk, never as automated financial advice.`,
      },
    ]);
  }

  // met a jour d'un coup les 5 sections pedagogiques de l'application
  function renderAll(data, portOpt, portMode, lang) {
    renderRegimes(data, lang);
    renderPortfolio(data, portOpt, portMode, lang);
    renderBacktest(data, lang);
    renderHedging(data, lang);
    renderMethodology(data, lang);
  }

  return { escHtml, renderAll, renderPortfolio };
})();
