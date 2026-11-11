"""The parking-space lease (PLT-04): conversion, generation, the API and privacy.

Synthetic data only. The client is the lessee, a natural person; only the
two parties sign; there is never a Contrato or a folio. The lessor's account
number is printed in the document but never reaches the audit log, the logs
or the portal.
"""

from __future__ import annotations

import importlib
import json
import logging
from http import HTTPStatus

import pytest
from django.contrib.auth.models import Group
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from rest_framework.test import APIClient

from crm_easyoffice.clientes.models import Persona
from crm_easyoffice.clientes.tests.factories import CuentaClienteFactory
from crm_easyoffice.clientes.tests.factories import synthetic_rut
from crm_easyoffice.contratos.models import Contrato
from crm_easyoffice.core.models import RegistroAuditoria
from crm_easyoffice.documentos.conversion import ooxml
from crm_easyoffice.documentos.conversion.plt04 import BLANCO
from crm_easyoffice.documentos.conversion.plt04 import BLANCOS
from crm_easyoffice.documentos.conversion.plt04 import convertir
from crm_easyoffice.documentos.semillas import ORIGEN_PLT04
from crm_easyoffice.documentos.semillas import PLANTILLA_PLT04
from crm_easyoffice.documentos.services import generar
from crm_easyoffice.documentos.tests import verificacion as v
from crm_easyoffice.documentos.tests.test_api_vehiculo import pagar
from crm_easyoffice.documentos.tests.test_generacion_plt02 import docx_de
from crm_easyoffice.documentos.tests.test_generacion_plt02 import hojas
from crm_easyoffice.tramites.models import Tramite
from crm_easyoffice.tramites.tests.factories import CUENTA_FICTICIA
from crm_easyoffice.tramites.tests.factories import RUT_ARRENDADOR_ESTACIONAMIENTO
from crm_easyoffice.tramites.tests.factories import RUT_ARRENDATARIO
from crm_easyoffice.tramites.tests.factories import TIPO_ESTACIONAMIENTO
from crm_easyoffice.tramites.tests.factories import cliente_empresa
from crm_easyoffice.tramites.tests.factories import cliente_persona
from crm_easyoffice.tramites.tests.factories import payload_estacionamiento
from crm_easyoffice.users.tests.factories import UserFactory
from crm_easyoffice.ventas.models import Venta

pytestmark = pytest.mark.django_db

roles = importlib.import_module("crm_easyoffice.core.migrations.0002_seed_roles")

TRAMITES = reverse("api:tramite-list")
FORMULARIO = reverse("api:tramite-formulario")
PDF_FIRMADO = b"%PDF-1.7\n% firmado sintetico\n%%EOF\n"
NUMERO_BLANCOS = 36
# Someone who is not the client.
OTRO_RUT = synthetic_rut(33_777_999)

NETO, IVA, TOTAL = "30000", "5700", "35700"


@pytest.fixture
def ejecutivo() -> APIClient:
    user = UserFactory.create()
    user.groups.add(Group.objects.get(name=roles.EJECUTIVO))
    client = APIClient()
    client.force_authenticate(user)
    return client


@pytest.fixture
def cliente():
    return cliente_persona()


def accion(tramite_id: int, nombre: str) -> str:
    return reverse(f"api:tramite-{nombre}", kwargs={"pk": tramite_id})


def iniciar(client, cliente, capture, **extra):
    with capture(execute=True):
        return client.post(
            TRAMITES,
            payload_estacionamiento(cliente, **extra),
            format="json",
        )


@pytest.fixture
def caso(ejecutivo, cliente, django_capture_on_commit_callbacks) -> Tramite:
    creado = iniciar(ejecutivo, cliente, django_capture_on_commit_callbacks)
    assert creado.status_code == HTTPStatus.CREATED, creado.json()
    return Tramite.objects.get(pk=creado.json()["id"])


def registros_de_auditoria() -> str:
    """Every value the audit log holds, as one text."""
    return json.dumps(
        list(RegistroAuditoria.objects.values("valor_anterior", "valor_nuevo")),
        default=str,
    )


