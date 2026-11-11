"""Mask a case's reserved data in the audit log (PLT-04).

``tramites_tramite.datos_reservados`` holds the lessor's bank account
number: its changes are recorded as "***", never its value. A frozen copy of
the ``tramites_tramite`` entry of ``core.auditoria.registro``.
"""

from django.db import migrations

from crm_easyoffice.core.auditoria import sql

TABLA = "tramites_tramite"
ENTIDAD = "tramites.tramite"
EXCLUIR = ("last_login",)


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0010_auditoria_alertas"),
        ("tramites", "0009_tramite_datos_reservados"),
    ]

    operations = [
        migrations.RunSQL(
            [
                sql.eliminar_trigger(TABLA),
                sql.crear_trigger(
                    TABLA,
                    ENTIDAD,
                    EXCLUIR,
                    ("password", "datos_reservados"),
                ),
            ],
            [
                sql.eliminar_trigger(TABLA),
                sql.crear_trigger(TABLA, ENTIDAD, EXCLUIR, ("password",)),
            ],
        ),
    ]
