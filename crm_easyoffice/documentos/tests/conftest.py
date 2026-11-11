from __future__ import annotations

from pathlib import Path

import pytest

from crm_easyoffice.core.storage import private_storage
from crm_easyoffice.documentos.models import VersionPlantilla
from crm_easyoffice.documentos.semillas import PLANTILLAS


@pytest.fixture(autouse=True)
def _plantilla_en_almacenamiento(db, _media_storage) -> None:
    """Each test has its own private storage; put the seeded templates back."""
    for version in VersionPlantilla.objects.select_related("plantilla"):
        destino = Path(private_storage.path(version.archivo.name))
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_bytes(PLANTILLAS[version.plantilla.codigo].read_bytes())


@pytest.fixture
def firma_asistida(db) -> None:
    """Put every case type on the assisted signature (tramites 0012 made the
    advanced one the default): for tests of the executive's signed upload,
    or of the template's own signer order.
    """
    from crm_easyoffice.tramites.formularios import sin_contrato  # noqa: PLC0415
    from crm_easyoffice.tramites.models import TipoTramite  # noqa: PLC0415

    for tipo in TipoTramite.objects.all():
        if sin_contrato(tipo):
            firma = tipo.configuracion["firma"]
            tipo.configuracion["firma"] = {**firma, "nivel": "asistida"}
        else:
            tipo.configuracion["firma"] = {"nivel": "asistida"}
        tipo.save(update_fields=["configuracion"])