# --- Conversion ---------------------------------------------------------------


def test_conversion_reproduces_the_committed_template():
    convertido = convertir(ORIGEN_PLT04.read_bytes())

    assert v.documento(convertido) == v.documento(PLANTILLA_PLT04.read_bytes())


def test_every_blank_has_a_source_and_none_is_left():
    origen = ooxml.text(v.documento(ORIGEN_PLT04.read_bytes()))
    convertido = ooxml.text(v.documento(PLANTILLA_PLT04.read_bytes()))

    assert origen.count(BLANCO) == len(BLANCOS) == NUMERO_BLANCOS
    assert "\\_" not in convertido
    assert "___" not in convertido


def test_a_missing_blank_fails_the_conversion():
    origen = ooxml.read_docx(ORIGEN_PLT04.read_bytes())
    doc = origen["word/document.xml"].decode().replace(BLANCO, "algo", 1)
    origen["word/document.xml"] = doc.encode()

    with pytest.raises(ValueError, match="35 blanks"):
        convertir(ooxml.write_docx(origen))


# --- Generation ---------------------------------------------------------------


def test_every_printed_value_is_in_the_document_and_nothing_is_left(caso):
    documento = caso.documentos.get()
    docx = docx_de(documento)
    texto = v.texto(docx)
    valores = documento.datos_snapshot["valores"]

    assert [h for h in hojas(valores) if v.normalizar(str(h)) not in texto] == []
    assert all(str(h).strip() for h in hojas(valores))
    assert v.restos(docx) == []
    assert "\\_" not in texto
    assert caso.contrato is None
    assert not Contrato.objects.exists()


def test_the_lease_prints_its_parties_property_rent_and_account(caso):
    valores = caso.documentos.get().datos_snapshot["valores"]
    texto = v.texto(docx_de(caso.documentos.get()))

    assert valores["arrendador"]["nombre"] == "JOAQUÍN IGNACIO PROPIETARIO INVENTADO"
    assert valores["arrendador"]["estado_civil_profesion"] == "CASADO(A), ARQUITECTO"
    assert valores["arrendatario"]["rut"] == f"33.333.444-{RUT_ARRENDATARIO[-1]}"
    assert valores["renta"] == "$80.000 (OCHENTA MIL PESOS)"
    assert valores["inmueble"]["registro"] == "Registro de Propiedad"
    assert (
        "Conservador de Bienes Raíces de SANTIAGO, Registro de Propiedad del año 2019"
        in texto
    )
    assert (
        f"en la cuenta corriente del banco BANCO FICTICIO, número {CUENTA_FICTICIA}"
        in (texto)
    )
    vigencia = "vigencia de 12 mes(es) , comenzando a regir desde el día"
    assert f"{vigencia} 01 DE DICIEMBRE DE 2026" in texto
    assert "por períodos de 6 mes(es)" in texto


def test_only_the_two_parties_sign_lessor_first_and_name_their_source(caso):
    documento = caso.documentos.get()
    arrendador = Persona.objects.get(rut=RUT_ARRENDADOR_ESTACIONAMIENTO)

    assert [(f.rol, f.persona.rut) for f in documento.firmantes.order_by("orden")] == [
        ("arrendador", RUT_ARRENDADOR_ESTACIONAMIENTO),
        ("arrendatario", RUT_ARRENDATARIO),
    ]
    assert documento.datos_snapshot["fuentes"] == {
        "tramite": caso.pk,
        "cliente": caso.cliente_id,
        "persona_arrendador": arrendador.pk,
        "persona_arrendatario": caso.cliente.persona_id,
    }


def test_a_party_missing_what_the_lease_prints_gives_no_document(caso):
    Persona.objects.filter(rut=RUT_ARRENDADOR_ESTACIONAMIENTO).update(email="")
    Tramite.objects.filter(pk=caso.pk).update(estado="iniciado", motivo=None)

    assert generar(Tramite.objects.get(pk=caso.pk)) is None

    caso.refresh_from_db()
    assert (caso.estado, caso.motivo.codigo) == ("pendiente", "falta_informacion")
    assert "Al arrendador le falta el correo." in caso.detalle_pendiente


