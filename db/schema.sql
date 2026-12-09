-- active l'integrite referentielle sqlite
PRAGMA foreign_keys = ON;

-- stocke les prix ajustes multi-actifs en cache local
CREATE TABLE IF NOT EXISTS market_prices (
    symbol      TEXT NOT NULL,
    trade_date  TEXT NOT NULL,
    adj_close   REAL NOT NULL,
    source      TEXT NOT NULL CHECK (source IN ('yfinance', 'synthetic')),
    updated_at  TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (symbol, trade_date, source)
);
CREATE INDEX IF NOT EXISTS idx_prices_date ON market_prices(trade_date);

-- enregistre les metadonnees et scores hors-echantillon de chaque analyse
CREATE TABLE IF NOT EXISTS runs (
    run_id          TEXT PRIMARY KEY,
    created_at      TEXT NOT NULL DEFAULT (datetime('now')),
    tickers_json    TEXT NOT NULL,
    start_date      TEXT NOT NULL,
    effective_start TEXT NOT NULL,
    end_date        TEXT NOT NULL,
    model_key       TEXT NOT NULL,
    optimizer_key   TEXT NOT NULL,
    max_weight      REAL NOT NULL,
    vol_target_on   INTEGER NOT NULL DEFAULT 1,
    fee_bps         REAL NOT NULL,
    slip_bps        REAL NOT NULL,
    is_demo         INTEGER NOT NULL,
    current_regime  INTEGER NOT NULL,
    oos_accuracy    REAL,
    oos_brier       REAL,
    oos_bss         REAL,
    oos_logloss     REAL,
    oos_macro_f1    REAL,
    oos_crisis_rec  REAL,
    n_oos_days      INTEGER NOT NULL,
    payload_json    TEXT
);
CREATE INDEX IF NOT EXISTS idx_runs_created ON runs(created_at DESC);

-- conserve la serie quotidienne des probabilites et regimes detectes
CREATE TABLE IF NOT EXISTS regime_history (
    run_id       TEXT NOT NULL REFERENCES runs(run_id) ON DELETE CASCADE,
    trade_date   TEXT NOT NULL,
    p0           REAL NOT NULL,
    p1           REAL NOT NULL,
    p2           REAL NOT NULL,
    pred_regime  INTEGER NOT NULL CHECK (pred_regime IN (0, 1, 2)),
    true_regime  INTEGER CHECK (true_regime IN (0, 1, 2)),
    entropy      REAL NOT NULL,
    is_oos       INTEGER NOT NULL,
    is_live_tail INTEGER NOT NULL,
    PRIMARY KEY (run_id, trade_date)
);
CREATE INDEX IF NOT EXISTS idx_regime_run_date ON regime_history(run_id, trade_date);

-- sauvegarde les poids et contributions au risque par methode d'optimisation
CREATE TABLE IF NOT EXISTS allocations (
    run_id            TEXT NOT NULL REFERENCES runs(run_id) ON DELETE CASCADE,
    trade_date        TEXT NOT NULL,
    optimizer_key     TEXT NOT NULL,
    mode              TEXT NOT NULL CHECK (mode IN ('static', 'dynamic')),
    symbol            TEXT NOT NULL,
    weight            REAL NOT NULL,
    risk_contrib_vol  REAL,
    risk_contrib_cvar REAL,
    PRIMARY KEY (run_id, trade_date, optimizer_key, mode, symbol)
);

-- stocke la courbe de richesse et le drawdown de chaque strategie backtestee
CREATE TABLE IF NOT EXISTS backtest_series (
    run_id        TEXT NOT NULL REFERENCES runs(run_id) ON DELETE CASCADE,
    trade_date    TEXT NOT NULL,
    strategy_name TEXT NOT NULL,
    wealth        REAL NOT NULL,
    daily_return  REAL NOT NULL,
    drawdown      REAL NOT NULL,
    turnover      REAL NOT NULL DEFAULT 0.0,
    vol_scale     REAL NOT NULL DEFAULT 1.0,
    PRIMARY KEY (run_id, trade_date, strategy_name)
);

-- resume les ratios institutionnels et la robustesse statistique par strategie
CREATE TABLE IF NOT EXISTS backtest_metrics (
    run_id         TEXT NOT NULL REFERENCES runs(run_id) ON DELETE CASCADE,
    strategy_name  TEXT NOT NULL,
    total_return   REAL NOT NULL,
    cagr           REAL NOT NULL,
    ann_vol        REAL NOT NULL,
    sharpe         REAL NOT NULL,
    sortino        REAL NOT NULL,
    calmar         REAL NOT NULL,
    max_drawdown   REAL NOT NULL,
    cvar_95        REAL NOT NULL,
    turnover_ann   REAL NOT NULL,
    friction_bps   REAL NOT NULL DEFAULT 0.0,
    psr            REAL,
    dsr            REAL,
    PRIMARY KEY (run_id, strategy_name)
);

-- enregistre les resultats des scenarios de stress et du risque de queue
CREATE TABLE IF NOT EXISTS stress_results (
    run_id           TEXT NOT NULL REFERENCES runs(run_id) ON DELETE CASCADE,
    scenario_name    TEXT NOT NULL,
    horizon_days     INTEGER NOT NULL,
    var_95           REAL,
    cvar_95          REAL,
    cvar_99          REAL,
    unhedged_pnl_pct REAL NOT NULL,
    hedged_pnl_pct   REAL NOT NULL,
    hedge_efficiency REAL,
    PRIMARY KEY (run_id, scenario_name)
);

-- suit le compteur journalier persistant des appels a la cle api gemini
CREATE TABLE IF NOT EXISTS api_daily_quota (
    quota_date    TEXT PRIMARY KEY,
    request_count INTEGER NOT NULL DEFAULT 0
);
