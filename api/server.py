# serveur asgi starlette exposant le moteur quantitatif, l'assistant gemini securise et l'ui
import gc
import importlib.util
import json
import logging
import math
import os
from pathlib import Path
import anyio
from starlette.applications import Starlette
from starlette.middleware.cors import CORSMiddleware
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from api.gemini_client import (
    REQUEST_TIMEOUT_SEC,
    build_server_context,
    call_gemini_assistant,
    get_assistant_status,
    get_server_api_key,
    sanitize_client_context,
    validate_chat_payload,
)
from api.security import (
    SecurityHeadersMiddleware,
    SlidingWindowRateLimiter,
    get_client_ip,
    install_log_scrubbing,
    is_valid_uuid,
    load_local_env,
    parse_cors_origins,
    parse_int_env,
    sanitize_tickers,
    scrub_secrets,
)
from db.repository import QuantRepository
from quant.data import DEFAULT_UNIVERSE
from quant.ml_regime import HAS_CAT, HAS_XGB
from quant.pipeline import run_full_quant_pipeline

ROOT_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = ROOT_DIR / "static"
_plotly_spec = importlib.util.find_spec("plotly")
PLOTLY_JS_PATH = (
    Path(_plotly_spec.submodule_search_locations[0]).resolve() / "package_data" / "plotly.min.js"
    if _plotly_spec and _plotly_spec.submodule_search_locations
    else STATIC_DIR / "vendor" / "plotly.min.js"
)
MAX_CHAT_BODY_BYTES = 32_768
ALLOWED_ML_MODELS = {"ensemble", "gb", "rf", "et", "logreg", "xgb", "cat"}

# charge secrets/gemini_key.env puis .env hors static et active le masquage des logs
load_local_env(ROOT_DIR, STATIC_DIR)
install_log_scrubbing()
logger = logging.getLogger("api.server")

repo = QuantRepository()
_global_limit = parse_int_env("APP_DAILY_GLOBAL_LIMIT", 100, 1, 5000)
chat_limiter = SlidingWindowRateLimiter(
    per_minute=12,
    per_day=100,
    per_day_global=_global_limit,
    persistent_store=repo,
)
run_limiter = SlidingWindowRateLimiter(per_minute=15, per_day=200, per_day_global=1000)
run_semaphore = anyio.Semaphore(parse_int_env("APP_MAX_CONCURRENT_RUNS", 2, 1, 8))


# lit le flux http en coupant immediatement des que max_bytes est depasse
async def _read_bounded_body(request: Request, max_bytes: int = MAX_CHAT_BODY_BYTES):
    cl_header = request.headers.get("content-length")
    if cl_header is not None:
        try:
            if int(cl_header) > max_bytes:
                return None, JSONResponse({"error": "Requete trop volumineuse."}, status_code=413)
        except ValueError:
            return None, JSONResponse({"error": "En-tete Content-Length invalide."}, status_code=400)
    buf = bytearray()
    async for chunk in request.stream():
        buf.extend(chunk)
        if len(buf) > max_bytes:
            return None, JSONResponse({"error": "Requete trop volumineuse."}, status_code=413)
    return bytes(buf), None


# lit un corps json borne en taille en exigeant exactement application/json
async def _read_bounded_json(request: Request, max_bytes: int = MAX_CHAT_BODY_BYTES):
    ctype = request.headers.get("content-type", "").lower()
    media_type = ctype.split(";", 1)[0].strip()
    if media_type != "application/json":
        return None, JSONResponse({"error": "Content-Type application/json requis."}, status_code=415)
    raw, err_resp = await _read_bounded_body(request, max_bytes)
    if err_resp is not None:
        return None, err_resp
    try:
        return json.loads(raw.decode("utf-8")), None
    except Exception:
        return None, JSONResponse({"error": "Corps JSON invalide."}, status_code=400)


# borne un nombre flottant fini dans un intervalle autorise
def _clamp_float(val, lo: float, hi: float, default: float) -> float:
    if isinstance(val, bool):
        return default
    try:
        num = float(val)
    except Exception:
        return default
    if not math.isfinite(num):
        return default
    return max(lo, min(hi, num))


# retourne l'interface web principale
async def index_page(request: Request):
    return FileResponse(STATIC_DIR / "index.html")


# sert plotly.min.js localement depuis le package python pour un rendu 100% hors-ligne
async def serve_plotly_vendor(request: Request):
    return FileResponse(
        PLOTLY_JS_PATH,
        media_type="application/javascript",
        headers={"Cache-Control": "public, max-age=86400"},
    )


# retourne l'etat du moteur et les modeles disponibles
async def health(request: Request):
    models = [
        {"key": "ensemble", "label": "Calibrated Ensemble (GB + ET + L2)"},
        {"key": "gb", "label": "Stochastic Gradient Boosting"},
        {"key": "rf", "label": "Random Forest (Depth 5)"},
        {"key": "et", "label": "Extra Trees (Depth 5)"},
        {"key": "logreg", "label": "Logistic Regression (L2)"},
    ]
    if HAS_XGB:
        models.append({"key": "xgb", "label": "XGBoost Classifier"})
    if HAS_CAT:
        models.append({"key": "cat", "label": "CatBoost Classifier"})
    return JSONResponse({
        "status": "ok",
        "default_universe": DEFAULT_UNIVERSE,
        "models": models,
        "db_stats": repo.get_db_stats(),
    })


