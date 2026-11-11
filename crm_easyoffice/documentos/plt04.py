"""The values PLT-04 prints, each from exactly one source.

A parking-space lease between two natural persons: the owner (the lessor)
and the client (the lessee). Both sign; Easy Office is not a party and the
document carries no folio. The parties come from the client records; the
property, the space, the rent, the account and the terms from the case
(``Tramite.datos``, written by tramites.formularios.plt04). The account
number comes from ``Tramite.datos_reservados``; it is printed, so it is in
the document's snapshot, which the audit log never stores. The paths are
conversion.plt04.BLANCOS.

ASSUMPTION: pending validation with Easy Office. Names, nationality, civil
status, profession, addresses and dates print in upper case, as in the
service contracts' samples; emails as typed. The rent prints in figures and
words, "$30.000 (TREINTA MIL PESOS)", in its one blank (OB-15).
"""

from __future__ import annotations

from datetime import date
from typing import TYPE_CHECKING

from crm_easyoffice.clientes.models import Persona
from crm_easyoffice.tramites.formularios import plt04 as formulario

from . import comun
from . import formato
from .comun import DatosIncompletosError
from .models import Firmante

if TYPE_CHECKING:
    from crm_easyoffice.tramites.models import Tramite

PLANTILLA = "PLT-04"

DATOS_DE_PARTE = {
    "nacionalidad": "la nacionalidad",
    "estado_civil": "el estado civil",
    "profesion": "la profesión",
    "domicilio": "el domicilio",
    "comuna": "la comuna",
    "region": "la región",
    "email": "el correo",
}


def _parte(persona: Persona) -> dict[str, str]:
    civil = comun.persona(persona)
    return {
        **civil,
        "estado_civil_profesion": f"{civil['estado_civil']}, {civil['profesion']}",
        "domicilio": formato.mayusculas(persona.domicilio),
        "comuna": formato.mayusculas(persona.comuna),
        "region": formato.mayusculas(persona.region),
        "email": persona.email,
    }


def _problemas(nombre: str, persona: Persona | None) -> list[str]:
    if persona is None:
        return [f"El {nombre} ya no está registrado."]
    faltan = [
        texto for campo, texto in DATOS_DE_PARTE.items() if not getattr(persona, campo)
    ]
    return [f"Al {nombre} le falta {', '.join(faltan)}."] if faltan else []


def contexto(tramite: Tramite) -> comun.Contexto:
    """Resolve every PLT-04 field for the case.

    Raises:
        DatosIncompletosError: A party is missing, lacks what the lease
            prints, or the account number is missing.
    """
    datos = tramite.datos
    arrendador = Persona.objects.filter(pk=datos.get("arrendador")).first()
    arrendatario = Persona.objects.filter(pk=datos.get("arrendatario")).first()
    problemas = _problemas("arrendador", arrendador) + _problemas(
        "arrendatario",
        arrendatario,
    )
    numero = tramite.datos_reservados.get("cuenta_numero", "")
    if not numero:
        problemas.append("Falta el número de la cuenta del arrendador.")
    if problemas:
        raise DatosIncompletosError(problemas)
    inmueble = datos["inmueble"]
    cuenta = datos["cuenta"]
    renta = datos["renta"]

    return comun.Contexto(
        valores={
            "fecha": formato.fecha_larga(date.fromisoformat(datos["fecha"])),
            "arrendador": _parte(arrendador),
            "arrendatario": _parte(arrendatario),
            "inmueble": {
                "numero_depto": formato.mayusculas(inmueble["numero_depto"]),
                "direccion": formato.mayusculas(inmueble["direccion"]),
                "comuna": formato.mayusculas(inmueble["comuna"]),
                "region": formato.mayusculas(inmueble["region"]),
                "fojas": inmueble["fojas"],
                "numero": inmueble["numero"],
                "conservador": formato.mayusculas(inmueble["conservador"]),
                "registro": inmueble["registro"],
                "anio": str(inmueble["anio"]),
            },
            "estacionamiento": {
                "numero": formato.mayusculas(datos["estacionamiento"]["numero"]),
                "piso": formato.mayusculas(datos["estacionamiento"]["piso"]),
            },
            "renta": (
                f"${formato.pesos(renta)} ({formato.monto_en_letras(renta)} PESOS)"
            ),
            "cuenta": {
                "tipo": formulario.TIPOS_CUENTA[cuenta["tipo"]],
                "banco": formato.mayusculas(cuenta["banco"]),
                "numero": numero,
                "correo_aviso": cuenta["correo_aviso"],
            },
            "plazo_meses": str(datos["plazo_meses"]),
            "fecha_inicio": formato.fecha_larga(
                date.fromisoformat(datos["fecha_inicio"]),
            ),
            "renovacion_meses": str(datos["renovacion_meses"]),
        },
        imagenes={},
        fuentes={
            "tramite": tramite.pk,
            "cliente": tramite.cliente_id,
            "persona_arrendador": arrendador.pk,
            "persona_arrendatario": arrendatario.pk,
        },
        firmantes=[
            (arrendador, Firmante.Rol.ARRENDADOR),
            (arrendatario, Firmante.Rol.ARRENDATARIO),
        ],
    )
