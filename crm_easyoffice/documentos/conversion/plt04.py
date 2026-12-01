"""Turn Easy Office's PLT-04 Word template into a docxtpl template.

PLT-04 is a parking-space lease between two natural persons: the owner (the
lessor) and the client (the lessee). Easy Office is not a party. The
template has no markers, only 36 blanks, each its own run of sixteen
``\\_`` (a literal backslash before every underscore, OB-16). They are
replaced in order by the paths in ``BLANCOS``; the legal text stays as Easy
Office wrote it.

ASSUMPTION: pending validation with Easy Office. Each blank's meaning comes
from the words around it (OB-07, OB-14, OB-15); the filled example will
confirm it. ``BLANCOS`` is that mapping, in document order.
"""

from __future__ import annotations

from xml.sax.saxutils import escape

from . import comun
from . import ooxml

BLANCO = "\\_" * 16

_PARTE = [
    "nombre",
    "nacionalidad",
    # One blank before the RUT holds civil status and profession together.
    "estado_civil_profesion",
    "rut",
    "domicilio",
    "comuna",
    "region",
    "email",
]

# The 36 blanks, in document order → context path.
BLANCOS = [
    # Comparecencia: the date, the lessor, the lessee.
    "fecha",
    *(f"arrendador.{campo}" for campo in _PARTE),
    *(f"arrendatario.{campo}" for campo in _PARTE),
    # PRIMERO: the apartment, its address and its registration.
    "inmueble.numero_depto",
    "inmueble.direccion",
    "inmueble.comuna",
    "inmueble.region",
    "inmueble.fojas",
    "inmueble.numero",
    "inmueble.conservador",
    # The blank between the Conservador's city and "del año" (OB-14).
    "inmueble.registro",
    "inmueble.anio",
    # SEGUNDO: the parking space.
    "estacionamiento.numero",
    "estacionamiento.piso",
    # CUARTO: the rent and the lessor's bank account.
    "renta",
    "cuenta.tipo",
    "cuenta.banco",
    "cuenta.numero",
    "cuenta.correo_aviso",
    # SEXTO: term, start and renewal.
    "plazo_meses",
    "fecha_inicio",
    "renovacion_meses",
]

RESTOS = [r"\\_", r"_{3,}"]


def _blancos(doc: str) -> str:
    """Each blank run, in order, becomes its context path, keeping its format."""
    hallados = [m for m in ooxml.runs(doc) if ooxml.run_text(m.group(0)) == BLANCO]
    if len(hallados) != len(BLANCOS):
        msg = f"template drift: {len(hallados)} blanks, expected {len(BLANCOS)}"
        raise ValueError(msg)
    ediciones = []
    for run, ruta in zip(hallados, BLANCOS, strict=True):
        nuevo = ooxml.TEXT_RE.sub(
            lambda _, ruta=ruta: (
                f'<w:t xml:space="preserve">{escape(f"{{{{ {ruta} }}}}")}</w:t>'
            ),
            run.group(0),
            count=1,
        )
        ediciones.append((run.start(), run.end(), nuevo))
    return ooxml.splice(doc, ediciones)


def convertir(origen: bytes) -> bytes:
    """PLT-04 as Easy Office wrote it → the docxtpl template for version 1.

    Raises:
        ValueError: The template does not have the expected 36 blanks.
    """
    return comun.convertir(origen, [_blancos], RESTOS)
