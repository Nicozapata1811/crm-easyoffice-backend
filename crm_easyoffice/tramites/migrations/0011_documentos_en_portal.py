"""The directly implemented documents are filed by the client in the portal too.

Arriendo de vehículo (PLT-03), arriendo de estacionamiento (PLT-04) and
acuerdo de accionistas (PLT-05): the client fills in the form, reviews the
draft, confirms it, pays the list price plus VAT and the document goes to
signature. An executive can still start them in the backoffice. Both
channels pay online.
"""

from django.db import migrations

TIPOS = ("arriendo-vehiculo", "arriendo-estacionamiento", "acuerdo-accionistas")


def en_portal(apps, schema_editor):
    TipoTramite = apps.get_model("tramites", "TipoTramite")
    for tipo in TipoTramite.objects.filter(codigo__in=TIPOS):
        tipo.configuracion["canales"] = ["portal", "backoffice"]
        tipo.configuracion["requiere_pago"] = True
        tipo.save(update_fields=["configuracion"])


def solo_backoffice(apps, schema_editor):
    TipoTramite = apps.get_model("tramites", "TipoTramite")
    for tipo in TipoTramite.objects.filter(codigo__in=TIPOS):
        tipo.configuracion["canales"] = ["backoffice"]
        tipo.configuracion["requiere_pago"] = ["backoffice"]
        tipo.save(update_fields=["configuracion"])


class Migration(migrations.Migration):
    dependencies = [
        ("tramites", "0010_tipo_arriendo_estacionamiento"),
    ]

    operations = [migrations.RunPython(en_portal, solo_backoffice)]
