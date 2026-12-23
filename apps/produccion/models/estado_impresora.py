from django.db import models

from .impresora import Impresora


class EstadoImpresora(models.Model):
    """Última foto de lo que hace una impresora, enviada por el puente del taller."""

    class Estado(models.TextChoices):
        LIBRE       = "libre",       "Libre"
        PREPARANDO  = "preparando",  "Preparando"
        IMPRIMIENDO = "imprimiendo", "Imprimiendo"
        PAUSADA     = "pausada",     "En pausa"
        TERMINADA   = "terminada",   "Terminó"
        FALLIDA     = "fallida",     "Falló"
        APAGADA     = "apagada",     "Apagada"

    impresora         = models.OneToOneField(Impresora, on_delete=models.CASCADE, primary_key=True, related_name="en_vivo")
    estado            = models.CharField(max_length=20, choices=Estado.choices)
    trabajo           = models.CharField(max_length=200, blank=True)
    avance            = models.PositiveSmallIntegerField(default=0)
    minutos_restantes = models.PositiveIntegerField(null=True, blank=True)
    capa              = models.PositiveIntegerField(null=True, blank=True)
    capas             = models.PositiveIntegerField(null=True, blank=True)
    temp_boquilla     = models.PositiveSmallIntegerField(null=True, blank=True)
    temp_cama         = models.PositiveSmallIntegerField(null=True, blank=True)
    codigo_error      = models.CharField(max_length=20, blank=True)
    filamentos        = models.JSONField(default=list, blank=True)
    reportado_en      = models.DateTimeField()

    class Meta:
        verbose_name        = "Estado de impresora"
        verbose_name_plural = "Estados de impresoras"

    def __str__(self):
        return f"{self.impresora}: {self.get_estado_display()}"
