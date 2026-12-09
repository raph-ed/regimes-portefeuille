# gere le cache local de prix et le suivi interne des analyses dans sqlite
from contextlib import contextmanager
import json
import sqlite3
from pathlib import Path
from typing import Any

import pandas as pd

DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "data" / "quant_engine.db"
SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"


# depot sqlite leger pour le cache marche, le compteur dsr et le contexte serveur
class QuantRepository:
    def __init__(self, db_path: Path | str | None = None):
        self.db_path = Path(db_path) if db_path else DEFAULT_DB_PATH
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    # ouvre et ferme proprement une connexion ecriture avec auto-reparation du schema si le fichier db est absent
    @contextmanager
    def _connect_rw(self):
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        needs_init = not self.db_path.exists() or self.db_path.stat().st_size == 0
        conn = sqlite3.connect(str(self.db_path), timeout=10.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("PRAGMA foreign_keys = ON")
        if needs_init:
            conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    # applique le schema sql au demarrage si les tables n'existent pas
    def _init_schema(self) -> None:
        schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
        with self._connect_rw() as conn:
            conn.executescript(schema_sql)

    # lit les prix en cache pour une liste de symboles et une plage de dates
    def load_cached_prices(
        self, symbols: list[str], start_date: str, end_date: str, source: str = "yfinance"
    ) -> pd.DataFrame:
        if not symbols:
            return pd.DataFrame()
        placeholders = ",".join("?" for _ in symbols)
        query = (
            f"SELECT symbol, trade_date, adj_close FROM market_prices "
            f"WHERE source = ? AND symbol IN ({placeholders}) "
            f"AND trade_date >= ? AND trade_date <= ? ORDER BY trade_date ASC"
        )
        params = [source, *symbols, start_date, end_date]
        with self._connect_rw() as conn:
            rows = conn.execute(query, params).fetchall()
        if not rows:
            return pd.DataFrame()
        df = pd.DataFrame(rows, columns=["symbol", "trade_date", "adj_close"])
        piv = df.pivot(index="trade_date", columns="symbol", values="adj_close")
        piv.index = pd.to_datetime(piv.index)
        return piv.sort_index()

    # insere ou met a jour les prix historiques dans le cache sqlite
    def upsert_prices(self, df_prices: pd.DataFrame, source: str = "yfinance") -> int:
        records = []
        for dt, row in df_prices.iterrows():
            dt_str = pd.Timestamp(dt).strftime("%Y-%m-%d")
            for sym, val in row.items():
                if pd.notna(val) and float(val) > 0:
                    records.append((str(sym), dt_str, float(val), source))
        if not records:
            return 0
        with self._connect_rw() as conn:
            conn.executemany(
                "INSERT OR REPLACE INTO market_prices (symbol, trade_date, adj_close, source, updated_at) "
                "VALUES (?, ?, ?, ?, datetime('now'))",
                records,
            )
        return len(records)

    # vide le cache de prix marche sans toucher au compteur de runs
    def clear_price_cache(self) -> int:
        with self._connect_rw() as conn:
            cur = conn.execute("DELETE FROM market_prices")
            return cur.rowcount

    # compte le nombre total d'executions pour ajuster le deflated sharpe ratio
    def count_runs(self) -> int:
        with self._connect_rw() as conn:
            row = conn.execute("SELECT COUNT(*) AS n FROM runs").fetchone()
            return int(row["n"]) if row else 0

    # renvoie l'etat general du cache local sans exposer de chemin systeme
    def get_db_stats(self) -> dict[str, Any]:
        with self._connect_rw() as conn:
            n_runs = conn.execute("SELECT COUNT(*) AS n FROM runs").fetchone()["n"]
            px = conn.execute("SELECT COUNT(*) AS n_rows, COUNT(DISTINCT symbol) AS n_sym FROM market_prices").fetchone()
        return {
            "total_runs": int(n_runs),
            "cached_rows": int(px["n_rows"]),
            "cached_symbols": int(px["n_sym"]),
        }

    # persiste un run complet pour le compteur dsr et le contexte de l'assistant ia
    def save_run(self, payload: dict[str, Any]) -> str:
        meta = payload["meta"]
        ml = payload["ml"]
        run_id = meta["run_id"]
        with self._connect_rw() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO runs ("
                "run_id, tickers_json, start_date, effective_start, end_date, model_key, "
                "optimizer_key, max_weight, vol_target_on, fee_bps, slip_bps, is_demo, "
                "current_regime, oos_accuracy, oos_brier, oos_bss, oos_logloss, "
                "oos_macro_f1, oos_crisis_rec, n_oos_days, payload_json"
                ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    run_id,
                    json.dumps(meta["tickers"]),
                    meta["requested_start"],
                    meta["effective_start"],
                    meta["end_date"],
                    meta["model_key"],
                    meta["optimizer_key"],
                    float(meta["max_weight"]),
                    1 if meta["vol_target_on"] else 0,
                    float(meta["fee_bps"]),
                    float(meta["slip_bps"]),
                    1 if meta["is_demo"] else 0,
                    int(ml["current_regime"]),
                    float(ml["metrics"]["accuracy"]),
                    float(ml["metrics"]["brier_score"]),
                    float(ml["metrics"]["brier_skill_score"]),
                    float(ml["metrics"]["log_loss"]),
                    float(ml["metrics"]["macro_f1"]),
                    float(ml["metrics"]["crisis_recall"]),
                    int(ml["metrics"]["n_oos_days"]),
                    json.dumps(payload),
                ),
            )
            # conserve au maximum les 100 derniers runs pour limiter la taille sur disque
            conn.execute(
                "DELETE FROM runs WHERE run_id NOT IN ("
                "SELECT run_id FROM runs ORDER BY created_at DESC LIMIT 100)"
            )
        return run_id

    # liste les runs recents avec leurs parametres cles
    def list_runs(self, limit: int = 20) -> list[dict[str, Any]]:
        query = (
            "SELECT run_id, created_at, tickers_json, effective_start, end_date, "
            "model_key, optimizer_key, is_demo, current_regime, oos_brier, oos_bss, "
            "oos_macro_f1, n_oos_days "
            "FROM runs ORDER BY created_at DESC LIMIT ?"
        )
        with self._connect_rw() as conn:
            rows = conn.execute(query, (limit,)).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["tickers"] = json.loads(d.pop("tickers_json"))
            d["is_demo"] = bool(d["is_demo"])
            out.append(d)
        return out

    # lit et decode le payload json d'une ligne de runs
    def _fetch_payload(self, query: str, params: tuple = ()) -> dict[str, Any] | None:
        with self._connect_rw() as conn:
            row = conn.execute(query, params).fetchone()
        if not row or not row["payload_json"]:
            return None
        return json.loads(row["payload_json"])

    # recharge le payload complet d'un run sauvegarde par identifiant
    def get_run_payload(self, run_id: str) -> dict[str, Any] | None:
        return self._fetch_payload("SELECT payload_json FROM runs WHERE run_id = ?", (run_id,))

    # retourne le dernier payload enregistre pour alimenter le contexte assistant
    def get_latest_payload(self) -> dict[str, Any] | None:
        return self._fetch_payload("SELECT payload_json FROM runs ORDER BY created_at DESC LIMIT 1")

    # supprime un run de la base locale
    def delete_run(self, run_id: str) -> bool:
        with self._connect_rw() as conn:
            cur = conn.execute("DELETE FROM runs WHERE run_id = ?", (run_id,))
            return cur.rowcount > 0

    # lit le nombre de requetes api deja consommees pour une date utc donnee
    def get_daily_quota_usage(self, quota_date: str) -> int:
        with self._connect_rw() as conn:
            row = conn.execute(
                "SELECT request_count FROM api_daily_quota WHERE quota_date = ?",
                (quota_date,),
            ).fetchone()
            return int(row["request_count"]) if row else 0

    # verifie et incremente atomiquement le compteur journalier persistant de la cle api
    def consume_daily_quota(self, quota_date: str, limit: int) -> tuple[bool, int]:
        cap = max(1, int(limit))
        conn = sqlite3.connect(str(self.db_path), timeout=10.0, isolation_level=None)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute(
                "DELETE FROM api_daily_quota WHERE quota_date < date(?, '-7 days')",
                (quota_date,),
            )
            conn.execute(
                "INSERT OR IGNORE INTO api_daily_quota (quota_date, request_count) VALUES (?, 0)",
                (quota_date,),
            )
            row = conn.execute(
                "SELECT request_count FROM api_daily_quota WHERE quota_date = ?",
                (quota_date,),
            ).fetchone()
            used = int(row["request_count"]) if row else 0
            if used >= cap:
                conn.execute("COMMIT")
                return False, used
            new_count = used + 1
            conn.execute(
                "UPDATE api_daily_quota SET request_count = ? WHERE quota_date = ?",
                (new_count, quota_date),
            )
            conn.execute("COMMIT")
            return True, new_count
        except Exception:
            try:
                conn.execute("ROLLBACK")
            except Exception:
                pass
            raise
        finally:
            conn.close()

    # reinitialise le compteur journalier persistant (utile pour les tests unitaires)
    def reset_daily_quota(self, quota_date: str | None = None) -> None:
        with self._connect_rw() as conn:
            if quota_date:
                conn.execute("DELETE FROM api_daily_quota WHERE quota_date = ?", (quota_date,))
            else:
                conn.execute("DELETE FROM api_daily_quota")
