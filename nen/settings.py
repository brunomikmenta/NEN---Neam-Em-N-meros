"""Configurações do NEN — NEAM em Números.

Dois "apelidos" de conexão apontam para o MESMO banco (neam_prod_old):
  * default -> esquema `nen`    : tabelas do próprio painel (contas, sessões).
  * neam    -> esquema `public` : dados do sistema do NEAM, usados só para leitura.
Assim as contas do painel nunca se misturam com o auth_user do sistema do NEAM.

A senha do banco NÃO fica aqui: o psycopg/libpq lê o arquivo pgpass.conf
(%APPDATA%\\postgresql\\pgpass.conf) automaticamente.
"""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def _carregar_env(caminho: Path) -> None:
    """Lê um arquivo .env simples (CHAVE=valor) sem dependências extras."""
    if not caminho.exists():
        return
    for linha in caminho.read_text(encoding="utf-8").splitlines():
        linha = linha.strip()
        if linha and not linha.startswith("#") and "=" in linha:
            chave, valor = linha.split("=", 1)
            os.environ.setdefault(chave.strip(), valor.strip())


_carregar_env(BASE_DIR / ".env")


def _gerar_chave() -> str:
    """Gera e guarda uma SECRET_KEY local na primeira execução."""
    from django.core.management.utils import get_random_secret_key

    arquivo = BASE_DIR / ".secret_key"
    if not arquivo.exists():
        arquivo.write_text(get_random_secret_key(), encoding="utf-8")
    return arquivo.read_text(encoding="utf-8").strip()


SECRET_KEY = os.environ.get("NEN_SECRET_KEY") or _gerar_chave()
DEBUG = os.environ.get("NEN_DEBUG", "1") == "1"
ALLOWED_HOSTS = ["127.0.0.1", "localhost"]

INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "painel",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "nen.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "painel.contexto.versao_estaticos",
            ],
        },
    },
]

WSGI_APPLICATION = "nen.wsgi.application"

_DB_COMUM = {
    "ENGINE": "django.db.backends.postgresql",
    "NAME": os.environ.get("NEN_DB_NAME", "neam_prod_old"),
    "USER": os.environ.get("NEN_DB_USER", "claude_dev"),
    "HOST": os.environ.get("NEN_DB_HOST", "localhost"),
    "PORT": os.environ.get("NEN_DB_PORT", "5432"),
}

DATABASES = {
    "default": {**_DB_COMUM, "OPTIONS": {"options": "-c search_path=nen"}},
    "neam": {**_DB_COMUM, "OPTIONS": {"options": "-c search_path=public"}},
}
# Nenhuma migração do painel deve tocar o esquema public.
DATABASE_ROUTERS = ["painel.roteador.RoteadorNen"]

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 10}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LOGIN_URL = "painel:entrar"
LOGIN_REDIRECT_URL = "painel:equipe"
LOGOUT_REDIRECT_URL = "painel:publico"

SESSION_COOKIE_HTTPONLY = True
SESSION_EXPIRE_AT_BROWSER_CLOSE = True
CSRF_COOKIE_HTTPONLY = True

LANGUAGE_CODE = "pt-br"
TIME_ZONE = "America/Sao_Paulo"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Grupos com menos pessoas que isto são somados em "Outros" (privacidade).
NEN_MINIMO_GRUPO = int(os.environ.get("NEN_MINIMO_GRUPO", "5"))
# Tempo (segundos) que as estatísticas ficam em cache na memória.
NEN_CACHE_SEGUNDOS = int(os.environ.get("NEN_CACHE_SEGUNDOS", "600"))
