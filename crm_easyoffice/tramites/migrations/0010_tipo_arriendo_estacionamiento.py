"""The parking-space lease (PLT-04) as a case type, implemented directly (HU-15).

The client, a natural person, leases a parking space from its owner. Easy
Office is not a party: the case has no Contrato and no folio
(``contrato: false``) and only the lessor and the lessee sign.
"""

from django.db import migrations

ARRIENDO_ESTACIONAMIENTO = {
    "codigo": "arriendo-estacionamiento",
    "nombre": "Arriendo de estacionamiento",
    "configuracion": {
        "servicio": "arriendo-estacionamiento",
        "plantilla": "PLT-04",
        "contrato": False,
        # ASSUMPTION: pending validation with Easy Office. An executive
        # starts it; the client follows it in the portal and pays there.
        "canales": ["backoffice"],
        # ASSUMPTION: pending validation with Easy Office. The client is the
        # lessee, a natural person ("cédula nacional de identidad").
        "tipos_cliente": ["persona"],
        # Paid online after the draft, at the service's list price plus VAT.
        "requiere_pago": ["backoffice"],
        "precio": "lista",
        "requiere_firma": True,
        "firma": {"nivel": "asistida", "firmantes": ["arrendador", "arrendatario"]},
    },
}


def seed(apps, schema_editor):
    TipoTramite = apps.get_model("tramites", "TipoTramite")
    datos = dict(ARRIENDO_ESTACIONAMIENTO)
    TipoTramite.objects.get_or_create(codigo=datos.pop("codigo"), defaults=datos)


def unseed(apps, schema_editor):
    TipoTramite = apps.get_model("tramites", "TipoTramite")
    TipoTramite.objects.filter(
        codigo=ARRIENDO_ESTACIONAMIENTO["codigo"],
        tramites__isnull=True,
    ).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("tramites", "0009_tramite_datos_reservados"),
        ("ventas", "0020_precio_arriendo_estacionamiento"),
        ("documentos", "0008_seed_plt04"),
    ]

    operations = [migrations.RunPython(seed, unseed)]
