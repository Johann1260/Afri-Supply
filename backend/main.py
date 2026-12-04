import os
from fastapi import FastAPI, HTTPException, Request
import hmac
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.staticfiles import StaticFiles
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded
from services.rate_limit import make_limiter
from starlette.middleware.base import BaseHTTPMiddleware
from contextlib import asynccontextmanager
from pathlib import Path
import logging, uvicorn

from config import get_settings
from database import get_redis, close_connections
from db.session import dispose_engine, get_sessionmaker
from sqlalchemy import select, text, update
from middleware.security import SecurityHeadersMiddleware
import db.contact_guard  # noqa: F401  (masquage des coordonnées dans les textes libres)
from routers import auth, products, orders, cart, payments, rfq, messages, notifications, suppliers, admin, blog, categories, favorites, websocket, reviews, otp
from routers import quotations, admin_management, realtime, delivery, finance, sourcing, admin_ops, disputes, addresses, trade_documents, extras

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger(__name__)
settings = get_settings()

# ── Sentry (observabilité production) ────────────────────────────────────────
import sentry_sdk
from sentry_sdk.integrations.fastapi import FastApiIntegration
from sentry_sdk.integrations.sqlalchemy import SqlalchemyIntegration

def _init_sentry():
    st = get_settings()
    if not st.sentry_dsn:
        return
    sentry_sdk.init(
        dsn=st.sentry_dsn,
        environment=st.sentry_environment or st.environment,
        release=os.environ.get("VERCEL_GIT_COMMIT_SHA") or None,
        integrations=[FastApiIntegration(), SqlalchemyIntegration()],
        traces_sample_rate=0.2,
        send_default_pii=False,   # RGPD — pas de données personnelles
        enable_logs=True,         # journaux liés aux erreurs et aux traces
    )
    logger.info("Sentry initialized")

_init_sentry()




# ── APScheduler — tâches récurrentes ─────────────────────────────────────────
from apscheduler.schedulers.asyncio import AsyncIOScheduler

_scheduler: AsyncIOScheduler | None = None

async def _release_expired_escrows_job():
    """Tâches de la chaîne de commande toutes les 6 h : séquestres expirés, commandes non acceptées
    sous 72 h, retards d'expédition, litiges anciens, virements non reçus."""
    try:
        from services.order_service import run_daily_jobs
        result = await run_daily_jobs(get_sessionmaker())
        logger.info(f"Scheduler: {result}")
    except Exception as e:
        logger.error(f"Scheduler jobs error: {e}")

async def _check_database():
    """Vérifie la connexion et que le schéma est à jour (les index et contraintes
    vivent dans les migrations Alembic, plus au démarrage de l'API)."""
    from db.models import User
    async with get_sessionmaker()() as session:
        version = (await session.execute(text("select version_num from alembic_version"))).scalar_one_or_none()
        if not version:
            raise RuntimeError("Schéma absent : lancer `alembic upgrade head`")
        # RBAC fail-closed : un admin sans rôle n'a aucun droit ; on rend explicite le rôle
        # superadmin des admins historiques (même règle qu'avant la bascule Postgres).
        res = await session.execute(update(User).where(User.user_type == "admin", User.admin_role.is_(None))
                                    .values(admin_role="superadmin"))
        await session.commit()
        if res.rowcount:
            logger.info(f"RBAC: {res.rowcount} admin(s) sans rôle migré(s) en superadmin")
        logger.info(f"PostgreSQL ready (schema {version})")


@asynccontextmanager
async def lifespan(app: FastAPI):
    import asyncio
    # ── Startup ──
    try:
        await asyncio.wait_for(_check_database(), timeout=15)
    except Exception as e:
        # En dev : on démarre en mode dégradé. En prod : le boot échoue.
        if settings.is_prod:
            raise
        logger.warning(f"PostgreSQL check failed ({type(e).__name__}: {e}) — API boots in degraded mode")
    try:
        await asyncio.wait_for(get_redis(), timeout=3)
    except Exception as e:
        logger.warning(f"Redis init failed at startup ({e}) — backoff handles retries")
    global _scheduler
    if settings.serverless:
        # Pas de processus permanent : la tâche planifiée de l'hébergeur appelle /api/cron/release-escrows
        logger.info("Serverless: escrow release driven by /api/cron/release-escrows")
    else:
        _scheduler = AsyncIOScheduler(timezone="Africa/Douala")
        _scheduler.add_job(_release_expired_escrows_job, "interval", hours=6, id="release_escrows")
        _scheduler.start()
        logger.info("APScheduler started (escrow release every 6h)")
    logger.info(f"AfriSupply API v2.0 ready ({settings.environment})")
    yield
    # ── Shutdown ──
    if _scheduler and _scheduler.running:
        _scheduler.shutdown(wait=False)
    await close_connections()
    await dispose_engine()


