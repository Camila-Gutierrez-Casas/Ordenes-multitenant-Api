"""Valores para pruebas locales y CI; apuntan a los puertos que publica docker-compose."""

import os

for name, value in {
    "SECRET_KEY": "solo-para-pruebas-no-usar-en-produccion",
    "POSTGRES_DB": "orders",
    "POSTGRES_USER": "orders",
    "POSTGRES_PASSWORD": "orders-local",
    "POSTGRES_HOST": "127.0.0.1",
    "POSTGRES_PORT": "5434",
    "MONGO_URI": "mongodb://audit:audit-local@127.0.0.1:27018/?authSource=admin",
}.items():
    os.environ.setdefault(name, value)

from config.settings import *  # noqa: E402, F403
from config.settings import REST_FRAMEWORK  # noqa: E402

REST_FRAMEWORK["TEST_REQUEST_DEFAULT_FORMAT"] = "json"
MONGO_DB = "test_audit"
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]  # Pruebas más rápidas