# lance le pipeline quantitatif complet dans un thread dedie avec validation stricte et limite concurrence
async def run_analysis(request: Request):
    client_ip = get_client_ip(request)
    ok_ip, retry_after = run_limiter.allow_ip(client_ip)
    if not ok_ip:
        return JSONResponse(
            {"error": "Trop d'analyses simultanees. Reessayez dans quelques secondes.", "retry_after_sec": retry_after},
            status_code=429,
            headers={"Retry-After": str(retry_after)},
        )

    raw, err_resp = await _read_bounded_body(request, MAX_CHAT_BODY_BYTES)
    if err_resp is not None:
        return err_resp
    if raw:
        try:
            body = json.loads(raw.decode("utf-8"))
        except Exception:
            return JSONResponse({"error": "Corps JSON invalide."}, status_code=400)
    else:
        body = {}

    if not isinstance(body, dict):
        return JSONResponse({"error": "Parametres invalides."}, status_code=400)

    tickers = sanitize_tickers(body.get("tickers", DEFAULT_UNIVERSE)) or list(DEFAULT_UNIVERSE)
    start_date = str(body.get("start_date", "2023-01-01"))[:10]
    raw_model_key = str(body.get("model_key", "ensemble")).strip().lower()
    model_key = raw_model_key if raw_model_key in ALLOWED_ML_MODELS else "ensemble"
    optimizer_key = str(body.get("optimizer_key", "adaptive")).strip().lower()[:16]
    max_weight = _clamp_float(body.get("max_weight", 0.35), 0.15, 1.0, 0.35)
    fee_bps = _clamp_float(body.get("fee_bps", 10.0), 0.0, 100.0, 10.0)
    slip_bps = _clamp_float(body.get("slip_bps", 5.0), 0.0, 100.0, 5.0)
    vol_target_on = bool(body.get("vol_target_on", True))
    otm_pct = _clamp_float(body.get("otm_pct", 0.05), 0.01, 0.25, 0.05)
    maturity_days = int(_clamp_float(body.get("maturity_days", 30), 7, 180, 30))
    force_demo = bool(body.get("force_demo", False))
    force_refresh = bool(body.get("force_refresh", False))
    save_to_db = bool(body.get("save_to_db", True))

    try:
        async with run_semaphore:
            payload = await anyio.to_thread.run_sync(
                lambda: run_full_quant_pipeline(
                    repo=repo,
                    tickers=tickers,
                    start_date=start_date,
                    model_key=model_key,
                    optimizer_key=optimizer_key,
                    max_weight=max_weight,
                    fee_bps=fee_bps,
                    slip_bps=slip_bps,
                    vol_target_on=vol_target_on,
                    otm_pct=otm_pct,
                    maturity_days=maturity_days,
                    force_demo=force_demo,
                    force_refresh=force_refresh,
                    save_to_db=save_to_db,
                )
            )
        return JSONResponse(payload)
    except Exception as exc:
        logger.warning("erreur execution pipeline : %s", scrub_secrets(str(exc)))
        return JSONResponse({"error": "Erreur lors du calcul de l'analyse."}, status_code=400)
    finally:
        gc.collect()


# liste les runs sauvegardes avec borne stricte sur limit
async def list_runs(request: Request):
    raw_limit = request.query_params.get("limit", "20")
    try:
        limit = int(raw_limit)
    except ValueError:
        return JSONResponse({"error": "Parametre limit invalide."}, status_code=400)
    limit = max(1, min(limit, 100))
    return JSONResponse({"runs": repo.list_runs(limit=limit), "db_stats": repo.get_db_stats()})


# recharge un run sauvegarde apres validation uuid
async def get_run(request: Request):
    run_id = request.path_params["run_id"]
    if not is_valid_uuid(run_id):
        return JSONResponse({"error": "Identifiant de run invalide."}, status_code=400)
    payload = repo.get_run_payload(run_id)
    if payload is None:
        return JSONResponse({"error": "Run introuvable."}, status_code=404)
    payload["db_stats"] = repo.get_db_stats()
    return JSONResponse(payload)


# supprime un run de la base locale apres validation uuid
async def delete_run(request: Request):
    run_id = request.path_params["run_id"]
    if not is_valid_uuid(run_id):
        return JSONResponse({"error": "Identifiant de run invalide."}, status_code=400)
    deleted = repo.delete_run(run_id)
    if not deleted:
        return JSONResponse({"error": "Run introuvable."}, status_code=404)
    return JSONResponse({"deleted": run_id, "db_stats": repo.get_db_stats()})