limiter = make_limiter(default_limits=["200/minute"])
app = FastAPI(title="AfriSupply API", version="2.0.0",
    docs_url="/docs" if not settings.is_prod else None,
    redoc_url="/redoc" if not settings.is_prod else None,
    lifespan=lifespan,
    # Télémétrie native de FastAPI coupée : Sentry trace déjà les requêtes, et sur Vercel
    # le fournisseur de logs OpenTelemetry du runtime fait planter chaque requête (500).
    telemetry={"tracing": False, "metrics": False, "logs": False},
)

# Rate limit handler
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# Middlewares
app.add_middleware(GZipMiddleware, minimum_size=1000)
app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET","POST","PUT","DELETE","OPTIONS","PATCH"],
    allow_headers=["Authorization","Content-Type","X-Requested-With","Accept-Language"],
    expose_headers=["X-RateLimit-Limit","X-RateLimit-Remaining"],
    max_age=600,
)

# Static files
# Repli disque local du stockage (sans Supabase). Seuls les dossiers publics sont servis :
# les pièces KYC (private_uploads/, et uploads/documents/ hérité) ne passent que par l'API admin.
# Avec Supabase Storage (et en sans-serveur, disque en lecture seule) : rien à servir ici.
if not (settings.storage_enabled or settings.serverless):
    for d in ("products", "blog"):
        Path(f"uploads/{d}").mkdir(parents=True, exist_ok=True)
        app.mount(f"/uploads/{d}", StaticFiles(directory=f"uploads/{d}"), name=f"uploads-{d}")

# Routers — all prefixed with /api to match frontend
PREFIX = "/api"
app.include_router(auth.router,          prefix=PREFIX)
app.include_router(products.router,      prefix=PREFIX)
app.include_router(orders.router,        prefix=PREFIX)
app.include_router(cart.router,          prefix=PREFIX)
app.include_router(delivery.router,      prefix=PREFIX)
app.include_router(payments.router,      prefix=PREFIX)
app.include_router(rfq.router,           prefix=PREFIX)
app.include_router(messages.router,      prefix=PREFIX)
app.include_router(notifications.router, prefix=PREFIX)
app.include_router(suppliers.router,     prefix=PREFIX)  # no prefix in router itself
app.include_router(admin.router,         prefix=PREFIX)
app.include_router(blog.router,          prefix=PREFIX)
app.include_router(categories.router,    prefix=PREFIX)
app.include_router(categories.stats_router, prefix=PREFIX)
app.include_router(favorites.router,     prefix=PREFIX)
app.include_router(reviews.router,       prefix=PREFIX)
app.include_router(otp.router,           prefix=PREFIX)
app.include_router(quotations.router,    prefix=PREFIX)
app.include_router(admin_management.router, prefix=PREFIX)
app.include_router(realtime.router,     prefix=PREFIX)
app.include_router(finance.router,      prefix=PREFIX)
app.include_router(sourcing.router,     prefix=PREFIX)
app.include_router(admin_ops.router,    prefix=PREFIX)
app.include_router(disputes.router,     prefix=PREFIX)
app.include_router(addresses.router,    prefix=PREFIX)
app.include_router(trade_documents.router, prefix=PREFIX)
app.include_router(extras.router,       prefix=PREFIX)
app.include_router(websocket.router)
# Même sitemap à l'adresse attendue par les moteurs de recherche (le site et l'API partagent le domaine)
app.add_api_route("/sitemap.xml", categories.sitemap, methods=["GET"], include_in_schema=False)

# ── Health check — requis pour load balancer / K8s / monitoring ─────────────
@app.get("/health", tags=["system"])
async def health():
    db_ok, redis_ok = True, False
    try:
        async with get_sessionmaker()() as session:
            await session.execute(select(1))
    except Exception:
        db_ok = False
    try:
        r = await get_redis()
        if r: await r.ping(); redis_ok = True
    except Exception:
        pass
    status = "ok" if db_ok else "degraded"
    return {"status": status, "db": db_ok, "cache": redis_ok}

# ── Tâche planifiée de l'hébergeur (remplace APScheduler en sans-serveur) ─────
@app.get(f"{PREFIX}/cron/release-escrows", tags=["system"], include_in_schema=False)
async def cron_release_escrows(request: Request):
    """Tâches quotidiennes (séquestres, annulations 72 h, retards, litiges, virements). Appelée par la tâche planifiée Vercel, qui envoie
    « Authorization: Bearer <CRON_SECRET> ». Fermée tant que le secret n'est pas configuré."""
    expected = settings.cron_secret
    if not expected or not hmac.compare_digest(request.headers.get("authorization", ""), f"Bearer {expected}"):
        raise HTTPException(401, "Non autorisé")
    from services.order_service import run_daily_jobs
    return await run_daily_jobs(get_sessionmaker())

# ── Seed : plus d'endpoint HTTP ──────────────────────────────────────────────
# Le seed crée un compte admin : il ne doit jamais être déclenchable à distance.
# En local : `python seed.py` depuis backend/ (refusé si ENVIRONMENT=production).
