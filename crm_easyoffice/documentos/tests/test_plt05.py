"""The shareholders' agreement (PLT-05): conversion, generation and the API.

Synthetic data only. Every shareholder signs; the articles are chosen per
case and print in the order chosen; there is never a Contrato or a folio.
"""

from __future__ import annotations

import importlib
import re
from http import HTTPStatus

import pytest
from django.contrib.auth.models import Group
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from rest_framework.test import APIClient

from crm_easyoffice.clientes.models import Persona
from crm_easyoffice.clientes.tests.factories import ClienteFactory
from crm_easyoffice.clientes.tests.factories import CuentaClienteFactory
from crm_easyoffice.contratos.models import Contrato
from crm_easyoffice.documentos.conversion import ooxml
from crm_easyoffice.documentos.conversion.plt05 import convertir
from crm_easyoffice.documentos.models import SolicitudFirma
from crm_easyoffice.documentos.semillas import ORIGEN_PLT05
from crm_easyoffice.documentos.semillas import PLANTILLA_PLT05
from crm_easyoffice.documentos.services import generar
from crm_easyoffice.documentos.tests import verificacion as v
from crm_easyoffice.documentos.tests.test_api_vehiculo import pagar
from crm_easyoffice.documentos.tests.test_firma_avanzada import proveedor  # noqa: F401
from crm_easyoffice.documentos.tests.test_firma_avanzada import webhook
from crm_easyoffice.documentos.tests.test_generacion_plt02 import docx_de
from crm_easyoffice.documentos.tests.test_generacion_plt02 import hojas
from crm_easyoffice.integrations.signature.base import SignatureEventType
from crm_easyoffice.tramites.models import TipoTramite
from crm_easyoffice.tramites.models import Tramite
from crm_easyoffice.tramites.tests.factories import RUT_ACCIONISTA_1
from crm_easyoffice.tramites.tests.factories import RUT_ACCIONISTA_2
from crm_easyoffice.tramites.tests.factories import RUT_ENTRANTE
from crm_easyoffice.tramites.tests.factories import RUT_MANDATARIO
from crm_easyoffice.tramites.tests.factories import TIPO_ACUERDO
from crm_easyoffice.tramites.tests.factories import accionista
from crm_easyoffice.tramites.tests.factories import cliente_empresa
from crm_easyoffice.tramites.tests.factories import payload_acuerdo
from crm_easyoffice.users.tests.factories import UserFactory
from crm_easyoffice.ventas.models import Venta

pytestmark = pytest.mark.django_db

roles = importlib.import_module("crm_easyoffice.core.migrations.0002_seed_roles")

TRAMITES = reverse("api:tramite-list")
FORMULARIO = reverse("api:tramite-formulario")
PDF_FIRMADO = b"%PDF-1.7\n% firmado sintetico\n%%EOF\n"

NETO, IVA, TOTAL = "50000", "9500", "59500"


@pytest.fixture
def ejecutivo() -> APIClient:
    user = UserFactory.create()
    user.groups.add(Group.objects.get(name=roles.EJECUTIVO))
    client = APIClient()
    client.force_authenticate(user)
    return client


@pytest.fixture
def cliente():
    return cliente_empresa()


def accion(tramite_id: int, nombre: str) -> str:
    return reverse(f"api:tramite-{nombre}", kwargs={"pk": tramite_id})


def iniciar(client, cliente, capture, **extra):
    with capture(execute=True):
        return client.post(TRAMITES, payload_acuerdo(cliente, **extra), format="json")


def documento_de(tramite_id: int):
    return Tramite.objects.get(pk=tramite_id).documentos.order_by("-version").first()


def parrafos(docx: bytes) -> list[str]:
    """The visible text of each non-empty paragraph, in order."""
    textos = (
        v.normalizar(ooxml.text(parrafo))
        for parrafo in ooxml.PARA_RE.findall(v.documento(docx))
    )
    return [texto for texto in textos if texto]


# --- Conversion ---------------------------------------------------------------


def test_conversion_reproduces_the_committed_template():
    convertido = convertir(ORIGEN_PLT05.read_bytes())

    assert v.documento(convertido) == v.documento(PLANTILLA_PLT05.read_bytes())


def test_conversion_leaves_no_marker():
    texto = ooxml.text(v.documento(PLANTILLA_PLT05.read_bytes()))

    assert re.findall(r"«[^»]*»", texto) == []
    # Each shareholder's signature line stays.
    assert texto.count("_____________________") == 1


def test_a_marker_without_a_source_fails_the_conversion():
    origen = ooxml.read_docx(ORIGEN_PLT05.read_bytes())
    doc = origen["word/document.xml"].decode().replace("«CIUDAD»", "«LUGAR»")
    origen["word/document.xml"] = doc.encode()

    with pytest.raises(KeyError, match="LUGAR"):
        convertir(ooxml.write_docx(origen))


