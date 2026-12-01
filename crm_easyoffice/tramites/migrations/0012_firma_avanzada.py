"""Every case type is signed with the advanced signature (IN-01).

The document goes to the advanced-signature provider: locally and in staging
the test PSC (firma-sandbox), whose codes and links arrive in Mailpit and
whose signatures have no legal validity. ``seed_demo_firma_avanzada
--asistida`` puts a local database back on the assisted signature.

A type with a contract keeps the demo signers (the client's representative,
Easy Office's representative, the property's authoriser); a type without one
(PLT-03 …) keeps its own parties.
"""

from django.db import migrations

# ASSUMPTION: pending validation with Easy Office. Who signs and in what
# order (RN-39), whether Easy Office signs every contract (ACTA-002 D2-03)
# and whether the authoriser signs through the provider or unattended.
FIRMANTES = ["cliente_representante", "representante_emisor", "autorizante"]


def avanzada(apps, schema_editor):
    TipoTramite = apps.get_model("tramites", "TipoTramite")
    for tipo in TipoTramite.objects.all():
        firma = tipo.configuracion.get("firma") or {}
        if tipo.configuracion.get("contrato", True):
            firma = {"nivel": "avanzada", "firmantes": FIRMANTES}
        else:
            firma = {**firma, "nivel": "avanzada"}
        tipo.configuracion["firma"] = firma
        tipo.save(update_fields=["configuracion"])


def asistida(apps, schema_editor):
    TipoTramite = apps.get_model("tramites", "TipoTramite")
    for tipo in TipoTramite.objects.all():
        firma = tipo.configuracion.get("firma") or {}
        if tipo.configuracion.get("contrato", True):
            firma = {"nivel": "asistida"}
        else:
            firma = {**firma, "nivel": "asistida"}
        tipo.configuracion["firma"] = firma
        tipo.save(update_fields=["configuracion"])


class Migration(migrations.Migration):
    dependencies = [
        ("tramites", "0011_documentos_en_portal"),
    ]

    operations = [migrations.RunPython(avanzada, asistida)]
