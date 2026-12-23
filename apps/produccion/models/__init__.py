# models/__init__.py
# Exporta todos los modelos para que Django los detecte
# y para que se puedan importar como: from apps.produccion.models import Cliente

from .empresa          import Empresa, MiEmpresa, PerfilUsuario
from .cliente          import Cliente
from .impresora        import Impresora
from .estado_impresora import EstadoImpresora
from .material         import TipoMaterial, Material
from .insumo           import Insumo
from .gasto            import Gasto
from .variables_fijas  import VariablesFijas
from .inventario_pieza import InventarioPieza, PiezaImagen
from .pedido           import Pedido, PedidoMaterial
from .venta_tarea      import Venta, Tarea
from .figura           import CategoriaFigura, EtiquetaFigura, Figura, FiguraImagen, FiguraPieza, FiguraPiezaMaterial, FiguraArchivo3MF, FiguraColor, FiguraTipo
from .diseno3d         import Diseno3D

__all__ = [
    "Empresa", "MiEmpresa", "PerfilUsuario",
    "Cliente", "Impresora", "EstadoImpresora",
    "TipoMaterial", "Material",
    "Insumo", "Gasto",
    "VariablesFijas", "InventarioPieza", "PiezaImagen",
    "Pedido", "PedidoMaterial", "Venta", "Tarea",
    "CategoriaFigura", "EtiquetaFigura", "Figura", "FiguraImagen", "FiguraPieza", "FiguraPiezaMaterial", "FiguraArchivo3MF",
    "FiguraColor", "FiguraTipo",
    "Diseno3D",
]
