from django.contrib.auth.models import User
from django.db import models
from django.db.models.signals import post_delete
from django.dispatch import receiver

from config.google_drive_storage import borrar_archivo_drive


class Empresa(models.Model):
    nombre    = models.CharField(max_length=255, verbose_name="Nombre / Razón social")
    nit       = models.CharField(max_length=30, blank=True, verbose_name="NIT")
    email     = models.EmailField(blank=True)
    telefono  = models.CharField(max_length=20, blank=True, verbose_name="Teléfono")
    direccion = models.TextField(blank=True, verbose_name="Dirección")
    logo      = models.ImageField(upload_to="empresas/logos/", null=True, blank=True, verbose_name="Logo")
    activa    = models.BooleanField(default=True, verbose_name="Activa")
    creado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering            = ["nombre"]
        verbose_name        = "Empresa"
        verbose_name_plural = "Empresas"

    def __str__(self):
        return self.nombre

    def save(self, *args, **kwargs):
        logo_anterior = None
        if self.pk:
            try:
                anterior_obj = Empresa.objects.only("logo").get(pk=self.pk)
                if anterior_obj.logo.name != self.logo.name:
                    logo_anterior = anterior_obj.logo
            except Empresa.DoesNotExist:
                pass
        super().save(*args, **kwargs)
        if logo_anterior:
            borrar_archivo_drive(logo_anterior)


class MiEmpresa(Empresa):
    """Vista de la propia empresa en el admin: cada empresa edita sus datos y su logo."""

    class Meta:
        proxy               = True
        verbose_name        = "Mi empresa"
        verbose_name_plural = "Mi empresa"


@receiver(post_delete, sender=Empresa)
def borrar_logo_empresa(sender, instance, **kwargs):
    borrar_archivo_drive(instance.logo)


class PerfilUsuario(models.Model):
    usuario = models.OneToOneField(User, on_delete=models.CASCADE, related_name="perfil")
    empresa = models.ForeignKey(
        Empresa,
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name="usuarios",
        verbose_name="Empresa",
    )

    class Meta:
        verbose_name        = "Perfil de usuario"
        verbose_name_plural = "Perfiles de usuario"

    def __str__(self):
        return f"{self.usuario.username} — {self.empresa}"
