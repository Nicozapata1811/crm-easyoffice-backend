"""One demo case per document implemented directly (PLT-03 …). Fictitious data.

For local development and staging demos only. The client is the first demo
portal company (``seed_demo_usuarios``), so the sale can be paid in the
portal; the parties' RUTs are in the test PSC's fictitious registry
(firma_sandbox/fixtures/identidades_demo.json), so the advanced signature
works too. Running it again adds nothing.
"""

from __future__ import annotations

from datetime import date
from typing import Any

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.core.management.base import CommandError
from django.utils import timezone

from crm_easyoffice.clientes.models import Cliente
from crm_easyoffice.clientes.models import Persona
from crm_easyoffice.clientes.services import CAMPOS_PERSONA
from crm_easyoffice.clientes.services import datos_contratante
from crm_easyoffice.clientes.services import persona_por_rut
from crm_easyoffice.core.validators import compute_rut_check_digit
from crm_easyoffice.tramites.formularios import formulario_de
from crm_easyoffice.tramites.models import Tramite
from crm_easyoffice.tramites.services import iniciar_tramite
from crm_easyoffice.tramites.services import tipo_tramite

# The first demo portal client of seed_demo_usuarios.
NUMERO_CLIENTE = "76950001"
RUT_CLIENTE = f"{NUMERO_CLIENTE}-{compute_rut_check_digit(NUMERO_CLIENTE)}"
EJECUTIVO = "ejecutivo@example.test"

# Fictitious people the test PSC knows by these names.
REPRESENTANTE = {
    "rut": "90000302-1",
    "nombres": "Representante",
    "apellido_paterno": "Demo",
    "apellido_materno": "2",
    "domicilio": "Avenida Ficticia 100",
    "comuna": "Santiago",
    "region": "Región Metropolitana de Santiago",
    "email": "representante.demo2@example.test",
}
ARRENDADOR = {
    "rut": "90000303-K",
    "nombres": "Representante",
    "apellido_paterno": "Demo",
    "apellido_materno": "3",
    "domicilio": "Pasaje Inventado 200",
    "comuna": "Ñuñoa",
    "email": "representante.demo3@example.test",
}


def _como_registrada(datos: dict[str, Any]) -> dict[str, Any]:
    """A demo party as on record, if it already is; the demo values fill the rest.

    A demo person may already exist from an earlier demo case of another
    client; such a record is reused unchanged, so the request must agree
    with it.
    """
    persona = persona_por_rut(datos["rut"])
    if persona is None:
        return datos
    registrados = {
        campo: getattr(persona, campo)
        for campo in CAMPOS_PERSONA
        if campo in datos and getattr(persona, campo)
    }
    return {**datos, **registrados}


def _seccion_a(cliente: Cliente) -> dict[str, Any]:
    """The client's own records, or the demo representative when it has none."""
    datos = datos_contratante(cliente)
    datos["empresa"]["giro"] = datos["empresa"]["giro"] or "Servicios de demostración"
    if not datos["representante"]["rut"]:
        datos["representante"] = dict(REPRESENTANTE)
        datos["personeria"] = {
            "fecha_instrumento": "2025-03-10",
            "sitio_o_notaria": "www.tuempresaenundia.cl",
        }
    return datos


def arriendo_vehiculo(cliente: Cliente) -> dict[str, Any]:
    """A vehicle lease (PLT-03) as its form posts it."""
    hoy = timezone.localdate()
    return {
        **_seccion_a(cliente),
        "arrendador": _como_registrada(dict(ARRENDADOR)),
        "domicilio_empresa": "Avenida Ficticia 100, oficina 5",
        "comuna": "Santiago",
        "fecha": hoy.isoformat(),
        "vehiculo": {
            "marca": "Marca Demo",
            "modelo": "Furgón D1",
            "anio": 2022,
            "patente": "ZZZZ99",
            "color": "Blanco",
            "vin": "DEMO0000000000001",
        },
        "plazo_meses": 12,
        "fecha_inicio": date(hoy.year, hoy.month, 1).isoformat(),
        "renta": 180000,
        "dia_pago": 5,
        "medio_pago": "transferencia",
    }


def _accionista(numero: int, rut: str, acciones: int) -> dict[str, Any]:
    return _como_registrada(
        {
            "rut": rut,
            "nombres": "Representante",
            "apellido_paterno": "Demo",
            "apellido_materno": str(numero),
            "nacionalidad": "chilena",
            "estado_civil": "soltero",
            "profesion": "comerciante",
            "domicilio": f"Pasaje Inventado {numero}00",
            "comuna": "Ñuñoa",
            "region": "Región Metropolitana de Santiago",
            "email": f"representante.demo{numero}@example.test",
            "acciones": acciones,
            "capital": acciones * 1000,
        },
    )


