# couche de securite backend : chargement .env, masquage de secrets, rate limit, cors et headers
from collections import deque
import datetime
import logging
import os
from pathlib import Path
import re
import threading
import time
import traceback
from urllib.parse import urlparse

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

DEFAULT_CORS_ORIGINS = ["http://127.0.0.1:8000", "http://localhost:8000"]
LOCAL_CORS_HOSTS = {"127.0.0.1", "localhost", "::1"}
ALLOWED_ENV_PREFIXES = ("GEMINI_", "APP_")
ALLOWED_ENV_EXACT = {"PORT"}
UUID_RE = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
TICKER_RE = re.compile(r"^[A-Z0-9.\-\^]{1,10}$")
HF_SPACE_HOST_RE = re.compile(r"^[a-z0-9][a-z0-9\-]{0,96}\.hf\.space$")
RENDER_HOST_RE = re.compile(r"^[a-z0-9][a-z0-9\-]{0,96}\.onrender\.com$")
GOOGLE_KEY_RE = re.compile(r"AIza[0-9A-Za-z\-_]{20,}")
QUERY_KEY_RE = re.compile(r"(?i)([?&](?:key|api_key|apikey)=)[^&\s\"']+")
AUTH_HEADER_RE = re.compile(
    r"(?i)(['\"]?(?:x-goog-api-key|authorization)['\"]?\s*[:=]\s*['\"]?)(?:bearer\s+)?[^\s,;\"'\}]+"
)
BEARER_TOKEN_RE = re.compile(r"(?i)\b(bearer)\s+[A-Za-z0-9\-._~+/]+=*")

# politique csp stricte compatible avec plotly local et polices google optionnelles
CSP_POLICY = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
    "font-src 'self' https://fonts.gstatic.com; "
    "img-src 'self' data: blob:; "
    "connect-src 'self'; "
    "object-src 'none'; "
    "base-uri 'self'; "
    "form-action 'self'; "
    "frame-ancestors 'none'"
)


# charge secrets/gemini_key.env puis .env hors du dossier static sans ecraser l'environnement
def load_local_env(root_dir: Path, static_dir: Path) -> None:
    static_resolved = static_dir.resolve()
    candidates = (root_dir / "secrets" / "gemini_key.env", root_dir / ".env")
    for raw_path in candidates:
        env_path = raw_path.resolve()
        if not env_path.is_file():
            continue
        if static_resolved in env_path.parents or env_path == static_resolved:
            continue
        # restreint automatiquement les droits posix du fichier secret au proprietaire uniquement
        if os.name == "posix" and env_path.name == "gemini_key.env":
            try:
                if (env_path.stat().st_mode & 0o077) != 0:
                    os.chmod(env_path, 0o600)
            except OSError:
                pass
        for raw_line in env_path.read_text(encoding="utf-8-sig").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            key = key.strip()
            val = val.strip()
            if len(val) >= 2 and val[0] == val[-1] and val[0] in ('"', "'"):
                val = val[1:-1]
            if key and re.match(r"^[A-Z0-9_]+$", key):
                if key in ALLOWED_ENV_EXACT or key.startswith(ALLOWED_ENV_PREFIXES):
                    os.environ.setdefault(key, val)


# masque toute cle api ou en-tete d'authentification dans un texte ou un log
def scrub_secrets(text: str, extra_secrets: tuple[str, ...] = ()) -> str:
    out = str(text)
    env_keys = (
        os.environ.get("GEMINI_API_KEY", "").strip(),
        os.environ.get("GOOGLE_API_KEY", "").strip(),
    )
    secrets = [s for s in (*env_keys, *extra_secrets) if s and len(s) >= 8]
    for sec in secrets:
        out = out.replace(sec, "[REDACTED_API_KEY]")
    out = GOOGLE_KEY_RE.sub("[REDACTED_API_KEY]", out)
    out = QUERY_KEY_RE.sub(r"\1[REDACTED]", out)
    out = AUTH_HEADER_RE.sub(r"\1[REDACTED]", out)
    out = BEARER_TOKEN_RE.sub(r"\1 [REDACTED]", out)
    return out


# filtre de logging empechant toute fuite accidentelle de cle dans la console serveur
class SecretScrubFilter(logging.Filter):
    # nettoie un argument de log sans casser les formats numeriques %d ou %f
    @staticmethod
    def _scrub_arg(value):
        if isinstance(value, (int, float, bool)) or value is None:
            return value
        return scrub_secrets(str(value))

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = scrub_secrets(record.msg)
        elif record.msg is not None:
            record.msg = scrub_secrets(str(record.msg))
        if record.args:
            if isinstance(record.args, tuple):
                record.args = tuple(self._scrub_arg(a) for a in record.args)
            elif isinstance(record.args, dict):
                record.args = {k: self._scrub_arg(v) for k, v in record.args.items()}
            else:
                record.args = self._scrub_arg(record.args)
        if record.exc_info:
            formatted = "".join(traceback.format_exception(*record.exc_info))
            record.exc_text = scrub_secrets(formatted).rstrip("\n")
            record.exc_info = None
        elif isinstance(record.exc_text, str):
            record.exc_text = scrub_secrets(record.exc_text)
        return True


