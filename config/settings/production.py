from .base import *  # noqa

DEBUG = False

# Fly.io termina TLS en su proxy y reenvía por HTTP interno; sin esto,
# SECURE_SSL_REDIRECT generaría un loop infinito de redirecciones.
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

SECURE_HSTS_SECONDS        = 31536000
SECURE_SSL_REDIRECT         = True
SESSION_COOKIE_SECURE       = True
CSRF_COOKIE_SECURE          = True
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD         = True

CSRF_TRUSTED_ORIGINS = env.list("CSRF_TRUSTED_ORIGINS", default=[])

# Errores 500 con su traceback en los logs de Fly (sin esto, Django con DEBUG=False no los imprime).
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"consola": {"class": "logging.StreamHandler"}},
    "loggers": {
        "django.request": {"handlers": ["consola"], "level": "ERROR", "propagate": False},
        "apps": {"handlers": ["consola"], "level": "INFO", "propagate": False},
    },
}
