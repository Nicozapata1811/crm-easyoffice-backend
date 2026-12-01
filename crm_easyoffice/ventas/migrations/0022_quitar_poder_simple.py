"""The poder simple leaves the portal catalogue.

Seeded by 0010 as a "Próximamente" card with no price, case type or form.
Its template has not arrived, so the card is hidden. The row stays: it is a
document Easy Office confirmed, and showing it again is setting
``visible_en_portal`` in the admin once it is built.
"""

from django.db import migrations

CODIGO = "poder-simple"


def ocultar(apps, schema_editor):
    apps.get_model("ventas", "Servicio").objects.filter(codigo=CODIGO).update(
        visible_en_portal=False,
    )


def mostrar(apps, schema_editor):
    apps.get_model("ventas", "Servicio").objects.filter(codigo=CODIGO).update(
        visible_en_portal=True,
    )


class Migration(migrations.Migration):
    dependencies = [
        ("ventas", "0021_documentos_a_la_venta"),
    ]

    operations = [migrations.RunPython(ocultar, mostrar)]