# installe le filtre de masquage sur les loggers applicatifs, reseau et leurs handlers
def install_log_scrubbing() -> None:
    filt = SecretScrubFilter()
    logger_names = (
        "",
        "api",
        "api.server",
        "api.gemini",
        "uvicorn",
        "uvicorn.error",
        "uvicorn.access",
        "httpx",
        "httpcore",
        "google_genai",
        "google.genai",
    )
    for name in logger_names:
        logger = logging.getLogger(name)
        for target in (logger, *logger.handlers):
            if not any(isinstance(f, SecretScrubFilter) for f in target.filters):
                target.addFilter(filt)


# parse et valide la liste blanche d'origines cors (locales par defaut, https distant si opt-in)
def parse_cors_origins() -> list[str]:
    raw = os.environ.get("APP_CORS_ORIGINS", "").strip()
    allow_remote_https = os.environ.get("APP_ALLOW_REMOTE_CORS", "").strip() == "1"
    valid = []
    for item in raw.split(",") if raw else []:
        origin = item.strip().rstrip("/")
        if not origin or "*" in origin:
            continue
        parsed = urlparse(origin)
        is_local = parsed.hostname in LOCAL_CORS_HOSTS
        is_clean = not any((parsed.path, parsed.params, parsed.query, parsed.fragment, parsed.username, parsed.password))
        scheme_ok = (parsed.scheme in ("http", "https") and is_local) or (
            allow_remote_https and parsed.scheme == "https" and bool(parsed.hostname)
        )
        if scheme_ok and parsed.netloc and is_clean:
            if origin not in valid:
                valid.append(origin)
    # ajoute automatiquement l'origine https hugging face ou render si l'opt-in distant est actif
    if allow_remote_https:
        hf_host = os.environ.get("SPACE_HOST", "").strip().lower()
        if HF_SPACE_HOST_RE.match(hf_host):
            hf_origin = f"https://{hf_host}"
            if hf_origin not in valid:
                valid.append(hf_origin)
        render_url = os.environ.get("RENDER_EXTERNAL_URL", "").strip().rstrip("/")
        if render_url:
            rp = urlparse(render_url)
            r_clean = not any((rp.path, rp.params, rp.query, rp.fragment, rp.username, rp.password))
            if rp.scheme == "https" and rp.hostname and RENDER_HOST_RE.match(rp.hostname.lower()) and r_clean:
                r_origin = f"https://{rp.hostname.lower()}"
                if r_origin not in valid:
                    valid.append(r_origin)
    return valid if valid else list(DEFAULT_CORS_ORIGINS)


# extrait l'ip client en ignorant x-forwarded-for sauf opt-in explicite derriere un reverse proxy
def get_client_ip(request: Request) -> str:
    if os.environ.get("APP_TRUST_PROXY_HEADERS", "").strip() == "1":
        xff = request.headers.get("x-forwarded-for", "").strip()
        if xff:
            first_ip = xff.split(",")[0].strip()
            if first_ip and len(first_ip) <= 64:
                return first_ip
    return request.client.host if request.client else "unknown"


# lit un entier borne depuis une variable d'environnement avec repli securise
def parse_int_env(name: str, default: int, lo: int, hi: int, clamp: bool = True) -> int:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        val = int(raw)
    except ValueError:
        return default
    if clamp:
        return max(lo, min(hi, val))
    return val if lo <= val <= hi else default


