from django.contrib.auth.models import AbstractUser
from django.db import models


class Tenant(models.Model):
    """Empresa cliente. Todos los datos de negocio pertenecen a una."""

    name = models.CharField(max_length=120)
    slug = models.SlugField(unique=True)

    def __str__(self):
        return self.name


class User(AbstractUser):
    tenant = models.ForeignKey(
        Tenant, on_delete=models.PROTECT, null=True, blank=True, related_name="users"
    )
