"""The shareholders' agreement's request form (PLT-05).

The shareholders of a SpA (the client) agree to change its statutes: who
represents it, its name, its trade name. Every shareholder signs; Easy
Office is not a party. The articles are chosen per case and print in the
order chosen (OB-08).

Easy Office also mentioned removing a shareholder and adjusting the capital
but sent no text for them: they are not offered. A new article is one entry
in ``ARTICULOS`` here and its paragraph in documentos.conversion.plt05.
"""

from __future__ import annotations

from typing import TYPE_CHECKING
from typing import Any

from django.utils import timezone
from rest_framework import serializers

from crm_easyoffice.clientes.api.serializers import RutField
from crm_easyoffice.clientes.models import Persona

from . import comun

if TYPE_CHECKING:
    from datetime import date

    from crm_easyoffice.clientes.models import Cliente
    from crm_easyoffice.tramites.models import Tramite

PLANTILLA = "PLT-05"

REPRESENTANTE = "representante"
RAZON_SOCIAL = "razon_social"
NOMBRE_FANTASIA = "nombre_fantasia"

SIN_ACCIONISTAS = "Agrega al menos un accionista."
ACCIONISTA_REPETIDO = "Este accionista ya está en la lista."
SIN_ARTICULOS = "Elige al menos una materia que el acuerdo modifica."
ARTICULO_REPETIDO = "Esta materia ya está en el acuerdo."
MISMO_NOMBRE = "El nombre nuevo debe ser distinto del actual."

# ``datos`` paths that identify someone or the company, and how
# migracion.anonimizacion replaces each. The shareholders are not here: the
# case names them by id.
CLAVES_SENSIBLES = {
    "articulos.saliente": "nombre",
    "articulos.entrante_nombre": "nombre",
    "articulos.entrante_rut": "rut",
    "articulos.nueva": "razon_social",
    "articulos.actual": "razon_social",
    "articulos.nuevo": "razon_social",
    "mandatario.nombre": "nombre",
    "mandatario.rut": "rut",
    "ciudad": "comuna",
}
CLAVES_CONSERVADAS = {
    "personas",
    "fecha",
    "accionistas.persona",
    "accionistas.acciones",
    "accionistas.capital",
    "articulos.tipo",
}


class AccionistaSerializer(comun.PersonaCivilSerializer):
    acciones = serializers.IntegerField(min_value=1, max_value=comun.MAX_MONTO)
    capital = serializers.IntegerField(min_value=1, max_value=comun.MAX_MONTO)


class CambioRepresentanteSerializer(serializers.Serializer):
    """Article: the legal representative and manager is replaced."""

    saliente = serializers.CharField(max_length=200)
    entrante_nombre = serializers.CharField(max_length=200)
    entrante_rut = RutField()


class CambioRazonSocialSerializer(serializers.Serializer):
    """Article: a new company name; the current one is the client's record."""

    nueva = serializers.CharField(max_length=255)


class CambioNombreFantasiaSerializer(serializers.Serializer):
    """Article: a new trade name, replacing the current one."""

    actual = serializers.CharField(max_length=255)
    nuevo = serializers.CharField(max_length=255)

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        if attrs["actual"].strip().casefold() == attrs["nuevo"].strip().casefold():
            raise serializers.ValidationError({"nuevo": MISMO_NOMBRE})
        return attrs


# Article type → its fields and how the case screens name it. Combinable, at
# most one of each, in the order the executive chose.
ARTICULOS: dict[str, tuple[type[serializers.Serializer], str]] = {
    REPRESENTANTE: (CambioRepresentanteSerializer, "Cambio de representante legal"),
    RAZON_SOCIAL: (CambioRazonSocialSerializer, "Cambio de razón social"),
    NOMBRE_FANTASIA: (CambioNombreFantasiaSerializer, "Cambio de nombre de fantasía"),
}


class ArticuloField(serializers.Field):
    """An article: ``tipo`` and the fields that type asks for."""

    def to_internal_value(self, data: Any) -> dict[str, Any]:
        tipo = data.get("tipo") if isinstance(data, dict) else None
        if tipo not in ARTICULOS:
            raise serializers.ValidationError({"tipo": "Elige una materia."})
        serializer = ARTICULOS[tipo][0](data=data)
        serializer.is_valid(raise_exception=True)
        return {"tipo": tipo, **serializer.validated_data}

    def to_representation(self, value: dict[str, Any]) -> dict[str, Any]:
        return value