# limite les requetes par ip (minute/jour) et par plafond global journalier persistant
class SlidingWindowRateLimiter:
    def __init__(
        self,
        per_minute: int = 12,
        per_day: int = 100,
        per_day_global: int = 100,
        max_buckets: int = 4096,
        persistent_store=None,
    ):
        self.per_minute = max(1, int(per_minute))
        self.per_day = max(1, int(per_day))
        self.per_day_global = max(1, int(per_day_global))
        self.max_buckets = max(1, int(max_buckets))
        self._persistent_store = persistent_store
        self._lock = threading.Lock()
        self._minute_hits: dict[str, deque[float]] = {}
        self._day_hits: dict[str, deque[float]] = {}
        self._global_day_hits: deque[float] = deque()

    # calcule la date utc du jour et le nombre de secondes restantes jusqu'a minuit utc
    @staticmethod
    def _utc_day_and_ttl() -> tuple[str, int]:
        now_utc = datetime.datetime.now(datetime.timezone.utc)
        next_day = (now_utc + datetime.timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
        ttl = max(int((next_day - now_utc).total_seconds()) + 1, 1)
        return now_utc.strftime("%Y-%m-%d"), ttl

    # retourne l'utilisation globale du jour et le plafond configure sans modifier les compteurs
    def get_global_usage(self) -> tuple[int, int]:
        now = time.monotonic()
        with self._lock:
            while self._global_day_hits and now - self._global_day_hits[0] >= 86400.0:
                self._global_day_hits.popleft()
            mem_used = len(self._global_day_hits)
        persisted_used = 0
        if self._persistent_store is not None:
            today_utc, _ = self._utc_day_and_ttl()
            persisted_used = self._persistent_store.get_daily_quota_usage(today_utc)
        return max(mem_used, persisted_used), self.per_day_global

    # verifie uniquement le quota par ip (anti-spam avant validation couteuse)
    def allow_ip(self, ip: str) -> tuple[bool, int]:
        now = time.monotonic()
        with self._lock:
            if ip not in self._day_hits and len(self._day_hits) >= self.max_buckets:
                oldest = next(iter(self._day_hits))
                self._day_hits.pop(oldest, None)
                self._minute_hits.pop(oldest, None)

            m_q = self._minute_hits.setdefault(ip, deque())
            d_q = self._day_hits.setdefault(ip, deque())
            while m_q and now - m_q[0] >= 60.0:
                m_q.popleft()
            while d_q and now - d_q[0] >= 86400.0:
                d_q.popleft()

            if len(m_q) >= self.per_minute:
                retry = max(int(60.0 - (now - m_q[0])) + 1, 1)
                return False, retry
            if len(d_q) >= self.per_day:
                retry = max(int(86400.0 - (now - d_q[0])) + 1, 1)
                return False, retry

            m_q.append(now)
            d_q.append(now)
            return True, 0

    # verifie et consomme le quota global journalier (memoire + persistance sqlite) pour un appel valide
    def allow_global(self) -> tuple[bool, int]:
        now = time.monotonic()
        with self._lock:
            while self._global_day_hits and now - self._global_day_hits[0] >= 86400.0:
                self._global_day_hits.popleft()
            if len(self._global_day_hits) >= self.per_day_global:
                retry = max(int(86400.0 - (now - self._global_day_hits[0])) + 1, 1)
                return False, retry
            if self._persistent_store is not None:
                today_utc, ttl_utc = self._utc_day_and_ttl()
                ok_db, _ = self._persistent_store.consume_daily_quota(today_utc, self.per_day_global)
                if not ok_db:
                    return False, ttl_utc
            self._global_day_hits.append(now)
            return True, 0

    # verifie les quotas global et ip en une seule etape
    def allow(self, ip: str) -> tuple[bool, int]:
        ok_g, retry_g = self.allow_global()
        if not ok_g:
            return False, retry_g
        return self.allow_ip(ip)

    # reinitialise les compteurs memoire et le compteur du jour persistant (tests unitaires)
    def reset(self) -> None:
        with self._lock:
            self._minute_hits.clear()
            self._day_hits.clear()
            self._global_day_hits.clear()
            if self._persistent_store is not None:
                today_utc, _ = self._utc_day_and_ttl()
                self._persistent_store.reset_daily_quota(today_utc)


# verifie qu'une chaine correspond a un identifiant uuid v4/standard
def is_valid_uuid(value: str) -> bool:
    return bool(UUID_RE.match(value or ""))


# nettoie et valide une liste de tickers boursiers
def sanitize_tickers(raw_tickers, max_count: int = 20) -> list[str]:
    if not isinstance(raw_tickers, list):
        return []
    out = []
    for item in raw_tickers[:max_count]:
        if isinstance(item, str):
            tk = item.strip().upper()
            if TICKER_RE.match(tk) and tk not in out:
                out.append(tk)
    return out


# middleware injectant les en-tetes de securite et bloquant les mutations cross-origin
class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, allowed_origins: list[str]):
        super().__init__(app)
        self.allowed_origins = set(allowed_origins)

    # ajoute les headers de protection sur chaque reponse y compris les erreurs
    @staticmethod
    def _apply_headers(response, path: str):
        allow_hf = os.environ.get("APP_ALLOW_HF_FRAME", "").strip() == "1"
        csp = (
            CSP_POLICY.replace("frame-ancestors 'none'", "frame-ancestors 'self' https://huggingface.co https://*.hf.space")
            if allow_hf
            else CSP_POLICY
        )
        response.headers["Content-Security-Policy"] = csp
        response.headers["X-Content-Type-Options"] = "nosniff"
        if not allow_hf:
            response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=(), payment=(), usb=()"
        response.headers["Cross-Origin-Resource-Policy"] = "same-origin"
        if path.startswith("/api/assistant/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    async def dispatch(self, request: Request, call_next):
        origin = request.headers.get("origin", "").strip().rstrip("/")
        sec_fetch_site = request.headers.get("sec-fetch-site", "").strip().lower()
        if request.method in ("POST", "DELETE", "PUT", "PATCH"):
            allow_hf = os.environ.get("APP_ALLOW_HF_FRAME", "").strip() == "1"
            bad_origin = bool(origin and origin not in self.allowed_origins)
            # autorise sec-fetch-site cross-site uniquement dans un iframe hugging face avec origin exact autorise
            bad_cross_site = sec_fetch_site == "cross-site" and not (allow_hf and origin in self.allowed_origins)
            if bad_origin or bad_cross_site:
                resp = JSONResponse({"error": "Origine non autorisee."}, status_code=403)
                return self._apply_headers(resp, request.url.path)

        response = await call_next(request)
        return self._apply_headers(response, request.url.path)
