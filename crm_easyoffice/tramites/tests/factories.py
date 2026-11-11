"""Helpers for case tests. Every value they produce is synthetic."""

from __future__ import annotations

from datetime import date
from typing import TYPE_CHECKING
from typing import Any

from django.utils import timezone

from crm_easyoffice.clientes.tests.factories import ClienteFactory
from crm_easyoffice.clientes.tests.factories import CuentaClienteFactory
from crm_easyoffice.clientes.tests.factories import EmpresaFactory
from crm_easyoffice.clientes.tests.factories import synthetic_rut
from crm_easyoffice.configuracion.tests.factories import preparar_config_contrato
from crm_easyoffice.inmuebles.tests.factories import preparar_bodega
from crm_easyoffice.inmuebles.tests.factories import preparar_sucursal_domicilio
from crm_easyoffice.tramites.models import EventoTramite
from crm_easyoffice.tramites.models import MotivoPendiente
from crm_easyoffice.tramites.models import TipoTramite
from crm_easyoffice.tramites.models import Tramite
from crm_easyoffice.tramites.services import TIPO_DOMICILIO

if TYPE_CHECKING:
    from datetime import datetime

    from crm_easyoffice.clientes.models import Cliente
    from crm_easyoffice.clientes.models import CuentaCliente
    from crm_easyoffice.inmuebles.models import Oficina

RUT_REPRESENTANTE = synthetic_rut(32_111_222)

# The seeded warehouse case type (tramites 0004). Tests name it to start a
# case; the code under test never compares a type's code.
TIPO_BODEGA = "bodega"


def preparar_domicilio(codigo: str = "LF", desde: date = date(2026, 1, 1)) -> Oficina:
    """Configuration and one branch ready for PLT-01. Returns the branch."""
    preparar_config_contrato()
    autorizante = preparar_sucursal_domicilio(codigo, desde)
    return autorizante.inmueble


def cuenta_empresa() -> CuentaCliente:
    """A portal account for a fictitious company client."""
    return CuentaClienteFactory.create(
        cliente=ClienteFactory.create(persona=None, empresa=EmpresaFactory.create()),
    )


def datos_domicilio(cliente, sucursal: Oficina, **extra: Any) -> dict[str, Any]:
    """The domicile form as the serializer leaves it (validated values)."""
    return {
        "empresa": {
            "rut": cliente.empresa.rut,
            "razon_social": "Comercial Ficticia del Sur SpA",
            "giro": "Venta al por menor de ejemplo",
        },
        "representante": {
            "rut": RUT_REPRESENTANTE,
            "nombres": "Camila Andrea",
            "apellido_paterno": "Ejemplo",
            "apellido_materno": "Prueba",
            "domicilio": "Pasaje de Prueba 123",
            "comuna": "Maipú",
            "region": "Región Metropolitana de Santiago",
        },
        "personeria": {
            "fecha_instrumento": date(2025, 12, 10),
            "sitio_o_notaria": "www.tuempresaenundia.cl",
        },
        "email_aviso": "contacto@empresa-ficticia.example",
        "movil_aviso": "912345678",
        "plan": "anual",
        "sucursal": sucursal.pk,
        "fecha_inicio": timezone.localdate(),
        **extra,
    }


def payload_domicilio(cliente, sucursal: Oficina, **extra: Any) -> dict[str, Any]:
    """The same form as the portal posts it (JSON)."""
    datos = datos_domicilio(cliente, sucursal, **extra)
    personeria = datos["personeria"]
    personeria["fecha_instrumento"] = str(personeria["fecha_instrumento"])
    datos["fecha_inicio"] = str(datos["fecha_inicio"])
    return datos


def preparar_bodega_caso(
    codigo: str = "LF",
    desde: date = date(2026, 1, 1),
) -> tuple[Oficina, Oficina]:
    """Configuration, a branch and a warehouse ready for PLT-02."""
    preparar_config_contrato()
    sucursal = preparar_sucursal_domicilio(codigo, desde).inmueble
    return sucursal, preparar_bodega(desde).inmueble


def cliente_empresa() -> Cliente:
    """A fictitious company client with no portal account."""
    return ClienteFactory.create(persona=None, empresa=EmpresaFactory.create())


def datos_bodega(cliente, sucursal: Oficina, bodega: Oficina, **extra: Any):
    """The warehouse form as the serializer leaves it (validated values).

    The bodega is sold by plan (ventas 0013): ``plan`` is anual by default.
    """
    return {**datos_domicilio(cliente, sucursal), "bodega": bodega.pk, **extra}


def payload_bodega(cliente, sucursal: Oficina, bodega: Oficina, **extra: Any):
    """The same form as the backoffice posts it (JSON)."""
    datos = datos_bodega(cliente, sucursal, bodega, **extra)
    personeria = datos["personeria"]
    personeria["fecha_instrumento"] = str(personeria["fecha_instrumento"])
    datos["fecha_inicio"] = str(datos["fecha_inicio"])
    return {"tipo": TIPO_BODEGA, "cliente": cliente.pk, **datos}


