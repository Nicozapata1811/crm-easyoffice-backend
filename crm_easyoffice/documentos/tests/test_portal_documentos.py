"""The directly implemented documents filed by the client in the portal.

Synthetic data only. The client fills in the form, reviews the draft,
confirms it and pays the list price plus VAT; the document then goes to
signature. The same forms as in the backoffice validate the request; what a
client reads about someone else's record stays generic, and reserved data
(the lessor's account number) never comes back to the portal.
"""

from __future__ import annotations

from http import HTTPStatus

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from rest_framework.test import APIClient

from crm_easyoffice.clientes.tests.factories import ClienteFactory
from crm_easyoffice.clientes.tests.factories import CuentaClienteFactory
from crm_easyoffice.clientes.tests.factories import PersonaFactory
from crm_easyoffice.contratos.models import Contrato
from crm_easyoffice.documentos.tests.test_api_vehiculo import pagar
from crm_easyoffice.documentos.tests.test_api_vehiculo import staff
from crm_easyoffice.tramites.models import Tramite
from crm_easyoffice.tramites.tests.factories import CUENTA_FICTICIA
from crm_easyoffice.tramites.tests.factories import RUT_ACCIONISTA_2
from crm_easyoffice.tramites.tests.factories import RUT_ARRENDADOR
from crm_easyoffice.tramites.tests.factories import TIPO_ESTACIONAMIENTO
from crm_easyoffice.tramites.tests.factories import TIPO_VEHICULO
from crm_easyoffice.tramites.tests.factories import accionista
from crm_easyoffice.tramites.tests.factories import cliente_empresa
from crm_easyoffice.tramites.tests.factories import cliente_persona
from crm_easyoffice.tramites.tests.factories import payload_acuerdo
from crm_easyoffice.tramites.tests.factories import payload_estacionamiento
from crm_easyoffice.tramites.tests.factories import payload_vehiculo
from crm_easyoffice.ventas.models import Venta

pytestmark = pytest.mark.django_db

TRAMITES = reverse("portal:tramite-list")
FORMULARIO = reverse("portal:tramite-formulario")
PDF_FIRMADO = b"%PDF-1.7\n% firmado sintetico\n%%EOF\n"


def del_cliente(cliente) -> APIClient:
    cuenta = CuentaClienteFactory.create(cliente=cliente)
    client = APIClient()
    client.force_authenticate(cuenta.user)
    return client


def sin_tipo_ni_cliente(payload: dict) -> dict:
    """The body without ``cliente``: the portal client is the session's."""
    return {clave: valor for clave, valor in payload.items() if clave != "cliente"}


def iniciar(client, payload, capture):
    with capture(execute=True):
        return client.post(TRAMITES, sin_tipo_ni_cliente(payload), format="json")


def test_the_three_services_are_sold_online_at_their_net_price_plus_vat():
    servicios = {
        fila["codigo"]: fila
        for fila in APIClient().get(reverse("portal:servicio-list")).json()
    }

    for codigo in (
        "arriendo-vehiculo",
        "arriendo-estacionamiento",
        "acuerdo-accionistas",
    ):
        assert servicios[codigo]["se_vende_en_portal"] is True
        assert servicios[codigo]["precio_incluye_iva"] is False
    assert servicios["poder-simple"]["se_vende_en_portal"] is False


def test_the_portal_form_names_its_own_form_and_the_price_split():
    cliente = cliente_empresa()

    cuerpo = del_cliente(cliente).get(FORMULARIO, {"tipo": TIPO_VEHICULO}).json()

    assert (cuerpo["disponible"], cuerpo["formulario"]) == (True, "PLT-03")
    assert cuerpo["precio"]["total"] == "35700"
    assert cuerpo["datos"]["empresa"]["rut"] == cliente.empresa.rut


def test_a_company_client_reads_that_the_parking_lease_is_for_people():
    cuerpo = (
        del_cliente(cliente_empresa())
        .get(
            FORMULARIO,
            {"tipo": TIPO_ESTACIONAMIENTO},
        )
        .json()
    )

    assert cuerpo["disponible"] is False
    assert cuerpo["motivo_no_disponible"].startswith(
        "El trámite «Arriendo de estacionamiento» en línea es para personas.",
    )


