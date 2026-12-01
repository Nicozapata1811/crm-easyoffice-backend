"""The parking-space lease's request form (PLT-04).

The client, a natural person, leases a parking space from its owner, another
natural person (the template says "cédula nacional de identidad" for both).
Easy Office is not a party. The lessor's bank account number is reserved:
the case keeps it in ``Tramite.datos_reservados``, which the audit log
masks, and it is never logged.

ASSUMPTION: pending validation with Easy Office. The client is the lessee
(``tipos_cliente: ["persona"]``); each blank's meaning is read from the
template's text (OB-07) until the filled example confirms it.
"""

from __future__ import annotations

from datetime import date
from typing import TYPE_CHECKING
from typing import Any

from django.utils import timezone
from rest_framework import serializers

from crm_easyoffice.clientes.models import Persona
from crm_easyoffice.contratos.services import calcular_vencimiento

from . import comun

if TYPE_CHECKING:
    from crm_easyoffice.clientes.models import Cliente
    from crm_easyoffice.tramites.models import Tramite

PLANTILLA = "PLT-04"

# ASSUMPTION: pending validation with Easy Office. The registry the title is
# recorded in, the blank between the Conservador's city and "del año"
# (OB-14).
REGISTRO_POR_DEFECTO = "Registro de Propiedad"

TIPOS_CUENTA = {
    "corriente": "corriente",
    "vista": "vista",
    "ahorro": "de ahorro",
    "rut": "RUT",
}

NO_ES_EL_CLIENTE = "El arrendatario es el cliente: su RUT debe ser el de la ficha."
CUENTA_INVALIDA = (
    "Escribe el número de cuenta: de 4 a 20 dígitos, puede llevar guiones."
)
PRIMER_ANIO = 1850

# ``datos`` paths that identify a place or a third party, and how
# migracion.anonimizacion replaces each. The parties are not here: the case
# names them by id. The account number is not in ``datos`` at all.
CLAVES_SENSIBLES = {
    "inmueble.direccion": "direccion",
    "inmueble.numero_depto": "texto",
    "inmueble.fojas": "texto",
    "inmueble.numero": "texto",
    "cuenta.correo_aviso": "correo",
    "estacionamiento.numero": "texto",
    "inmueble.comuna": "comuna",
    "inmueble.region": "region",
    "inmueble.conservador": "comuna",
}
CLAVES_CONSERVADAS = {
    "personas",
    "arrendador",
    "arrendatario",
    "fecha",
    "inmueble.registro",
    "inmueble.anio",
    "estacionamiento.piso",
    "renta",
    "cuenta.tipo",
    "cuenta.banco",
    "cuenta.final",
    "plazo_meses",
    "fecha_inicio",
    "renovacion_meses",
}
# ``datos_reservados`` keys, all replaced by migracion.anonimizacion.
CLAVES_RESERVADAS = {"cuenta_numero"}


class ParteSerializer(comun.PersonaCivilSerializer):
    """A party of the lease: the template prints their email too."""

    email = serializers.EmailField()


class InmuebleSerializer(serializers.Serializer):
    """The apartment the parking space belongs to, and its title's registration."""

    numero_depto = serializers.CharField(max_length=20)
    direccion = serializers.CharField(max_length=255)
    comuna = serializers.CharField(max_length=100)
    region = serializers.CharField(max_length=100)
    fojas = serializers.CharField(max_length=20)
    numero = serializers.CharField(max_length=20)
    conservador = serializers.CharField(max_length=100)
    registro = serializers.CharField(
        max_length=100,
        required=False,
        default=REGISTRO_POR_DEFECTO,
    )
    anio = serializers.IntegerField(min_value=PRIMER_ANIO)

    def validate_anio(self, valor: int) -> int:
        if valor > timezone.localdate().year:
            msg = "El año no puede ser futuro."
            raise serializers.ValidationError(msg)
        return valor


class EstacionamientoSerializer(serializers.Serializer):
    numero = serializers.CharField(max_length=20)
    piso = serializers.CharField(max_length=20)


class CuentaSerializer(serializers.Serializer):
    """Where the rent is paid. The number is reserved (never in ``datos``)."""

    tipo = serializers.ChoiceField(choices=list(TIPOS_CUENTA))
    banco = serializers.CharField(max_length=100)
    numero = serializers.RegexField(
        r"^\d[\d-]{2,18}\d$",
        error_messages={"invalid": CUENTA_INVALIDA},
    )
    correo_aviso = serializers.EmailField()


class Serializer(serializers.Serializer):
    """A parking-space lease an executive files or edits for a person client."""

    fecha = serializers.DateField(required=False)
    arrendador = ParteSerializer()
    arrendatario = ParteSerializer()
    inmueble = InmuebleSerializer()
    estacionamiento = EstacionamientoSerializer()
    renta = serializers.IntegerField(min_value=1, max_value=comun.MAX_MONTO)
    cuenta = CuentaSerializer()
    plazo_meses = serializers.IntegerField(min_value=1, max_value=comun.MAX_MESES)
    fecha_inicio = serializers.DateField()
    renovacion_meses = serializers.IntegerField(min_value=1, max_value=comun.MAX_MESES)

    def validate_fecha(self, valor: date) -> date:
        return comun.fecha_documento(valor)

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        attrs.setdefault("fecha", timezone.localdate())
        if attrs["arrendador"]["rut"] == attrs["arrendatario"]["rut"]:
            raise serializers.ValidationError(
                {
                    "arrendador": {
                        "rut": ["El arrendador no puede ser el arrendatario."],
                    },
                },
            )
        return attrs