# vide le cache local de prix marche
async def clear_cache(request: Request):
    removed = repo.clear_price_cache()
    return JSONResponse({"cleared_rows": removed, "db_stats": repo.get_db_stats()})


# retourne le statut public non sensible de l'assistant gemini et son quota du jour
async def assistant_status(request: Request):
    used, cap = chat_limiter.get_global_usage()
    return JSONResponse(get_assistant_status(chat_limiter.per_minute, chat_limiter.per_day, used, cap))


# repond a une question utilisateur via gemini en gardant la cle et le prompt cote serveur
async def assistant_chat(request: Request):
    body, err_resp = await _read_bounded_json(request, MAX_CHAT_BODY_BYTES)
    if err_resp is not None:
        return err_resp

    # applique le quota par ip avant parsing, sans consommer le quota global sur requetes invalides
    client_ip = get_client_ip(request)
    allowed_ip, retry_after = chat_limiter.allow_ip(client_ip)
    if not allowed_ip:
        return JSONResponse(
            {"error": "Trop de requetes. Reessayez ulterieurement.", "retry_after_sec": retry_after},
            status_code=429,
            headers={"Retry-After": str(retry_after)},
        )

    try:
        parsed = validate_chat_payload(body)
    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)

    # verifie la cle avant d'incrementer le quota global journalier
    if not get_server_api_key():
        return JSONResponse({"error": "Assistant non configure (cle API serveur absente)."}, status_code=503)

    allowed_global, retry_global = chat_limiter.allow_global()
    if not allowed_global:
        return JSONResponse(
            {
                "error": f"Limite journaliere de {chat_limiter.per_day_global} requetes API atteinte pour aujourd'hui. Reessayez demain.",
                "retry_after_sec": retry_global,
            },
            status_code=429,
            headers={"Retry-After": str(retry_global)},
        )

    # construit le contexte prioritairement depuis le stockage serveur
    run_id = parsed["run_id"]
    stored_payload = repo.get_run_payload(run_id) if run_id else repo.get_latest_payload()
    if stored_payload is not None:
        context_obj = build_server_context(
            stored_payload,
            view=parsed["view"],
            port_opt=parsed["selected_port_opt"],
            port_mode=parsed["selected_port_mode"],
        )
    else:
        context_obj = {"active_view": parsed["view"], "snapshot": sanitize_client_context(parsed["client_context"])}

    try:
        with anyio.fail_after(REQUEST_TIMEOUT_SEC):
            reply, transport = await anyio.to_thread.run_sync(
                lambda: call_gemini_assistant(
                    message=parsed["message"],
                    model=parsed["model"],
                    lang=parsed["lang"],
                    history=parsed["history"],
                    context_obj=context_obj,
                    timeout_sec=REQUEST_TIMEOUT_SEC,
                ),
                abandon_on_cancel=True,
            )
        used, cap = chat_limiter.get_global_usage()
        return JSONResponse({
            "reply": reply,
            "model": parsed["model"],
            "transport": transport,
            "quota": {
                "daily_used": used,
                "daily_limit": cap,
                "daily_remaining": max(cap - used, 0),
            },
        })
    except PermissionError:
        return JSONResponse({"error": "Assistant non configure (cle API serveur absente)."}, status_code=503)
    except TimeoutError:
        return JSONResponse({"error": "Delai d'attente depasse aupres du service Gemini."}, status_code=504)
    except RuntimeError as exc:
        if str(exc) == "UPSTREAM_RATE_LIMIT":
            return JSONResponse({"error": "Quota Gemini temporairement atteint. Reessayez plus tard."}, status_code=429)
        return JSONResponse({"error": "Service Gemini temporairement indisponible."}, status_code=502)
    except Exception as exc:
        logger.warning("erreur assistant inattendue : %s", scrub_secrets(str(exc)))
        return JSONResponse({"error": "Service Gemini temporairement indisponible."}, status_code=502)


# assemble l'application starlette avec cors local strict et headers de securite
def create_app() -> Starlette:
    allowed_origins = parse_cors_origins()
    routes = [
        Route("/", index_page),
        Route("/static/vendor/plotly.min.js", serve_plotly_vendor),
        Route("/api/health", health, methods=["GET"]),
        Route("/api/run", run_analysis, methods=["POST"]),
        Route("/api/runs", list_runs, methods=["GET"]),
        Route("/api/runs/{run_id}", get_run, methods=["GET"]),
        Route("/api/runs/{run_id}", delete_run, methods=["DELETE"]),
        Route("/api/cache/clear", clear_cache, methods=["POST"]),
        Route("/api/assistant/status", assistant_status, methods=["GET"]),
        Route("/api/assistant/chat", assistant_chat, methods=["POST"]),
        Mount("/static", app=StaticFiles(directory=str(STATIC_DIR), follow_symlink=False), name="static"),
    ]
    app = Starlette(routes=routes)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type"],
    )
    app.add_middleware(SecurityHeadersMiddleware, allowed_origins=allowed_origins)
    return app


app = create_app()
