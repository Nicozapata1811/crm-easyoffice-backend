"""The values PLT-05 prints, each from exactly one source.

A shareholders' agreement of the client company (a SpA): its shareholders,
the articles they change and the agent who registers the change. Every
shareholder signs; Easy Office is not a party, and the document carries no
folio. The company and the shareholders come from the client records; the
articles, the agent, the city and the date from the case (``Tramite.datos``,
written by tramites.formularios.plt05). The paths are
conversion.plt05.MARCADORES, ACCIONISTA and ARTICULOS.

ASSUMPTION: pending validation with Easy Office. People's names and civil
data print in upper case, as in the service contracts' samples; company
names print as typed. The capital prints in figures and in words.
"""

from __future__ import annotations

from datetime import date
from typing import TYPE_CHECKING
from typing import Any

from crm_easyoffice.tramites.formularios import plt05 as formulario

from . import comun
from . import formato
from .comun import Contexto
from .comun import DatosIncompletosError
from .models import Firmante

if TYPE_CHECKING:
    from crm_easyoffice.clientes.models import Persona
    from crm_easyoffice.tramites.models import Tramite

PLANTILLA = "PLT-05"

# What the agreement prints about each shareholder, besides name and RUT.
DATOS_CIVILES = {
    "nacionalidad": "la nacionalidad",
    "estado_civil": "el estado civil",
    "profesion": "la profesión",
    "domicilio": "el domicilio",
    "comuna": "la comuna",
    "region": "la región",
}


def _faltantes(persona: Persona) -> list[str]:
    return [
        nombre for campo, nombre in DATOS_CIVILES.items() if not getattr(persona, campo)
    ]


def _accionista(persona: Persona, datos: dict[str, Any]) -> dict[str, str]:
    capital = datos["capital"]
    return {
        **comun.persona(persona),
        "domicilio": formato.mayusculas(persona.domicilio),
        "comuna": formato.mayusculas(persona.comuna),
        "region": formato.mayusculas(persona.region),
        "acciones": formato.pesos(datos["acciones"]),
        "capital": f"{formato.pesos(capital)} ({formato.monto_en_letras(capital)})",
    }


def _articulo(articulo: dict[str, Any]) -> dict[str, str]:
    """An article as it prints; a RUT takes its dots."""
    return {
        clave: formato.rut(valor) if clave.endswith("rut") else str(valor)
        for clave, valor in articulo.items()
    }


def contexto(tramite: Tramite) -> Contexto:
    """Resolve every PLT-05 field for the case.

    Raises:
        DatosIncompletosError: A shareholder is missing, or lacks the civil
            data the agreement prints.
    """
    datos = tramite.datos
    empresa = tramite.cliente.empresa
    if empresa is None:
        raise DatosIncompletosError(["El cliente del acuerdo no es una empresa."])
    accionistas = formulario.accionistas_de(datos)
    problemas = []
    for indice, (persona, _) in enumerate(accionistas, start=1):
        if persona is None:
            problemas.append(f"El accionista {indice} ya no está registrado.")
        elif faltan := _faltantes(persona):
            problemas.append(
                f"A {persona.nombre_completo} le falta {', '.join(faltan)}.",
            )
    if problemas:
        raise DatosIncompletosError(problemas)
    mandatario = datos["mandatario"]

    return Contexto(
        valores={
            "empresa": {"razon_social": empresa.razon_social},
            "ciudad": formato.mayusculas(datos["ciudad"]),
            "fecha": formato.fecha_larga(date.fromisoformat(datos["fecha"])),
            "numero_accionistas": str(len(accionistas)),
            "accionistas": [_accionista(persona, a) for persona, a in accionistas],
            "articulos": [_articulo(articulo) for articulo in datos["articulos"]],
            "mandatario": {
                "nombre": formato.mayusculas(mandatario["nombre"]),
                "rut": formato.rut(mandatario["rut"]),
            },
        },
        imagenes={},
        fuentes={
            "tramite": tramite.pk,
            "cliente": tramite.cliente_id,
            "empresa": empresa.pk,
            "personas_accionistas": [persona.pk for persona, _ in accionistas],
        },
        firmantes=[(persona, Firmante.Rol.ACCIONISTA) for persona, _ in accionistas],
    )