def final_de(numero: str) -> str:
    """The last four digits, the only part of the account anyone reads back."""
    return numero.replace("-", "")[-4:]


def guardar(cliente: Cliente, datos: dict[str, Any]) -> dict[str, Any]:
    """Save both parties; return what the case keeps.

    The lessee is the client's own person, updated with what the form says.
    The account number goes to ``reservados``.

    Raises:
        rest_framework.exceptions.ValidationError: The lessee is not the
            client.
        comun.DatosDePersonaError: The lessor is on record with other data.
    """
    if cliente.persona is None or datos["arrendatario"]["rut"] != cliente.persona.rut:
        raise serializers.ValidationError({"arrendatario": {"rut": [NO_ES_EL_CLIENTE]}})
    arrendatario = comun.guardar_parte(cliente, "arrendatario", datos["arrendatario"])
    arrendador = comun.guardar_parte(cliente, "arrendador", datos["arrendador"])
    cuenta = dict(datos["cuenta"])
    numero = cuenta.pop("numero")
    return {
        "personas": [arrendador.pk],
        "arrendador": arrendador.pk,
        "arrendatario": arrendatario.pk,
        "fecha": datos["fecha"].isoformat(),
        "inmueble": dict(datos["inmueble"]),
        "estacionamiento": dict(datos["estacionamiento"]),
        "renta": datos["renta"],
        "cuenta": {**cuenta, "final": final_de(numero)},
        "plazo_meses": datos["plazo_meses"],
        "fecha_inicio": datos["fecha_inicio"].isoformat(),
        "renovacion_meses": datos["renovacion_meses"],
        "reservados": {"cuenta_numero": numero},
    }


def fecha_termino(datos: dict[str, Any]) -> date:
    """The first term's last day: start + term - 1 day (RN-37, an ASSUMPTION here)."""
    return calcular_vencimiento(
        date.fromisoformat(datos["fecha_inicio"]),
        datos["plazo_meses"],
    )


def prefill(cliente: Cliente) -> dict[str, Any]:
    """The lessee is the client: their record fills the block."""
    return {"arrendatario": comun.ficha(cliente.persona)}


def valores(tramite: Tramite, *, con_reservados: bool = True) -> dict[str, Any]:
    """A saved case as the form's payload, with its people as on record now.

    The account number comes back whole only ``con_reservados`` (staff who
    may edit the case); the portal gets it blank, and the client types it
    again to edit the request.
    """
    datos = tramite.datos
    cuenta = {k: v for k, v in datos["cuenta"].items() if k != "final"}
    return {
        "fecha": datos["fecha"],
        "arrendador": comun.ficha(
            Persona.objects.filter(pk=datos["arrendador"]).first(),
        ),
        "arrendatario": comun.ficha(
            Persona.objects.filter(pk=datos["arrendatario"]).first(),
        ),
        "inmueble": datos["inmueble"],
        "estacionamiento": datos["estacionamiento"],
        "renta": datos["renta"],
        "cuenta": {
            **cuenta,
            "numero": (
                tramite.datos_reservados.get("cuenta_numero", "")
                if con_reservados
                else ""
            ),
        },
        "plazo_meses": datos["plazo_meses"],
        "fecha_inicio": datos["fecha_inicio"],
        "renovacion_meses": datos["renovacion_meses"],
    }


def resumen(tramite: Tramite) -> list[dict[str, str]]:
    """The lease in a few lines, for the case screens. The account is masked."""
    datos = tramite.datos
    arrendador = Persona.objects.filter(pk=datos["arrendador"]).first()
    inmueble = datos["inmueble"]
    estacionamiento = datos["estacionamiento"]
    cuenta = datos["cuenta"]
    meses = datos["plazo_meses"]
    return [
        comun.linea("Arrendador", str(arrendador) if arrendador else "—"),
        comun.linea(
            "Estacionamiento",
            f"N° {estacionamiento['numero']}, piso {estacionamiento['piso']}",
        ),
        comun.linea(
            "Inmueble",
            f"Depto. {inmueble['numero_depto']}, {inmueble['direccion']}, "
            f"{inmueble['comuna']}",
        ),
        comun.linea("Plazo", f"{meses} {'mes' if meses == 1 else 'meses'}"),
        comun.linea(
            "Vigencia",
            f"{comun.fecha_corta(datos['fecha_inicio'])} al "
            f"{comun.fecha_corta(fecha_termino(datos))}, renovable por "
            f"{datos['renovacion_meses']} meses",
        ),
        comun.linea("Renta mensual", comun.pesos(datos["renta"])),
        comun.linea(
            "Cuenta para el pago",
            f"{TIPOS_CUENTA[cuenta['tipo']]} {cuenta['banco']} ****{cuenta['final']}",
        ),
        comun.linea("Fecha del documento", comun.fecha_corta(datos["fecha"])),
    ]