# --- Validation -----------------------------------------------------------------


@pytest.mark.parametrize(
    ("cambio", "ruta"),
    [
        ({"accionistas": []}, ["accionistas"]),
        ({"articulos": []}, ["articulos"]),
        ({"accionistas": [accionista(rut="32555666-0")]}, ["accionistas", 0, "rut"]),
        ({"accionistas": [accionista(), accionista()]}, ["accionistas", 1, "rut"]),
        ({"accionistas": [accionista(estado_civil="otro")]}, ["accionistas", 0]),
        ({"accionistas": [accionista(acciones=0)]}, ["accionistas", 0, "acciones"]),
        ({"articulos": [{"tipo": "capital"}]}, ["articulos", 0, "tipo"]),
        (
            {"articulos": [{"tipo": "razon_social", "nueva": ""}]},
            ["articulos", 0, "nueva"],
        ),
        (
            {
                "articulos": [
                    {"tipo": "razon_social", "nueva": "Una SpA"},
                    {"tipo": "razon_social", "nueva": "Otra SpA"},
                ],
            },
            ["articulos"],
        ),
        (
            {
                "articulos": [
                    {"tipo": "nombre_fantasia", "actual": "Marca", "nuevo": "marca "},
                ],
            },
            ["articulos", 0, "nuevo"],
        ),
        ({"mandatario": {"nombre": "Alguien", "rut": "1-2"}}, ["mandatario", "rut"]),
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
    respuesta = iniciar(
        ejecutivo,
        cliente,
        django_capture_on_commit_callbacks,
        **cambio,
    )

    assert respuesta.status_code == HTTPStatus.BAD_REQUEST, respuesta.json()
    error = respuesta.json()
    for clave in ruta:
        # DRF keys a ListField item by its index as text; a nested serializer
        # list keeps positions.
        error = error[str(clave)] if isinstance(error, dict) else error[clave]
    assert error
    assert not Tramite.objects.exists()


def test_it_is_for_companies_and_charges_its_list_price_plus_vat(ejecutivo, cliente):
    cuerpo = ejecutivo.get(
        FORMULARIO,
        {"tipo": TIPO_ACUERDO, "cliente": cliente.pk},
    ).json()

    assert (cuerpo["disponible"], cuerpo["formulario"]) == (True, "PLT-05")
    assert (cuerpo["precio"]["neto"], cuerpo["precio"]["iva"]) == (NETO, IVA)
    assert cuerpo["precio"]["total"] == TOTAL
    assert cuerpo["datos"]["empresa"]["razon_social"] == cliente.empresa.razon_social

    persona = ClienteFactory.create()
    rechazado = ejecutivo.get(
        FORMULARIO,
        {"tipo": TIPO_ACUERDO, "cliente": persona.pk},
    ).json()
    assert rechazado["disponible"] is False


# --- Generation -----------------------------------------------------------------


@pytest.fixture
def caso(ejecutivo, cliente, django_capture_on_commit_callbacks) -> Tramite:
    creado = iniciar(ejecutivo, cliente, django_capture_on_commit_callbacks)
    assert creado.status_code == HTTPStatus.CREATED, creado.json()
    return Tramite.objects.get(pk=creado.json()["id"])


def test_every_printed_value_is_in_the_document_and_nothing_is_left(caso):
    documento = caso.documentos.get()
    docx = docx_de(documento)
    texto = v.texto(docx)
    valores = documento.datos_snapshot["valores"]
    # ``tipo`` chooses an article's paragraph; it is not printed.
    impresos = [
        h
        for articulo in valores["articulos"]
        for clave, h in articulo.items()
        if clave != "tipo"
    ]
    impresos += list(hojas({k: x for k, x in valores.items() if k != "articulos"}))

    assert [h for h in impresos if v.normalizar(str(h)) not in texto] == []
    assert all(str(h).strip() for h in impresos)
    assert v.restos(docx) == []
    assert "folio" not in valores
    assert caso.contrato is None
    assert not Contrato.objects.exists()


def test_each_shareholder_is_named_in_the_opening_the_closing_and_a_signature(caso):
    lineas = parrafos(docx_de(caso.documentos.get()))
    apertura = next(p for p in lineas if "se individualizan" in p)
    cierre = next(p for p in lineas if p.startswith("Finalmente"))
    firmas = [p for p in lineas if p.endswith("_____________________")]

    assert "constituida por 2 accionista(s)" in apertura
    assert (
        "don VALENTINA PAZ SUPUESTA IMAGINADA, cédula nacional de identidad número "
        f"32.555.666-{RUT_ACCIONISTA_1[-1]}, CHILENA, SOLTERO(A), INGENIERA COMERCIAL, "
        "domiciliado en CALLE DE MENTIRA 321, ÑUÑOA, REGIÓN METROPOLITANA DE SANTIAGO, "
        "con 600 acciones ordinarias de la serie única, equivalente a la suma de "
        "600.000 (SEISCIENTOS MIL) pesos; don TOMÁS ANDRÉS INEXISTENTE, "
    ) in apertura
    assert "400.000 (CUATROCIENTOS MIL) pesos, acogiéndose" in apertura
    assert cierre.startswith(
        "Finalmente, los accionistas don VALENTINA PAZ SUPUESTA IMAGINADA, cédula "
        f"nacional de identidad número 32.555.666-{RUT_ACCIONISTA_1[-1]}; don TOMÁS "
        "ANDRÉS INEXISTENTE, cédula nacional de identidad número "
        f"32.777.888-{RUT_ACCIONISTA_2[-1]}, facultan a don LUIS MANDATARIO FICTICIO "
        f"cédula nacional de identidad número 32.999.000-{RUT_MANDATARIO[-1]}",
    )
    assert [f.split(",")[0] for f in firmas] == [
        "VALENTINA PAZ SUPUESTA IMAGINADA",
        "TOMÁS ANDRÉS INEXISTENTE",
    ]


def test_only_the_chosen_articles_print_in_the_chosen_order_numbered_from_one(caso):
    lineas = parrafos(docx_de(caso.documentos.get()))
    articulos = [p for p in lineas if re.match(r"^\d\.", p)]

    assert len(articulos) == 2  # noqa: PLR2004
    actual = caso.cliente.empresa.razon_social
    assert articulos[0].startswith(
        f"1.- Se elimina la razón social antigua de {actual} "
        "y se agrega la nueva razón social de la empresa: Nueva Ficticia del Norte SpA",
    )
    assert articulos[1].startswith(
        "2.- Se elimina a don Pedro Saliente Inventado, como representante legal y "
        "gerente. En su reemplazo asumen como gerente don Marta Entrante Supuesta, "
        f"cédula nacional de identidad número 33.111.222-{RUT_ENTRANTE[-1]}",
    )
    assert not any("nombre de fantasía" in p for p in lineas)


def test_one_shareholder_and_the_trade_name_article_alone(
    ejecutivo,
    cliente,
    django_capture_on_commit_callbacks,
):
    creado = iniciar(
        ejecutivo,
        cliente,
        django_capture_on_commit_callbacks,
        accionistas=[accionista()],
        articulos=[
            {
                "tipo": "nombre_fantasia",
                "actual": "Marca Vieja",
                "nuevo": "Marca Nueva",
            },
        ],
    )

    lineas = parrafos(docx_de(documento_de(creado.json()["id"])))
    assert any("constituida por 1 accionista(s)" in p for p in lineas)
    (articulo,) = [p for p in lineas if re.match(r"^\d\.", p)]
    assert articulo == (
        "1.- Se elimina en nombre de fantasía antiguo de Marca Vieja y se agrega el "
        "nuevo nombre de fantasía de la empresa: Marca Nueva."
    )
    assert len([p for p in lineas if p.endswith("_____________________")]) == 1
    assert "; don" not in " ".join(lineas)


def test_every_shareholder_signs_in_the_order_given_and_names_its_source(caso):
    documento = caso.documentos.get()
    firmantes = list(documento.firmantes.order_by("orden"))
    personas = [
        Persona.objects.get(rut=rut) for rut in (RUT_ACCIONISTA_1, RUT_ACCIONISTA_2)
    ]

    assert [(f.rol, f.persona) for f in firmantes] == [
        ("accionista", personas[0]),
        ("accionista", personas[1]),
    ]
    assert documento.datos_snapshot["fuentes"] == {
        "tramite": caso.pk,
        "cliente": caso.cliente_id,
        "empresa": caso.cliente.empresa_id,
        "personas_accionistas": [p.pk for p in personas],
    }
    assert caso.datos["personas"] == [p.pk for p in personas]


def test_a_shareholder_missing_civil_data_gives_no_document(caso):
    Persona.objects.filter(rut=RUT_ACCIONISTA_2).update(profesion="")
    Tramite.objects.filter(pk=caso.pk).update(estado="iniciado", motivo=None)

    assert generar(Tramite.objects.get(pk=caso.pk)) is None

    caso.refresh_from_db()
    assert (caso.estado, caso.motivo.codigo) == ("pendiente", "falta_informacion")
    assert "TOMÁS" not in caso.detalle_pendiente
    assert "Tomás Andrés Inexistente le falta la profesión" in caso.detalle_pendiente
    assert caso.documentos.count() == 1


def test_editing_saves_a_shareholder_of_this_client_again(
    caso,
    ejecutivo,
    django_capture_on_commit_callbacks,
):
    cambios = payload_acuerdo(caso.cliente, ciudad="Valparaíso")
    cambios["accionistas"][1]["profesion"] = "abogado"
    del cambios["tipo"], cambios["cliente"]

    with django_capture_on_commit_callbacks(execute=True):
        respuesta = ejecutivo.put(accion(caso.pk, "detail"), cambios, format="json")

    assert respuesta.status_code == HTTPStatus.OK, respuesta.json()
    assert Persona.objects.get(rut=RUT_ACCIONISTA_2).profesion == "abogado"
    accionistas = Persona.objects.filter(rut__in=[RUT_ACCIONISTA_1, RUT_ACCIONISTA_2])
    assert accionistas.count() == 2  # noqa: PLR2004
    assert caso.documentos.count() == 2  # noqa: PLR2004
    assert documento_de(caso.pk).datos_snapshot["valores"]["ciudad"] == "VALPARAÍSO"


# --- The flow ---------------------------------------------------------------------


@pytest.mark.usefixtures("firma_asistida")
def test_the_case_runs_to_completed_with_one_sale_and_no_contract(
    ejecutivo,
    cliente,
    django_capture_on_commit_callbacks,
):
    capture = django_capture_on_commit_callbacks
    cuenta = CuentaClienteFactory.create(cliente=cliente)
    creado = iniciar(ejecutivo, cliente, capture).json()
    tramite_id = creado["id"]
    assert {"etiqueta": "Artículo 1", "valor": "Cambio de razón social"} in creado[
        "resumen"
    ]
    assert {"etiqueta": "Artículo 2", "valor": "Cambio de representante legal"} in (
        creado["resumen"]
    )
    assert [a["rut"] for a in creado["formulario"]["accionistas"]] == [
        RUT_ACCIONISTA_1,
        RUT_ACCIONISTA_2,
    ]

    with capture(execute=True):
        confirmado = ejecutivo.post(accion(tramite_id, "confirmar")).json()
    venta = confirmado["venta"]
    assert confirmado["motivo"]["codigo"] == "pago"
    assert (venta["neto"], venta["iva"], venta["total"]) == (NETO, IVA, TOTAL)
    assert Venta.objects.count() == 1

    del_cliente = APIClient()
    del_cliente.force_authenticate(cuenta.user)
    visto = del_cliente.get(reverse("portal:tramite-detail", args=[tramite_id])).json()
    assert (visto["accion_cliente"], visto["editable"]) == ("pagar", False)
    assert visto["resumen"] == confirmado["resumen"]

    pagar(tramite_id, capture)
    documento = documento_de(tramite_id)
    subido = ejecutivo.post(
        reverse(
            "documentos:tramite-documento-subir-firmado",
            kwargs={"tramite_id": tramite_id, "pk": documento.pk},
        ),
        {"archivo": SimpleUploadedFile("firmado.pdf", PDF_FIRMADO)},
        format="multipart",
    )

    assert subido.status_code == HTTPStatus.OK, subido.json()
    tramite = Tramite.objects.get(pk=tramite_id)
    assert (tramite.estado, tramite.contrato) == ("completado", None)
    assert not Contrato.objects.exists()
    assert Venta.objects.count() == 1


def test_the_advanced_signature_sends_every_shareholder_and_completes(
    ejecutivo,
    cliente,
    proveedor,  # noqa: F811 - fixture
    django_capture_on_commit_callbacks,
):
    capture = django_capture_on_commit_callbacks
    tipo = TipoTramite.objects.get(codigo=TIPO_ACUERDO)
    tipo.configuracion["firma"]["nivel"] = "avanzada"
    tipo.save()
    CuentaClienteFactory.create(cliente=cliente)
    tramite_id = iniciar(ejecutivo, cliente, capture).json()["id"]
    with capture(execute=True):
        ejecutivo.post(accion(tramite_id, "confirmar"))

    pagar(tramite_id, capture)

    solicitud = SolicitudFirma.objects.get()
    firmantes = list(solicitud.documento.firmantes.order_by("orden"))
    assert [(f.rol, f.persona.rut) for f in firmantes] == [
        ("accionista", RUT_ACCIONISTA_1),
        ("accionista", RUT_ACCIONISTA_2),
    ]
    assert all(f.id_externo for f in firmantes)

    publico = APIClient()
    proveedor.sign_next(solicitud.id_externo)
    webhook(publico, proveedor, solicitud, SignatureEventType.SIGNER_SIGNED, capture)
    assert Tramite.objects.get(pk=tramite_id).estado == "pendiente"
    proveedor.sign_next(solicitud.id_externo)
    webhook(publico, proveedor, solicitud, SignatureEventType.COMPLETED, capture)

    assert Tramite.objects.get(pk=tramite_id).estado == "completado"