Paso = tuple["datetime", str, str | None]


def tramite_con_historia(*pasos: Paso, **campos: Any) -> Tramite:
    """A domicile case that went through ``pasos`` (when, estado, motivo), in order.

    Built directly, outside the flow, so each move can be dated: the case
    ends in the last step's state, and the history records every step.
    """
    _, estado, motivo = pasos[-1]
    campos.setdefault("cliente", ClienteFactory.create())
    tramite = Tramite.objects.create(
        tipo=TipoTramite.objects.get(codigo=TIPO_DOMICILIO),
        estado=estado,
        motivo=MotivoPendiente.objects.get(codigo=motivo) if motivo else None,
        **campos,
    )
    anterior: tuple[str, str] = ("", "")
    for fecha, estado_nuevo, motivo_nuevo in pasos:
        evento = EventoTramite.objects.create(
            tramite=tramite,
            estado_anterior=anterior[0],
            motivo_anterior=anterior[1],
            estado_nuevo=estado_nuevo,
            motivo_nuevo=motivo_nuevo or "",
        )
        EventoTramite.objects.filter(pk=evento.pk).update(fecha=fecha)
        anterior = (estado_nuevo, motivo_nuevo or "")
    return tramite


# The seeded vehicle-lease case type (tramites 0007, PLT-03).
TIPO_VEHICULO = "arriendo-vehiculo"
RUT_ARRENDADOR = synthetic_rut(32_333_444)


def payload_vehiculo(cliente, **extra: Any) -> dict[str, Any]:
    """The vehicle-lease form as the backoffice posts it (JSON)."""
    seccion_a = payload_domicilio(cliente, sucursal=cliente)
    return {
        "tipo": TIPO_VEHICULO,
        "cliente": cliente.pk,
        "empresa": seccion_a["empresa"],
        "representante": {
            **seccion_a["representante"],
            "email": "representante@empresa-ficticia.example",
        },
        "personeria": seccion_a["personeria"],
        "arrendador": {
            "rut": RUT_ARRENDADOR,
            "nombres": "Rodrigo Ignacio",
            "apellido_paterno": "Inventado",
            "apellido_materno": "Ficticio",
            "domicilio": "Avenida Imaginaria 456",
            "comuna": "La Florida",
            "email": "arrendador@persona-ficticia.example",
        },
        "domicilio_empresa": "Calle Supuesta 789, oficina 12",
        "comuna": "Santiago",
        "fecha": str(timezone.localdate()),
        "vehiculo": {
            "marca": "Marca Ficticia",
            "modelo": "Modelo X",
            "anio": 2021,
            "patente": "BBDF12",
            "color": "Blanco",
            "vin": "9BWZZZ377VT004251",
        },
        "plazo_meses": 12,
        "fecha_inicio": "2026-10-02",
        "renta": 250000,
        "dia_pago": 5,
        "medio_pago": "transferencia",
        **extra,
    }


def datos_vehiculo(cliente, **extra: Any) -> dict[str, Any]:
    """The same form as its serializer leaves it (validated values)."""
    from crm_easyoffice.tramites.formularios import plt03  # noqa: PLC0415

    serializer = plt03.Serializer(data=payload_vehiculo(cliente, **extra))
    serializer.is_valid(raise_exception=True)
    return dict(serializer.validated_data)


# The seeded shareholders'-agreement case type (tramites 0008, PLT-05).
TIPO_ACUERDO = "acuerdo-accionistas"
RUT_ACCIONISTA_1 = synthetic_rut(32_555_666)
RUT_ACCIONISTA_2 = synthetic_rut(32_777_888)
RUT_MANDATARIO = synthetic_rut(32_999_000)
RUT_ENTRANTE = synthetic_rut(33_111_222)


def accionista(rut: str = RUT_ACCIONISTA_1, **extra: Any) -> dict[str, Any]:
    """A shareholder as the agreement's form posts it (JSON)."""
    return {
        "rut": rut,
        "nombres": "Valentina Paz",
        "apellido_paterno": "Supuesta",
        "apellido_materno": "Imaginada",
        "nacionalidad": "chilena",
        "estado_civil": "soltero",
        "profesion": "ingeniera comercial",
        "domicilio": "Calle de Mentira 321",
        "comuna": "Ñuñoa",
        "region": "Región Metropolitana de Santiago",
        "email": "accionista1@persona-ficticia.example",
        "acciones": 600,
        "capital": 600000,
        **extra,
    }


