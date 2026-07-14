from .base import ReglaDesagregacion
from .consulta_cantidad_menor import ReglaConsultaCantidadMenor
from .consulta_psicologia_cantidad_mayor_15 import (
    ReglaConsultaPsicologiaCantidadMayor15,
)
from .consulta_psicologia_cantidad_menor_igual_15 import (
    ReglaConsultaPsicologiaCantidadMenor15,
)
from .contiene_curaci import ReglaDescripcionCuraci
from .contiene_domicili import ReglaDescripcionDomicili
from .contiene_terapia_codigo_osi import ReglaDescripcionTerapiaFiltroCodigos
from .traslados_cantidad_menor_21 import ReglaTrasladosConCantidadMenor21

__all__ = [
    "ReglaDesagregacion",
    "ReglaConsultaCantidadMenor",
    "ReglaConsultaPsicologiaCantidadMayor15",
    "ReglaConsultaPsicologiaCantidadMenor15",
    "ReglaDescripcionCuraci",
    "ReglaDescripcionDomicili",
    "ReglaDescripcionTerapiaFiltroCodigos",
    "ReglaTrasladosConCantidadMenor21",
]
