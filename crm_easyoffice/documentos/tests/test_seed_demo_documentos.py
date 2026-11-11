"""The demo cases of the documents implemented directly. Synthetic data only.

Here, not under tramites, because generating them needs the seeded templates
in storage (this folder's conftest).
"""

from __future__ import annotations

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from crm_easyoffice.clientes.models import TipoCliente
from crm_easyoffice.clientes.services import registrar_cuenta_cliente
from crm_easyoffice.clientes.tests.factories import ClienteFactory
from crm_easyoffice.clientes.tests.factories import PersonaFactory
from crm_easyoffice.core.validators import validate_rut
from crm_easyoffice.tramites.management.commands import seed_demo_documentos as seed
from crm_easyoffice.tramites.models import Tramite

pytestmark = pytest.mark.django_db


@pytest.fixture
def cliente_demo():
    return registrar_cuenta_cliente(
        tipo=TipoCliente.EMPRESA,
        datos={
            "rut": seed.RUT_CLIENTE,
            "razon_social": "Empresa Demo Uno SpA",
            "giro": "Servicios de demostración",
            "email": "cliente1@example.test",
        },
        password="synthetic-Pass-123",  # noqa: S106
    ).cliente


def test_it_refuses_without_debug_or_the_demo_client(settings):
    settings.DEBUG = False
    with pytest.raises(CommandError, match="DEBUG"):
        call_command("seed_demo_documentos")
    with pytest.raises(CommandError, match="seed_demo_usuarios"):
        call_command("seed_demo_documentos", force=True)


def test_it_starts_one_case_per_document_once(
    cliente_demo,
    django_capture_on_commit_callbacks,
):
    for _ in range(2):
        with django_capture_on_commit_callbacks(execute=True):
            call_command("seed_demo_documentos", force=True)

    casos = list(Tramite.objects.filter(cliente=cliente_demo))
    assert sorted(c.tipo.codigo for c in casos) == sorted(seed.DEMOS)
    de_persona = list(
        Tramite.objects.filter(cliente__persona__rut=seed.PERSONA_DEMO["rut"]),
    )
    assert sorted(c.tipo.codigo for c in de_persona) == sorted(seed.DEMOS_PERSONA)
    for caso in [*casos, *de_persona]:
        assert (caso.estado, caso.motivo.codigo) == ("pendiente", "revision_borrador")
        assert caso.documentos.count() == 1


def test_a_demo_person_already_on_record_is_used_as_recorded(
    cliente_demo,
    django_capture_on_commit_callbacks,
):
    """Another client's demo case may have created a demo person first."""
    otro = ClienteFactory.create(
        persona=PersonaFactory.create(
            rut="90000304-8",
            nombres="Representante",
            apellido_paterno="Demo",
            apellido_materno="4",
            domicilio="Calle Ya Registrada 1",
            comuna="Providencia",
        ),
    )

    with django_capture_on_commit_callbacks(execute=True):
        call_command("seed_demo_documentos", force=True)

    otro.persona.refresh_from_db()
    assert otro.persona.domicilio == "Calle Ya Registrada 1"
    acuerdo = Tramite.objects.get(
        cliente=cliente_demo,
        tipo__codigo="acuerdo-accionistas",
    )
    assert acuerdo.datos["personas"][0] == otro.persona.pk
    assert acuerdo.documentos.count() == 1


def test_its_ruts_are_fictitious_and_valid():
    for rut in (
        seed.RUT_CLIENTE,
        seed.REPRESENTANTE["rut"],
        seed.ARRENDADOR["rut"],
        seed.PERSONA_DEMO["rut"],
    ):
        validate_rut(rut)