# --- Validation -----------------------------------------------------------------


def test_it_is_for_person_clients_and_charges_its_list_price_plus_vat(
    ejecutivo,
    cliente,
):
    cuerpo = ejecutivo.get(
        FORMULARIO,
        {"tipo": TIPO_ESTACIONAMIENTO, "cliente": cliente.pk},
    ).json()

    assert (cuerpo["disponible"], cuerpo["formulario"]) == (True, "PLT-04")
    assert (cuerpo["precio"]["neto"], cuerpo["precio"]["iva"]) == (NETO, IVA)
    assert cuerpo["precio"]["total"] == TOTAL
    assert cuerpo["datos"]["arrendatario"]["rut"] == RUT_ARRENDATARIO

    empresa = ejecutivo.get(
        FORMULARIO,
        {"tipo": TIPO_ESTACIONAMIENTO, "cliente": cliente_empresa().pk},
    ).json()
    assert empresa["disponible"] is False


@pytest.mark.parametrize(
    ("cambio", "ruta"),
    [
        ({"arrendatario": {"rut": OTRO_RUT}}, ["arrendatario", "rut"]),
        ({"arrendador": {"rut": RUT_ARRENDATARIO}}, ["arrendador", "rut"]),
        ({"arrendador": {"email": ""}}, ["arrendador", "email"]),
        ({"arrendador": {"estado_civil": "otro"}}, ["arrendador", "estado_civil"]),
        ({"cuenta": {"numero": "12"}}, ["cuenta", "numero"]),
        ({"cuenta": {"tipo": "bitcoin"}}, ["cuenta", "tipo"]),
        ({"inmueble": {"anio": 2999}}, ["inmueble", "anio"]),
        ({"renovacion_meses": 0}, ["renovacion_meses"]),
        ({"fecha": "2999-01-01"}, ["fecha"]),
    ],
)
def test_a_bad_request_is_a_field_error_and_starts_nothing(
    cambio,
    ruta,
    ejecutivo,
    cliente,
    django_capture_on_commit_callbacks,
):
    payload = payload_estacionamiento(cliente)
    for clave, valor in cambio.items():
        payload[clave] = (
            {**payload[clave], **valor} if isinstance(valor, dict) else valor
        )
    with django_capture_on_commit_callbacks(execute=True):
        respuesta = ejecutivo.post(TRAMITES, payload, format="json")

    assert respuesta.status_code == HTTPStatus.BAD_REQUEST, respuesta.json()
    error = respuesta.json()
    for clave in ruta:
        error = error[clave]
    assert error
    assert not Tramite.objects.exists()


# --- The account number stays reserved -------------------------------------------


def test_the_account_number_is_reserved_and_masked_everywhere_but_the_document(
    caso,
    ejecutivo,
):
    assert caso.datos_reservados == {"cuenta_numero": CUENTA_FICTICIA}
    assert CUENTA_FICTICIA not in json.dumps(caso.datos)
    assert caso.datos["cuenta"]["final"] == "6789"

    detalle = ejecutivo.get(accion(caso.pk, "detail")).json()
    assert detalle["resumen"][6] == {
        "etiqueta": "Cuenta para el pago",
        "valor": "corriente Banco Ficticio ****6789",
    }
    assert CUENTA_FICTICIA not in json.dumps({**detalle, "formulario": None})
    # Only the staff edit payload carries it, to edit it.
    assert detalle["formulario"]["cuenta"]["numero"] == CUENTA_FICTICIA