@pytest.mark.usefixtures("firma_asistida")
def test_a_client_files_a_vehicle_lease_reviews_confirms_pays_and_it_completes(
    django_capture_on_commit_callbacks,
):
    capture = django_capture_on_commit_callbacks
    cliente = cliente_empresa()
    client = del_cliente(cliente)

    creado = iniciar(client, payload_vehiculo(cliente), capture)

    assert creado.status_code == HTTPStatus.CREATED, creado.json()
    cuerpo = creado.json()
    tramite_id = cuerpo["id"]
    assert (cuerpo["contrato"], cuerpo["formulario"]["vehiculo"]["patente"]) == (
        None,
        "BBDF12",
    )
    detalle = client.get(reverse("portal:tramite-detail", args=[tramite_id])).json()
    assert (detalle["accion_cliente"], detalle["editable"]) == (
        "revisar_borrador",
        True,
    )
    assert Tramite.objects.get(pk=tramite_id).canal == Tramite.Canal.PORTAL

    with capture(execute=True):
        confirmado = client.post(reverse("portal:tramite-confirmar", args=[tramite_id]))
    assert confirmado.status_code == HTTPStatus.OK, confirmado.json()
    venta = confirmado.json()["venta"]
    assert (venta["neto"], venta["iva"], venta["total"]) == ("30000", "5700", "35700")
    assert confirmado.json()["accion_cliente"] == "pagar"

    pagar(tramite_id, capture)
    documento = Tramite.objects.get(pk=tramite_id).documentos.get()
    subido = staff().post(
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
    assert Venta.objects.count() == 1
    assert not Contrato.objects.exists()


def test_the_client_edits_the_draft_with_the_same_form(
    django_capture_on_commit_callbacks,
):
    capture = django_capture_on_commit_callbacks
    cliente = cliente_empresa()
    client = del_cliente(cliente)
    tramite_id = iniciar(client, payload_vehiculo(cliente), capture).json()["id"]
    cambios = sin_tipo_ni_cliente(payload_vehiculo(cliente, renta=300000))

    with capture(execute=True):
        editado = client.put(
            reverse("portal:tramite-detail", args=[tramite_id]),
            cambios,
            format="json",
        )

    assert editado.status_code == HTTPStatus.OK, editado.json()
    assert Tramite.objects.get(pk=tramite_id).datos["renta"] == 300000  # noqa: PLR2004


def test_a_client_never_learns_which_data_someone_elses_record_holds(
    django_capture_on_commit_callbacks,
):
    ajena = PersonaFactory.create(rut=RUT_ARRENDADOR, domicilio="Otra Calle 1")
    ClienteFactory.create(persona=ajena)
    cliente = cliente_empresa()

    respuesta = iniciar(
        del_cliente(cliente),
        payload_vehiculo(cliente),
        django_capture_on_commit_callbacks,
    )

    assert respuesta.status_code == HTTPStatus.BAD_REQUEST
    assert respuesta.json() == {
        "arrendador": {
            "rut": [
                "No podemos usar este RUT con estos datos. Escríbenos y te ayudamos.",
            ],
        },
    }
    ajena.refresh_from_db()
    assert ajena.domicilio == "Otra Calle 1"


def test_an_error_on_a_shareholder_lands_on_its_row(django_capture_on_commit_callbacks):
    ajena = PersonaFactory.create(rut=RUT_ACCIONISTA_2, profesion="otra profesión")
    ClienteFactory.create(persona=ajena)
    cliente = cliente_empresa()
    payload = payload_acuerdo(
        cliente,
        accionistas=[accionista(), accionista(RUT_ACCIONISTA_2)],
    )

    respuesta = iniciar(
        del_cliente(cliente),
        payload,
        django_capture_on_commit_callbacks,
    )

    assert respuesta.status_code == HTTPStatus.BAD_REQUEST
    assert respuesta.json()["accionistas"][1] == {
        "rut": ["No podemos usar este RUT con estos datos. Escríbenos y te ayudamos."],
    }
    assert respuesta.json()["accionistas"][0] == {}


def test_a_person_client_files_a_parking_lease_and_never_reads_the_account_back(
    django_capture_on_commit_callbacks,
):
    cliente = cliente_persona()
    client = del_cliente(cliente)

    creado = iniciar(
        client,
        payload_estacionamiento(cliente),
        django_capture_on_commit_callbacks,
    )

    assert creado.status_code == HTTPStatus.CREATED, creado.json()
    tramite = Tramite.objects.get(pk=creado.json()["id"])
    assert tramite.datos_reservados == {"cuenta_numero": CUENTA_FICTICIA}
    assert creado.json()["formulario"]["cuenta"]["numero"] == ""
    assert CUENTA_FICTICIA not in creado.content.decode()
    visto = client.get(reverse("portal:tramite-detail", args=[tramite.pk]))
    assert CUENTA_FICTICIA not in visto.content.decode()
    # Staff read it whole, to edit the case.
    detalle = staff().get(reverse("api:tramite-detail", kwargs={"pk": tramite.pk}))
    assert detalle.json()["formulario"]["cuenta"]["numero"] == CUENTA_FICTICIA


def test_a_client_files_a_shareholders_agreement(django_capture_on_commit_callbacks):
    cliente = cliente_empresa()

    creado = iniciar(
        del_cliente(cliente),
        payload_acuerdo(cliente),
        django_capture_on_commit_callbacks,
    )

    assert creado.status_code == HTTPStatus.CREATED, creado.json()
    tramite = Tramite.objects.get(pk=creado.json()["id"])
    assert (tramite.canal, tramite.documentos.count()) == (Tramite.Canal.PORTAL, 1)
    assert [f.rol for f in tramite.documentos.get().firmantes.all()] == [
        "accionista",
        "accionista",
    ]
