"""The shareholders' agreement (PLT-05) as a case type, implemented directly (HU-15).

The shareholders of a SpA, the client, agree to change its statutes. Easy
Office is not a party: the case has no Contrato and no folio
(``contrato: false``) and every shareholder signs.
"""

from django.db import migrations

ACUERDO_ACCIONISTAS = {
    "codigo": "acuerdo-accionistas",
    "nombre": "Acuerdo de accionistas",
    "configuracion": {
        "servicio": "acuerdo-accionistas",
        "plantilla": "PLT-05",
        "contrato": False,
        # ASSUMPTION: pending validation with Easy Office. An executive
        # starts it; the client follows it in the portal and pays there.
        "canales": ["backoffice"],
        "tipos_cliente": ["empresa"],
        # Paid online after the draft, at the service's list price plus VAT.
        "requiere_pago": ["backoffice"],
        "precio": "lista",
        "requiere_firma": True,
        "firma": {"nivel": "asistida", "firmantes": ["accionista"]},
    },
}


def seed(apps, schema_editor):
    TipoTramite = apps.get_model("tramites", "TipoTramite")
    datos = dict(ACUERDO_ACCIONISTAS)
    TipoTramite.objects.get_or_create(codigo=datos.pop("codigo"), defaults=datos)


def unseed(apps, schema_editor):
    TipoTramite = apps.get_model("tramites", "TipoTramite")
    TipoTramite.objects.filter(
        codigo=ACUERDO_ACCIONISTAS["codigo"],
        tramites__isnull=True,
    ).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("tramites", "0007_tipo_arriendo_vehiculo"),
        ("ventas", "0019_precio_acuerdo_accionistas"),
        ("documentos", "0007_seed_plt05"),
    ]

    operations = [migrations.RunPython(seed, unseed)]