def acuerdo_accionistas(cliente: Cliente) -> dict[str, Any]:
    """A shareholders' agreement (PLT-05) as its form posts it."""
    return {
        "ciudad": "Santiago",
        "fecha": timezone.localdate().isoformat(),
        "accionistas": [
            _accionista(4, "90000304-8", 600),
            _accionista(5, "90000305-6", 400),
        ],
        "articulos": [
            {
                "tipo": "representante",
                "saliente": "Representante Demo 2",
                "entrante_nombre": "Representante Demo 4",
                "entrante_rut": "90000304-8",
            },
            {
                "tipo": "nombre_fantasia",
                "actual": "Demo Uno",
                "nuevo": "Demo Uno Express",
            },
        ],
        "mandatario": {"nombre": "Representante Demo 5", "rut": "90000305-6"},
    }


def arriendo_estacionamiento(cliente: Cliente) -> dict[str, Any]:
    """A parking-space lease (PLT-04) as its form posts it; the client leases."""
    persona = cliente.persona
    arrendatario = {
        "rut": persona.rut,
        "nombres": persona.nombres,
        "apellido_paterno": persona.apellido_paterno,
        "apellido_materno": persona.apellido_materno,
        "nacionalidad": persona.nacionalidad or "chilena",
        "estado_civil": persona.estado_civil or "soltero",
        "profesion": persona.profesion or "comerciante",
        "domicilio": persona.domicilio or "Avenida Ficticia 300, depto. 41",
        "comuna": persona.comuna or "Providencia",
        "region": persona.region or "Región Metropolitana de Santiago",
        "email": persona.email or "persona.demo@example.test",
    }
    return {
        "fecha": timezone.localdate().isoformat(),
        "arrendador": _como_registrada(
            {
                **_accionista(3, "90000303-K", 1),
                "email": "representante.demo3@example.test",
            },
        ),
        "arrendatario": arrendatario,
        "inmueble": {
            "numero_depto": "41",
            "direccion": "Avenida Ficticia 300",
            "comuna": "Providencia",
            "region": "Región Metropolitana de Santiago",
            "fojas": "1111",
            "numero": "2222",
            "conservador": "Santiago",
            "anio": 2020,
        },
        "estacionamiento": {"numero": "E-12", "piso": "-1"},
        "renta": 75000,
        "cuenta": {
            "tipo": "corriente",
            "banco": "Banco Demo",
            "numero": "00-000-00000-1",
            "correo_aviso": "pagos.demo@example.test",
        },
        "plazo_meses": 12,
        "fecha_inicio": date(timezone.localdate().year, 12, 1).isoformat(),
        "renovacion_meses": 12,
    }


# Case type code → the demo request of its form. A new document adds its own.
DEMOS = {
    "arriendo-vehiculo": arriendo_vehiculo,
    "acuerdo-accionistas": acuerdo_accionistas,
}

# The documents whose client is a person, and their demo request. The client
# is the demo person PERSONA_DEMO, a client of its own.
DEMOS_PERSONA = {"arriendo-estacionamiento": arriendo_estacionamiento}
# A fictitious person client for the person documents (PLT-04), one the test
# PSC knows (a demo warehouse owner). It has no portal account: its case waits
# for payment until one is created.
PERSONA_DEMO = {
    "rut": "90000201-7",
    "nombres": "Carolina Andrea",
    "apellido_paterno": "Bodeguera",
    "apellido_materno": "Ejemplo",
}


class Command(BaseCommand):
    help = "Start one demo case per directly implemented document. DEBUG only."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument(
            "--force",
            action="store_true",
            help="Run even when DEBUG is off (staging).",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        if not settings.DEBUG and not options["force"]:
            msg = "Refusing to load demo data with DEBUG off; pass --force."
            raise CommandError(msg)
        if "production" in (settings.SETTINGS_MODULE or ""):
            msg = "Refusing to load demo data with production settings."
            raise CommandError(msg)

        cliente = Cliente.objects.filter(empresa__rut=RUT_CLIENTE).first()
        if cliente is None:
            msg = "Run seed_demo_usuarios first: the demo client does not exist."
            raise CommandError(msg)
        ejecutivo = get_user_model().objects.filter(email=EJECUTIVO).first()

        persona = persona_por_rut(PERSONA_DEMO["rut"]) or Persona.objects.create(
            **PERSONA_DEMO,
        )
        de_persona, _ = Cliente.objects.get_or_create(persona=persona)
        casos = [(codigo, demo, cliente) for codigo, demo in DEMOS.items()]
        casos += [(codigo, demo, de_persona) for codigo, demo in DEMOS_PERSONA.items()]

        for codigo, demo, cliente in casos:
            tipo = tipo_tramite(codigo)
            if Tramite.objects.filter(cliente=cliente, tipo=tipo).exists():
                self.stdout.write(f"{tipo.nombre}: the demo case already exists.")
                continue
            serializer = formulario_de(tipo).Serializer(data=demo(cliente))
            serializer.is_valid(raise_exception=True)
            tramite = iniciar_tramite(
                tipo,
                cliente,
                dict(serializer.validated_data),
                canal=Tramite.Canal.BACKOFFICE,
                usuario=ejecutivo,
            )
            self.stdout.write(self.style.SUCCESS(f"{tipo.nombre}: {tramite.folio}."))
