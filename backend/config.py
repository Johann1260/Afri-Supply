from pydantic_settings import BaseSettings
from functools import lru_cache
from typing import List

class Settings(BaseSettings):
    # App
    environment: str = "development"
    frontend_url: str = "http://localhost:3000"
    admin_email: str = "admin@afrisupply.com"

    # MongoDB
    mongo_url: str = ""          # legacy — supprimé après la bascule vers Postgres
    db_name: str = "afrisupply"

    # PostgreSQL (Supabase). Ex : postgresql+asyncpg://postgres:***@db.<ref>.supabase.co:5432/postgres
    # Utiliser la connexion directe ou le pooler en mode *session* (asyncpg + prepared statements).
    database_url: str = ""
    db_pool_size: int = 5
    db_max_overflow: int = 5
    # Hébergement sans serveur (Vercel) : pas de pool côté API (le pooler Supabase en mode
    # transaction s'en charge) et pas de minuteur interne (une tâche planifiée appelle /api/cron/*).
    serverless: bool = False
    # Secret partagé avec la tâche planifiée (Vercel l'envoie en « Authorization: Bearer … »).
    cron_secret: str = ""

    # Redis
    redis_url: str = "redis://localhost:6379"
    # Stockage commun des quotas de débit (ex. redis://…). Vide : mémoire de chaque instance.
    rate_limit_storage_uri: str = ""

    # JWT
    jwt_secret: str
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 7

    # Stripe
    stripe_api_key: str = ""
    stripe_webhook_secret: str = ""

    # Resend
    resend_api_key: str = ""

    # CORS
    allowed_origins: str = ""

    # OpenAI
    openai_api_key: str = ""

    # Twilio (SMS/WhatsApp OTP)
    twilio_account_sid: str = ""
    twilio_auth_token: str = ""
    twilio_phone_number: str = ""
    twilio_whatsapp_number: str = ""

    # Termii (SMS des codes de vérification). Sans clé : Twilio si configuré, sinon le code
    # n'est envoyé nulle part (il est écrit dans le journal en développement seulement).
    termii_api_key: str = ""
    termii_sender_id: str = "AfriSupply"     # identifiant d'expéditeur approuvé par Termii
    termii_base_url: str = "https://api.ng.termii.com"
    termii_channel: str = "generic"         # « dnd » : canal transactionnel (selon le pays)

    # Notch Pay (Mobile Money MTN / Orange confirmé automatiquement). Sans clé : confirmation
    # manuelle du Mobile Money par un admin.
    notchpay_public_key: str = ""
    notchpay_private_key: str = ""          # en-tête X-Grant (opérations sensibles)
    notchpay_webhook_secret: str = ""       # vérifie x-notch-signature
    notchpay_base_url: str = "https://api.notchpay.co"

    # Virement bancaire : réservé aux commandes d'au moins ce montant, stock réservé 72 h
    bank_transfer_min_xaf: int = 500_000
    bank_transfer_hold_hours: int = 72
    bank_name: str = ""
    bank_account_holder: str = "AfriSupply"
    bank_account_number: str = ""           # RIB / IBAN du compte séquestre
    bank_swift: str = ""

    # Trade Assurance
    escrow_hold_days: int = 14

    # Monitoring
    sentry_dsn: str = ""
    sentry_environment: str = ""   # ex. preprod ; vide : reprend ENVIRONMENT

    # FX (XAF -> USD for Stripe) -- taux BEAC reel: 655.957 XAF/EUR ~ 610 XAF/USD
    xaf_usd_rate: float = 610.0

    # Supabase (Storage + Realtime). Sans URL ni clé service : stockage disque local et
    # temps réel par le WebSocket intégré (dev, tests).
    supabase_url: str = ""                  # https://<ref>.supabase.co
    supabase_service_role_key: str = ""     # clé service_role (secrète, serveur uniquement)
    supabase_anon_key: str = ""             # clé publishable/anon (publique) : remise au navigateur
    # Secret HS256 du projet (Settings → JWT Keys → Legacy JWT secret) : signe les jetons
    # Realtime remis au navigateur pour s'abonner à son canal privé.
    supabase_jwt_secret: str = ""
    realtime_token_minutes: int = 60

    @property
    def storage_enabled(self) -> bool:
        return bool(self.supabase_url and self.supabase_service_role_key)

    @property
    def realtime_enabled(self) -> bool:
        return bool(self.storage_enabled and self.supabase_jwt_secret and self.supabase_anon_key)

    @property
    def notchpay_enabled(self) -> bool:
        return bool(self.notchpay_public_key)

    @property
    def bank_transfer_enabled(self) -> bool:
        return bool(self.bank_name and self.bank_account_number)

    @property
    def is_prod(self) -> bool:
        return self.environment.lower() == "production"

    @property
    def cors_origins(self) -> List[str]:
        if self.allowed_origins:
            return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]
        if self.is_prod:
            return ["https://afrisupply.com", "https://afri-supply.vercel.app"]
        return ["http://localhost:3000", "http://localhost:5173",
                "https://afrisupply.com", "https://afri-supply.vercel.app"]

    class Config:
        env_file = ".env"
        extra = "ignore"


@lru_cache
def get_settings() -> Settings:
    return Settings()