def payload_acuerdo(cliente, **extra: Any) -> dict[str, Any]:
    """The shareholders'-agreement form as the backoffice posts it (JSON)."""
    return {
        "tipo": TIPO_ACUERDO,
        "cliente": cliente.pk,
        "ciudad": "Santiago",
        "fecha": str(timezone.localdate()),
        "accionistas": [
            accionista(),
            accionista(
                RUT_ACCIONISTA_2,
                nombres="Tomás Andrés",
                apellido_paterno="Inexistente",
                apellido_materno="",
                estado_civil="casado",
                profesion="contador auditor",
                domicilio="Pasaje Irreal 9",
                comuna="Maipú",
                email="accionista2@persona-ficticia.example",
                acciones=400,
                capital=400000,
            ),
        ],
        "articulos": [
            {"tipo": "razon_social", "nueva": "Nueva Ficticia del Norte SpA"},
            {
                "tipo": "representante",
                "saliente": "Pedro Saliente Inventado",
                "entrante_nombre": "Marta Entrante Supuesta",
                "entrante_rut": RUT_ENTRANTE,
            },
        ],
        "mandatario": {"nombre": "Luis Mandatario Ficticio", "rut": RUT_MANDATARIO},
        **extra,
    }


def datos_acuerdo(cliente, **extra: Any) -> dict[str, Any]:
    """The same form as its serializer leaves it (validated values)."""
    from crm_easyoffice.tramites.formularios import plt05  # noqa: PLC0415

    serializer = plt05.Serializer(data=payload_acuerdo(cliente, **extra))
    serializer.is_valid(raise_exception=True)
    return dict(serializer.validated_data)


# The seeded parking-space lease case type (tramites 0010, PLT-04).
TIPO_ESTACIONAMIENTO = "arriendo-estacionamiento"
RUT_ARRENDATARIO = synthetic_rut(33_333_444)
RUT_ARRENDADOR_ESTACIONAMIENTO = synthetic_rut(33_555_666)
CUENTA_FICTICIA = "00-123-45678-9"


def cliente_persona() -> Cliente:
    """A fictitious person client, the lessee of a parking space."""
    from crm_easyoffice.clientes.tests.factories import PersonaFactory  # noqa: PLC0415

    return ClienteFactory.create(
        persona=PersonaFactory.create(
            rut=RUT_ARRENDATARIO,
            nombres="Francisca Belén",
            apellido_paterno="Ficticia",
            apellido_materno="Prueba",
        ),
        empresa=None,
    )


def parte_estacionamiento(rut: str, **extra: Any) -> dict[str, Any]:
    return {
        "rut": rut,
        "nombres": "Francisca Belén",
        "apellido_paterno": "Ficticia",
        "apellido_materno": "Prueba",
        "nacionalidad": "chilena",
        "estado_civil": "soltero",
        "profesion": "periodista",
        "domicilio": "Avenida Simulada 1500, depto. 81",
        "comuna": "Providencia",
        "region": "Región Metropolitana de Santiago",
        "email": "arrendataria@persona-ficticia.example",
        **extra,
    }


def payload_estacionamiento(cliente, **extra: Any) -> dict[str, Any]:
    """The parking-space lease form as the backoffice posts it (JSON)."""
    return {
        "tipo": TIPO_ESTACIONAMIENTO,
        "cliente": cliente.pk,
        "fecha": str(timezone.localdate()),
        "arrendador": parte_estacionamiento(
            RUT_ARRENDADOR_ESTACIONAMIENTO,
            nombres="Joaquín Ignacio",
            apellido_paterno="Propietario",
            apellido_materno="Inventado",
            estado_civil="casado",
            profesion="arquitecto",
            domicilio="Calle Imaginaria 77",
            comuna="Las Condes",
            email="arrendador@persona-ficticia.example",
        ),
        "arrendatario": parte_estacionamiento(cliente.persona.rut),
        "inmueble": {
            "numero_depto": "1204",
            "direccion": "Avenida Simulada 1500",
            "comuna": "Providencia",
            "region": "Región Metropolitana de Santiago",
            "fojas": "4321",
            "numero": "5678",
            "conservador": "Santiago",
            "anio": 2019,
        },
        "estacionamiento": {"numero": "E-45", "piso": "-2"},
        "renta": 80000,
        "cuenta": {
            "tipo": "corriente",
            "banco": "Banco Ficticio",
            "numero": CUENTA_FICTICIA,
            "correo_aviso": "pagos@persona-ficticia.example",
        },
        "plazo_meses": 12,
        "fecha_inicio": "2026-12-01",
        "renovacion_meses": 6,
        **extra,
    }


def datos_estacionamiento(cliente, **extra: Any) -> dict[str, Any]:
    """The same form as its serializer leaves it (validated values)."""
    from crm_easyoffice.tramites.formularios import plt04  # noqa: PLC0415

    serializer = plt04.Serializer(data=payload_estacionamiento(cliente, **extra))
    serializer.is_valid(raise_exception=True)
    return dict(serializer.validated_data)