class Serializer(serializers.Serializer):
    """A shareholders' agreement an executive files or edits for a SpA."""

    ciudad = serializers.CharField(max_length=100)
    fecha = serializers.DateField(required=False)
    accionistas = AccionistaSerializer(many=True)
    articulos = serializers.ListField(child=ArticuloField())
    mandatario = comun.NombreYRutSerializer()

    def validate_fecha(self, valor: date) -> date:
        return comun.fecha_documento(valor)

    def validate_accionistas(self, valor: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if not valor:
            raise serializers.ValidationError(SIN_ACCIONISTAS)
        vistos: set[str] = set()
        errores: list[dict[str, list[str]]] = []
        for accionista in valor:
            repetido = accionista["rut"] in vistos
            errores.append({"rut": [ACCIONISTA_REPETIDO]} if repetido else {})
            vistos.add(accionista["rut"])
        if any(errores):
            raise serializers.ValidationError(errores)
        return valor

    def validate_articulos(self, valor: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if not valor:
            raise serializers.ValidationError(SIN_ARTICULOS)
        tipos = [articulo["tipo"] for articulo in valor]
        if len(set(tipos)) != len(tipos):
            raise serializers.ValidationError(ARTICULO_REPETIDO)
        return valor

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        attrs.setdefault("fecha", timezone.localdate())
        return attrs


def guardar(cliente: Cliente, datos: dict[str, Any]) -> dict[str, Any]:
    """Save the shareholders; return what the case keeps.

    Raises:
        comun.DatosDePersonaError: A shareholder is on record with other data.
    """
    accionistas = []
    for indice, accionista in enumerate(datos["accionistas"]):
        persona = comun.guardar_parte(cliente, f"accionistas.{indice}", accionista)
        accionistas.append(
            {
                "persona": persona.pk,
                "acciones": accionista["acciones"],
                "capital": accionista["capital"],
            },
        )
    return {
        "personas": [accionista["persona"] for accionista in accionistas],
        "ciudad": datos["ciudad"].strip(),
        "fecha": datos["fecha"].isoformat(),
        "accionistas": accionistas,
        "articulos": [dict(articulo) for articulo in datos["articulos"]],
        "mandatario": dict(datos["mandatario"]),
    }


def prefill(cliente: Cliente) -> dict[str, Any]:
    """The company as on record: its name heads the agreement."""
    empresa = cliente.empresa
    return {
        "empresa": {
            "rut": empresa.rut,
            "razon_social": empresa.razon_social,
            "nombre_fantasia": empresa.nombre_fantasia,
        },
    }


def accionistas_de(
    datos: dict[str, Any],
) -> list[tuple[Persona | None, dict[str, Any]]]:
    """Each shareholder's person, as on record now, with their shares."""
    personas = Persona.objects.in_bulk([a["persona"] for a in datos["accionistas"]])
    return [(personas.get(a["persona"]), a) for a in datos["accionistas"]]


def valores(tramite: Tramite, *, con_reservados: bool = True) -> dict[str, Any]:
    """A saved case as the form's payload, with its people as on record now."""
    datos = tramite.datos
    return {
        **prefill(tramite.cliente),
        "ciudad": datos["ciudad"],
        "fecha": datos["fecha"],
        "accionistas": [
            {
                **comun.ficha(persona),
                "acciones": accionista["acciones"],
                "capital": accionista["capital"],
            }
            for persona, accionista in accionistas_de(datos)
        ],
        "articulos": datos["articulos"],
        "mandatario": datos["mandatario"],
    }


def resumen(tramite: Tramite) -> list[dict[str, str]]:
    """The agreement in a few lines, for the case screens."""
    datos = tramite.datos
    lineas = [
        comun.linea(
            f"Accionista {indice}",
            f"{persona or '—'}, {comun.entero(accionista['acciones'])} acciones, "
            f"{comun.pesos(accionista['capital'])}",
        )
        for indice, (persona, accionista) in enumerate(accionistas_de(datos), start=1)
    ]
    lineas += [
        comun.linea(f"Artículo {indice}", ARTICULOS[articulo["tipo"]][1])
        for indice, articulo in enumerate(datos["articulos"], start=1)
    ]
    mandatario = datos["mandatario"]
    return [
        *lineas,
        comun.linea("Mandatario", f"{mandatario['nombre']} ({mandatario['rut']})"),
        comun.linea("Ciudad", datos["ciudad"]),
        comun.linea("Fecha del documento", comun.fecha_corta(datos["fecha"])),
    ]
