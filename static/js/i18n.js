// dictionnaire bilingue integral fr / en sans nom commercial ni onglet sql
window.APP_I18N = {
  FR: {
    app_brand: "Régimes & Portefeuille",
    app_title: "Régimes & Portefeuille — Analyse de marchés & allocation",
    nav_regimes: "Régimes ML",
    nav_portfolio: "Portefeuille",
    nav_backtest: "Backtest",
    nav_hedging: "Options & Stress",
    nav_methodology: "Méthodologie",
    btn_ai: "Assistant IA",
    param_feed: "Flux & Horizon",
    src_live: "Yahoo Finance",
    src_demo: "Markov Sim",
    param_universe: "Univers multi-actifs",
    param_ml: "Moteur Machine Learning",
    param_opt: "Optimiseur principal",
    param_adv: "Réglages avancés",
    param_cap: "Plafond par actif",
    param_vol_target: "Volatility targeting continu",
    param_fee: "Frais (bps)",
    param_slip: "Slippage (bps)",
    param_otm: "Put OTM",
    param_mat: "Maturité Put (jours)",
    btn_run: "Exécuter l'analyse",
    btn_clear_cache: "Vider le cache local",
    zoom_all: "Tout",
    v1_title: "Détection de régimes de marché",
    c_regime_chart: "SPY, régimes NBER & probabilités calibrées",
    c_regime_sub: "Walk-Forward expansif purgé (20j horizon + 5j embargo), live tail isolé",
    c_feat_imp: "Importance des facteurs (MDA OOS)",
    c_feat_sub: "Dégradation moyenne du Log-Loss par permutation hors-échantillon",
    c_calib: "Calibration & scores hors-échantillon",
    c_matrices: "Matrices du modèle",
    c_matrices_sub: "Précision hors-échantillon et persistance de Markov",
    tab_confusion: "Confusion (3×3)",
    tab_transition: "Transitions Markov",
    v2_title: "Optimisation & Allocation multi-actifs",
    v2_sub: "Méta-moteur adaptatif, détecteur de corrélation SPY/TLT et 5 moteurs comparés",
    opt_adaptive_short: "Adaptatif",
    sb_inflation: "Choc taux · Refuge SHY+GLD",
    sb_deflation: "Déflation · Refuge TLT+GLD",
    sb_neutral: "Corrélation SPY/TLT n/d",
    mode_dynamic: "Dynamique",
    mode_static: "Statique",
    c_frontier: "Frontière efficiente (Ledoit-Wolf)",
    c_frontier_sub: "Positionnement des 5 optimiseurs et des actifs individuels",
    c_cap_alloc: "Capital & Allocations",
    tab_cap_risk: "Capital vs Risque",
    tab_cmp_5: "Comparer 5 moteurs",
    c_port_details: "Analyses détaillées du portefeuille",
    tab_alloc_tbl: "Tableau 5 moteurs",
    tab_bl_views: "Vues Black-Litterman",
    tab_corr: "Corrélations",
    v3_title: "Backtest institutionnel causal",
    c_bt_wealth: "Trajectoire de richesse (Base 100) & Drawdown sous l'eau",
    c_bt_wealth_sub: "Rebalancement causal strict (données ≤ t-1), drift quotidien exact et frictions nettes",
    scale_lin: "Linéaire",
    c_bt_table: "Tableau comparatif & validation statistique (PSR / DSR)",
    c_bt_stability: "Stabilité & Coûts dans le temps",
    c_bt_stability_sub: "Suivi du Sharpe glissant et de l'impact cumulé des frais",
    tab_roll_sharpe: "Sharpe glissant (63j)",
    tab_turnover: "Turnover & Frictions",
    v4_title: "Options Black-Scholes-Merton & Risque Extrême",
    v4_sub: "Couverture Put auto-financée avec skew implicite, Monte Carlo markovien Student-t et stress macro",
    c_opt_sim: "Portefeuille couvert Put BSM-Skew vs SPY brut",
    c_opt_payoff: "Convexité & sensibilité Spot × Volatilité",
    c_opt_payoff_sub: "Repricing BSM avec dividende continu q et skew OTM",
    mode_payoff: "Payoff",
    mode_surface: "Surface",
    c_mc_fan: "Monte Carlo markovien Student-t (63j, 3 000 trajectoires)",
    mode_fan: "Fan Chart",
    mode_dist: "Distribution VaR",
    c_stress_panel: "Stress macro & Risque CVaR",
    tab_macro: "Scénarios macro",
    tab_euler: "Euler CVaR",
    v6_title: "Méthodologie quantitative & Gouvernance",
    v6_sub: "Architecture mathématique, garanties anti-look-ahead et limites académiques",
    legal_disclaimer: "Avertissement réglementaire (AMF / SEC) : outil de recherche quantitative à usage strictement analytique et pédagogique. Ne constitue pas un conseil en investissement.",
    ai_title: "Assistant IA",
    ai_send: "Envoyer",
    ai_placeholder: "Ex : le marché semble neutre, qu'est-ce que ça veut dire ?",
    ai_note: "Contexte temps réel · Clé API sécurisée côté serveur · Plafond 100 req/jour · Pas de conseil financier.",
    ai_ready: "Gemini connecté (serveur)",
    ai_unconfigured: "Clé GEMINI_API_KEY absente (secrets/)",
    ai_quota_tpl: "{rem}/{cap} req/j",
    ai_quota_exhausted: "0/{cap} · Limite du jour",
    ai_welcome: "Bonjour ! Je dispose de tout le contexte chiffré de votre analyse. Posez-moi par exemple : « Le marché a l'air plutôt neutre, qu'est-ce que cela veut dire ? » et je vous répondrai en détail simplement.",
    ai_setup_hint: "L'assistant n'est pas encore activé : copiez secrets/gemini_key.example.env en secrets/gemini_key.env, collez votre clé GEMINI_API_KEY dedans puis relancez python3 run.py. Ce fichier est bloqué par .gitignore et la clé reste strictement côté serveur.",
    ai_thinking: "Analyse en cours…",
    reg_0: "R0 · Expansion haussière",
    reg_1: "R1 · Neutre / Consolidation",
    reg_2: "R2 · Stress / Sell-off",
    reg_0_short: "R0 Bull",
    reg_1_short: "R1 Neutre",
    reg_2_short: "R2 Crise",
    reg_0_desc: "Tendance haussière, volatilité contenue.",
    reg_1_desc: "Marché sans direction franche.",
    reg_2_desc: "Risque de queue élevé, posture défensive.",
    kpi_regime: "Régime détecté",
    kpi_probs: "Probabilités calibrées",
    kpi_vix: "VIX & Référence SPY",
    kpi_calib: "Calibration OOS",
    kpi_posture: "Posture portefeuille",
    kpi_exp_ret: "Rendement attendu (ann.)",
    kpi_exp_vol: "Volatilité ex-ante",
    kpi_exp_sharpe: "Sharpe ex-ante",
    kpi_enp: "Diversification (ENP)",
    kpi_cagr: "CAGR net",
    kpi_sharpe: "Sharpe / DSR",
    kpi_mdd: "Max Drawdown",
    kpi_turn: "Turnover annualisé",
    kpi_fric: "Frictions (bps/an)",
    hedge_active: "Couverture Put active (P2 > 35%)",
    hedge_standby: "Couverture en veille (P2 ≤ 35%)",
    strat_active_engine: "Moteur actif",
    strat_adaptive: "Méta-moteur Adaptatif",
    strat_hrp: "HRP Dynamique",
    strat_bl_ml: "Black-Litterman ML",
    strat_min_cvar: "Min-CVaR LP",
    strat_erc: "ERC Risk Parity",
    strat_markowitz: "Markowitz LW+L2",
    strat_bench_60_40: "Benchmark 60/40",
    strat_bench_spy: "SPY Buy & Hold",
    sc_systemic_crash: "Crash systémique (-22% / VIX +24)",
    sc_rate_inflation_2022: "Choc taux & inflation 2022 (-18% / TLT -20%)",
    sc_flash_crash_5d: "Flash Crash 5j (-12% / VIX +20)",
    sc_reflation_rally: "Rallye reflation (+14% / TLT -6%)",
    toast_run_ok: "Analyse calculée et mise à jour.",
    toast_cache_cleared: "Cache local de prix vidé.",
    toast_csv: "Export CSV téléchargé.",
    clamped_msg: "Garantie anti-look-ahead : la date de début effective a été avancée au {eff} (première séance hors-échantillon après la fenêtre d'entraînement initiale et la purge de 25 séances).",
    metho_html: `
      <div class="metho-prose">
        <article class="metho-section">
          <h2>1. Détection de régimes ML sans fuite du futur</h2>
          <p>Au lieu de tenter de deviner le prix exact de demain, le moteur classifie l'état du marché sur 20 séances en trois régimes statistiques (R0 haussier, R1 neutre, R2 stress) grâce à des barrières dynamiques indexées sur la volatilité EWMA courante.</p>
          <div class="formula-box">Purge = Horizon (20j) + Embargo (5j) = 25 séances · Pondération AFML par unicité moyenne + demi-vie 504j</div>
          <p>L'entraînement progresse sur une fenêtre expansive purgée. Aucune séance antérieure à la première prédiction hors-échantillon n'est backtestée. Les 20 dernières séances (Live Tail) sont inférées à part et exclues des scores Brier et Log-Loss.</p>
        </article>
        <article class="metho-section">
          <h2>2. Calibration temporelle &amp; Importance MDA</h2>
          <p>À chaque pas walk-forward, la température T* est ajustée uniquement sur les prédictions brutes hors-échantillon déjà résolues. L'importance des ~25 facteurs cross-asset (momentum vol-scalé, RSI Wilder, VRP, corrélation moyenne, Absorption Ratio) est mesurée hors-échantillon par permutation (MDA).</p>
        </article>
        <article class="metho-section">
          <h2>3. Optimisation multi-moteurs &amp; Rebalancement causal</h2>
          <p>Cinq moteurs partagent la matrice de covariance rétrécie de Ledoit-Wolf : <b>HRP</b>, <b>Black-Litterman ML</b> (vues pondérées par l'entropie), <b>Min-CVaR</b> (HiGHS), <b>ERC</b> et <b>Markowitz robuste L2</b>.</p>
          <div class="formula-box">Budget actions continu : w_eq(p) = 0.88·p0 + 0.58·p1 + 0.18·p2 · Zone morte L1 &lt; 4% · Drift exact</div>
        </article>
        <article class="metho-section">
          <h2>4. Options BSM-Skew auto-financées &amp; Risque Extrême</h2>
          <p>Le pricer Black-Scholes-Merton intègre le dividende continu q et un skew implicite OTM. La simulation historique est strictement auto-financée. Le simulateur Monte Carlo propage 3 000 trajectoires markoviennes Student-t sur 63 séances, puis calcule la décomposition d'Euler de la CVaR 95 % et 4 chocs macro.</p>
        </article>
      </div>
      <div>
        <div class="metho-section">
          <h2>Sécurité, Cache Local &amp; DSR</h2>
          <p>Un cache local léger SQLite évite les appels réseau répétés et compte le nombre d'essais K pour calibrer le <b>Deflated Sharpe Ratio (DSR)</b> afin de corriger le biais de sélection multiple.</p>
          <div class="formula-box">Sécurité IA : clé GEMINI_API_KEY uniquement côté serveur (.env) · CORS local · rate limit · anti-XSS</div>
          <p>Limites académiques : les cours journaliers Yahoo Finance ne reflètent pas la liquidité intrajournalière lors des pics de panique. Plateforme strictement analytique et pédagogique.</p>
        </div>
      </div>
    `,
  },
  EN: {
    app_brand: "Regime & Portfolio",
    app_title: "Regime & Portfolio — Market Analysis & Allocation",
    nav_regimes: "ML Regimes",
    nav_portfolio: "Portfolio",
    nav_backtest: "Backtest",
    nav_hedging: "Options & Stress",
    nav_methodology: "Methodology",
    btn_ai: "AI Assistant",
    param_feed: "Data Feed & Horizon",
    src_live: "Yahoo Finance",
    src_demo: "Markov Sim",
    param_universe: "Multi-Asset Universe",
    param_ml: "Machine Learning Engine",
    param_opt: "Primary Optimizer",
    param_adv: "Advanced Settings",
    param_cap: "Max Weight Cap",
    param_vol_target: "Continuous Volatility Targeting",
    param_fee: "Fees (bps)",
    param_slip: "Slippage (bps)",
    param_otm: "Put OTM",
    param_mat: "Put Maturity (days)",
    btn_run: "Run Analysis",
    btn_clear_cache: "Clear Local Cache",
    zoom_all: "All",
    v1_title: "Market Regime Detection",
    c_regime_chart: "SPY, NBER Regime Shading & Calibrated Probabilities",
    c_regime_sub: "Purged expanding Walk-Forward (20d horizon + 5d embargo), isolated live tail",
    c_feat_imp: "Feature Importance (OOS MDA)",
    c_feat_sub: "Mean out-of-sample Log-Loss increase under feature permutation",
    c_calib: "Out-of-Sample Calibration & Scores",
    c_matrices: "Model Matrices",
    c_matrices_sub: "Out-of-sample accuracy and Markov persistence",
    tab_confusion: "Confusion (3×3)",
    tab_transition: "Markov Transitions",
    v2_title: "Multi-Asset Portfolio Optimization",
    v2_sub: "Adaptive meta-engine, SPY/TLT correlation guard and 5 engines compared",
    opt_adaptive_short: "Adaptive",
    sb_inflation: "Rate shock · SHY+GLD hedge",
    sb_deflation: "Deflation · TLT+GLD hedge",
    sb_neutral: "SPY/TLT corr n/a",
    mode_dynamic: "Dynamic",
    mode_static: "Static",
    c_frontier: "Efficient Frontier (Ledoit-Wolf)",
    c_frontier_sub: "Risk-return positioning of all 5 optimizers and individual assets",
    c_cap_alloc: "Capital & Allocations",
    tab_cap_risk: "Capital vs Risk",
    tab_cmp_5: "Compare 5 Engines",
    c_port_details: "Detailed Portfolio Breakdown",
    tab_alloc_tbl: "5-Engine Table",
    tab_bl_views: "Black-Litterman Views",
    tab_corr: "Correlations",
    v3_title: "Causal Institutional Backtest",
    c_bt_wealth: "Cumulative Wealth (Base 100) & Underwater Drawdown",
    c_bt_wealth_sub: "Strictly causal rebalancing (data ≤ t-1), exact weight drift and net frictions",
    scale_lin: "Linear",
    c_bt_table: "Comparative Performance & Statistical Robustness (PSR / DSR)",
    c_bt_stability: "Stability & Costs Over Time",
    c_bt_stability_sub: "Rolling Sharpe ratio and cumulative friction drag",
    tab_roll_sharpe: "Rolling Sharpe (63d)",
    tab_turnover: "Turnover & Frictions",
    v4_title: "Black-Scholes-Merton Options & Tail Risk",
    v4_sub: "Self-financed OTM Put hedge with implied skew, Student-t Markov Monte Carlo & macro stress tests",
    c_opt_sim: "BSM-Skew Put Hedged Portfolio vs Unhedged SPY",
    c_opt_payoff: "Convexity & Spot × Volatility Sensitivity",
    c_opt_payoff_sub: "BSM repricing with continuous dividend yield q and OTM skew",
    mode_payoff: "Payoff",
    mode_surface: "Surface",
    c_mc_fan: "Markov Student-t Monte Carlo (63d, 3,000 paths)",
    mode_fan: "Fan Chart",
    mode_dist: "VaR Distribution",
    c_stress_panel: "Macro Stress & CVaR Risk",
    tab_macro: "Macro Scenarios",
    tab_euler: "Euler CVaR",
    v6_title: "Quantitative Methodology & Governance",
    v6_sub: "Mathematical architecture, zero look-ahead guarantees and academic boundaries",
    legal_disclaimer: "Regulatory disclaimer (SEC / AMF): quantitative research workbench for analytical and educational purposes only. Not investment advice.",
    ai_title: "AI Assistant",
    ai_send: "Send",
    ai_placeholder: "E.g. the market looks neutral right now, what does that mean?",
    ai_note: "Grounded in live run · Server-side API key · 100 req/day cap · Not investment advice.",
    ai_ready: "Gemini connected (server)",
    ai_unconfigured: "GEMINI_API_KEY not set (secrets/)",
    ai_quota_tpl: "{rem}/{cap} req/d",
    ai_quota_exhausted: "0/{cap} · Daily cap",
    ai_welcome: "Hi! I have the full live quantitative context of your run. Try asking: \"The market looks mostly neutral right now, what does that mean?\" for a clear, detailed explanation.",
    ai_setup_hint: "The AI assistant is not enabled yet: copy secrets/gemini_key.example.env to secrets/gemini_key.env, paste your GEMINI_API_KEY inside, and restart python3 run.py. This file is ignored by Git and stays strictly on the server.",
    ai_thinking: "Thinking…",
    reg_0: "R0 · Bullish Expansion",
    reg_1: "R1 · Neutral / Range",
    reg_2: "R2 · Stress / Sell-off",
    reg_0_short: "R0 Bull",
    reg_1_short: "R1 Neutral",
    reg_2_short: "R2 Stress",
    reg_0_desc: "Upward trend with contained volatility.",
    reg_1_desc: "Directionless consolidation regime.",
    reg_2_desc: "Elevated tail risk, defensive posture.",
    kpi_regime: "Detected Regime",
    kpi_probs: "Calibrated Probabilities",
    kpi_vix: "VIX & SPY Reference",
    kpi_calib: "OOS Calibration",
    kpi_posture: "Portfolio Posture",
    kpi_exp_ret: "Expected Return (ann.)",
    kpi_exp_vol: "Ex-Ante Volatility",
    kpi_exp_sharpe: "Ex-Ante Sharpe",
    kpi_enp: "Diversification (ENP)",
    kpi_cagr: "Net CAGR",
    kpi_sharpe: "Sharpe / DSR",
    kpi_mdd: "Max Drawdown",
    kpi_turn: "Annualized Turnover",
    kpi_fric: "Friction Drag (bps/yr)",
    hedge_active: "Put Hedge Active (P2 > 35%)",
    hedge_standby: "Hedge on Standby (P2 ≤ 35%)",
    strat_active_engine: "Active Engine",
    strat_adaptive: "Adaptive Meta-Engine",
    strat_hrp: "Dynamic HRP",
    strat_bl_ml: "Black-Litterman ML",
    strat_min_cvar: "Min-CVaR LP",
    strat_erc: "ERC Risk Parity",
    strat_markowitz: "Markowitz LW+L2",
    strat_bench_60_40: "60/40 Benchmark",
    strat_bench_spy: "SPY Buy & Hold",
    sc_systemic_crash: "Systemic Crash (-22% / VIX +24)",
    sc_rate_inflation_2022: "2022 Rate & Inflation Shock (-18% / TLT -20%)",
    sc_flash_crash_5d: "5d Flash Crash (-12% / VIX +20)",
    sc_reflation_rally: "Reflation Rally (+14% / TLT -6%)",
    toast_run_ok: "Analysis computed and updated.",
    toast_cache_cleared: "Local market price cache cleared.",
    toast_csv: "CSV export downloaded.",
    clamped_msg: "Zero look-ahead enforcement: effective start date moved to {eff} (first strict out-of-sample session after initial training and 25-day purge).",
    metho_html: `
      <div class="metho-prose">
        <article class="metho-section">
          <h2>1. Zero Look-Ahead Regime Detection</h2>
          <p>Rather than guessing tomorrow's price, the engine classifies the 20-day market state into three regimes (R0 Bull, R1 Neutral, R2 Stress) using dynamic barriers scaled to current EWMA volatility.</p>
          <div class="formula-box">Purge = Horizon (20d) + Embargo (5d) = 25 sessions · AFML average uniqueness weights + 504d half-life</div>
          <p>Models train on an expanding purged window. No session before the first out-of-sample date is backtested. The latest 20 sessions (Live Tail) are inferred separately and excluded from OOS Brier and Log-Loss.</p>
        </article>
        <article class="metho-section">
          <h2>2. Causal Calibration &amp; OOS MDA Importance</h2>
          <p>At each walk-forward step, the temperature scalar T* is fitted strictly on resolved past out-of-sample predictions. Cross-asset factor importance (~25 features) is evaluated out-of-sample via batched permutation MDA.</p>
        </article>
        <article class="metho-section">
          <h2>3. Multi-Engine Optimization &amp; Causal Rebalancing</h2>
          <p>Five engines share the Ledoit-Wolf shrunk covariance: <b>HRP</b>, <b>Black-Litterman ML</b> (entropy-weighted views), <b>Min-CVaR</b> (HiGHS), <b>ERC</b>, and <b>L2-Regularized Markowitz</b>.</p>
          <div class="formula-box">Continuous equity budget: w_eq(p) = 0.88·p0 + 0.58·p1 + 0.18·p2 · L1 No-Trade Zone &lt; 4% · Exact drift</div>
        </article>
        <article class="metho-section">
          <h2>4. Self-Financed BSM-Skew Options &amp; Tail Risk</h2>
          <p>The Black-Scholes-Merton pricer models continuous dividend yield q and OTM skew. Historical hedging is strictly self-financed. Monte Carlo simulates 3,000 Markov Student-t paths over 63 sessions with Euler CVaR attribution and 4 macro shocks.</p>
        </article>
      </div>
      <div>
        <div class="metho-section">
          <h2>Security, Local Cache &amp; DSR</h2>
          <p>A lightweight local SQLite cache avoids repeated network fetches and counts total runs K to calibrate the <b>Deflated Sharpe Ratio (DSR)</b> against multiple-testing bias.</p>
          <div class="formula-box">AI Security: server-only GEMINI_API_KEY (.env) · strict local CORS · rate limit · anti-XSS</div>
          <p>Academic boundaries: daily Yahoo Finance closes do not capture intraday crisis spreads. Strictly analytical and educational.</p>
        </div>
      </div>
    `,
  },
};

// renvoie la traduction associee a une langue et une cle avec repli sur la cle
window.appTr = (lang, key) => (window.APP_I18N[lang] && window.APP_I18N[lang][key]) || key;
