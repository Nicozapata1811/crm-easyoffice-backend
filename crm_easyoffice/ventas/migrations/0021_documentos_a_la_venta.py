"""Arriendo de vehículo, arriendo de estacionamiento and acuerdo de accionistas
are sold online: their catalogue cards are bookable and open their request
form in the portal, where the client pays the list price plus VAT once the
draft is confirmed. Their prices stay fictitious until Easy Office sends its
price list.
"""

from django.db import migrations

SERVICIOS = ("arriendo-vehiculo", "arriendo-estacionamiento", "acuerdo-accionistas")


def a_la_venta(apps, schema_editor):
    apps.get_model("ventas", "Servicio").objects.filter(
        codigo__in=SERVICIOS,
        precio_base__isnull=False,
    ).update(se_vende_en_portal=True)


def fuera_de_venta(apps, schema_editor):
    apps.get_model("ventas", "Servicio").objects.filter(codigo__in=SERVICIOS).update(
        se_vende_en_portal=False,
    )


class Migration(migrations.Migration):
    dependencies = [
        ("ventas", "0020_precio_arriendo_estacionamiento"),
    ]

    operations = [migrations.RunPython(a_la_venta, fuera_de_venta)]
