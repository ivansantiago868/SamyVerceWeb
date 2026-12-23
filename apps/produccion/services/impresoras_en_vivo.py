"""Estado en vivo de las impresoras: lo que se muestra en el panel del taller."""
import datetime
from dataclasses import dataclass

from django.utils import timezone

from apps.produccion.models import EstadoImpresora, Impresora
from apps.produccion.services.taller import empresa_del_usuario

Estado = EstadoImpresora.Estado
# El puente reporta al menos una vez por minuto; pasado este tiempo, el dato ya no es confiable.
VIGENCIA = datetime.timedelta(minutes=3)
CON_TRABAJO = (Estado.PREPARANDO, Estado.IMPRIMIENDO, Estado.PAUSADA)
REQUIEREN_ATENCION = (Estado.FALLIDA, Estado.PAUSADA, Estado.TERMINADA)


@dataclass(frozen=True)
class TarjetaImpresora:
    impresora: Impresora
    en_vivo: EstadoImpresora | None
    sin_senal: bool

    @property
    def activa(self) -> bool:
        """Hay un trabajo en curso y el dato es reciente."""
        return self.vigente and self.en_vivo.estado in CON_TRABAJO

    @property
    def vigente(self) -> bool:
        return self.en_vivo is not None and not self.sin_senal

    @property
    def requiere_atencion(self) -> bool:
        return self.vigente and self.en_vivo.estado in REQUIEREN_ATENCION

    @property
    def termina_a(self) -> datetime.datetime | None:
        if not self.activa or self.en_vivo.minutos_restantes is None:
            return None
        return self.en_vivo.reportado_en + datetime.timedelta(minutes=self.en_vivo.minutos_restantes)


def tarjetas_de_impresoras(usuario) -> list[TarjetaImpresora]:
    empresa = empresa_del_usuario(usuario)
    consulta = Impresora.objects.filter(activa=True, tipo=Impresora.Tipo.FILAMENTO).select_related("en_vivo")
    if empresa is not None:
        consulta = consulta.filter(empresa=empresa)
    limite = timezone.now() - VIGENCIA
    return [_tarjeta(impresora, limite) for impresora in consulta]


def _tarjeta(impresora: Impresora, limite: datetime.datetime) -> TarjetaImpresora:
    en_vivo = getattr(impresora, "en_vivo", None)
    return TarjetaImpresora(impresora, en_vivo, en_vivo is not None and en_vivo.reportado_en < limite)