def test_the_account_number_never_reaches_the_audit_log(
    caso,
    ejecutivo,
    django_capture_on_commit_callbacks,
):
    cambios = payload_estacionamiento(caso.cliente)
    cambios["cuenta"]["numero"] = "11-222-33333-4"
    del cambios["tipo"], cambios["cliente"]
    with django_capture_on_commit_callbacks(execute=True):
        editado = ejecutivo.put(accion(caso.pk, "detail"), cambios, format="json")
    assert editado.status_code == HTTPStatus.OK, editado.json()

    registros = RegistroAuditoria.objects.filter(
        entidad="tramites.tramite",
        registro_id=caso.pk,
    )
    creacion = registros.get(accion="crear")
    cambio = registros.filter(
        accion="modificar",
        valor_nuevo__has_key="datos_reservados",
    ).get()
    assert creacion.valor_nuevo["datos_reservados"] == "***"
    assert cambio.valor_anterior["datos_reservados"] == "***"
    assert cambio.valor_nuevo["datos_reservados"] == "***"
    texto = registros_de_auditoria()
    assert CUENTA_FICTICIA not in texto
    assert "11-222-33333-4" not in texto
    assert "222333334" not in texto


def test_the_account_number_is_never_logged(
    ejecutivo,
    cliente,
    django_capture_on_commit_callbacks,
    caplog,
):
    caplog.set_level(logging.DEBUG)

    creado = iniciar(ejecutivo, cliente, django_capture_on_commit_callbacks).json()
    with django_capture_on_commit_callbacks(execute=True):
        ejecutivo.post(accion(creado["id"], "confirmar"))

    assert CUENTA_FICTICIA not in caplog.text


def test_the_client_never_reads_the_account_number_in_the_portal(
    caso,
    ejecutivo,
    django_capture_on_commit_callbacks,
):
    cuenta = CuentaClienteFactory.create(cliente=caso.cliente)
    with django_capture_on_commit_callbacks(execute=True):
        ejecutivo.post(accion(caso.pk, "confirmar"))
    del_cliente = APIClient()
    del_cliente.force_authenticate(cuenta.user)

    visto = del_cliente.get(reverse("portal:tramite-detail", args=[caso.pk]))

    assert visto.status_code == HTTPStatus.OK
    # The client's edit payload leaves the number blank: they type it again.
    assert visto.json()["formulario"]["cuenta"]["numero"] == ""
    assert CUENTA_FICTICIA not in visto.content.decode()
    assert visto.json()["accion_cliente"] == "pagar"


# --- The flow ---------------------------------------------------------------------


@pytest.mark.usefixtures("firma_asistida")
def test_the_case_runs_to_completed_with_one_sale_and_no_contract(
    caso,
    ejecutivo,
    django_capture_on_commit_callbacks,
):
    capture = django_capture_on_commit_callbacks
    with capture(execute=True):
        confirmado = ejecutivo.post(accion(caso.pk, "confirmar")).json()
    venta = confirmado["venta"]
    assert confirmado["motivo"]["codigo"] == "pago"
    assert (venta["neto"], venta["iva"], venta["total"]) == (NETO, IVA, TOTAL)
    assert confirmado["cliente"]["tiene_cuenta_portal"] is False

    pagar(caso.pk, capture)
    documento = caso.documentos.get()
    subido = ejecutivo.post(
        reverse(
            "documentos:tramite-documento-subir-firmado",
            kwargs={"tramite_id": caso.pk, "pk": documento.pk},
        ),
        {"archivo": SimpleUploadedFile("firmado.pdf", PDF_FIRMADO)},
        format="multipart",
    )

    assert subido.status_code == HTTPStatus.OK, subido.json()
    caso.refresh_from_db()
    assert (caso.estado, caso.contrato) == ("completado", None)
    assert Venta.objects.count() == 1
    assert not Contrato.objects.exists()


def test_editing_updates_the_client_and_redoes_the_document(
    caso,
    ejecutivo,
    django_capture_on_commit_callbacks,
):
    cambios = payload_estacionamiento(caso.cliente)
    cambios["arrendatario"]["profesion"] = "diseñadora"
    del cambios["tipo"], cambios["cliente"]

    with django_capture_on_commit_callbacks(execute=True):
        editado = ejecutivo.put(accion(caso.pk, "detail"), cambios, format="json")

    assert editado.status_code == HTTPStatus.OK, editado.json()
    caso.cliente.persona.refresh_from_db()
    assert caso.cliente.persona.profesion == "diseñadora"
    assert caso.documentos.count() == 2  # noqa: PLR2004
