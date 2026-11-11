"""Turn Easy Office's PLT-05 Word template into a docxtpl template.

PLT-05 is a shareholders' agreement of a SpA: the shareholders, the articles
they change in the statutes, and the agent who registers the change. Its
values are ``«MARKERS»`` (OB-08). What is its own:

- **Shareholders repeat.** The template shows one: its passage in the
  opening, its name in the closing "facultan" sentence and its signature
  line are repeated for each.
- **Articles are optional and ordered.** Each of the template's three
  articles prints only when chosen, in the order chosen, numbered from 1.
  A new article is one more entry in ``ARTICULOS`` here and in
  tramites.formularios.plt05; no text is invented.

Only placeholders change; the legal text stays as Easy Office wrote it.

ASSUMPTION: pending validation with Easy Office. Several shareholders are
separated by "; " in the opening and in the closing sentence, each
introduced by the template's own "don" (OB-18).
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING
from xml.sax.saxutils import escape

from . import comun
from . import ooxml

if TYPE_CHECKING:
    from collections.abc import Callable

# «MARKER» → context path, outside the repeated passages.
MARCADORES = {
    "RAZON_SOCIAL_ACTUAL": "empresa.razon_social",
    "CIUDAD": "ciudad",
    "FECHA": "fecha",
    "NUMERO_ACCIONISTAS": "numero_accionistas",
    "MANDATARIO_NOMBRE": "mandatario.nombre",
    "MANDATARIO_RUT": "mandatario.rut",
}

# Inside a passage repeated per shareholder (``a``).
ACCIONISTA = {
    "ACCIONISTA_NOMBRE": "a.nombre",
    "ACCIONISTA_RUT": "a.rut",
    "ACCIONISTA_NACIONALIDAD": "a.nacionalidad",
    "ACCIONISTA_ESTADO_CIVIL": "a.estado_civil",
    "ACCIONISTA_PROFESION": "a.profesion",
    "ACCIONISTA_DOMICILIO": "a.domicilio",
    "ACCIONISTA_COMUNA": "a.comuna",
    "ACCIONISTA_REGION": "a.region",
    "ACCIONISTA_N_ACCIONES": "a.acciones",
    "ACCIONISTA_CAPITAL": "a.capital",
}

# Each article of the template: its ``tipo`` (tramites.formularios.plt05),
# words only its paragraph has, the number it was typed with, and its own
# markers (``art`` is the article being printed).
ARTICULOS = [
    (
        "representante",
        "como representante legal y gerente",
        1,
        {
            "REP_SALIENTE_NOMBRE": "art.saliente",
            "REP_ENTRANTE_NOMBRE": "art.entrante_nombre",
            "REP_ENTRANTE_RUT": "art.entrante_rut",
        },
    ),
    (
        "razon_social",
        "razón social antigua",
        2,
        {"RAZON_SOCIAL_NUEVA": "art.nueva"},
    ),
    (
        "nombre_fantasia",
        "nombre de fantasía antiguo",
        3,
        {"NOMBRE_FANTASIA_ACTUAL": "art.actual", "NOMBRE_FANTASIA_NUEVO": "art.nuevo"},
    ),
]

CADA_ACCIONISTA = "{% for a in accionistas %}{% if not loop.first %}; {% endif %}"
FIN = "{% endfor %}"

PASAJE = "los cuales se individualizan"
FACULTAN = "Finalmente, los accionistas"
FIRMA = "_____________________"

NUMERO = re.compile(r"(<w:t(?: [^>]*)?>)(\d)\.")


def _parrafo(etiqueta: str) -> str:
    """A paragraph holding one ``{%p … %}`` tag; docxtpl replaces all of it."""
    return f"<w:p><w:r><w:t>{escape(etiqueta)}</w:t></w:r></w:p>"


def _en_parrafo(doc: str, aguja: str, editar: Callable[[str], str]) -> str:
    """Edit the only paragraph that holds ``aguja``."""
    parrafo = ooxml.paragraph_containing(doc, aguja)
    return doc[: parrafo.start()] + editar(parrafo.group(0)) + doc[parrafo.end() :]


def _envolver_run(texto: str, contenido: str, antes: str, despues: str) -> str:
    """Put text around the content of the run whose whole text is ``contenido``."""
    return ooxml.set_run_text(texto, contenido, f"{antes}{contenido}{despues}")


def _pasaje(doc: str) -> str:
    """The opening names every shareholder: its one-run passage repeats."""

    def editar(texto: str) -> str:
        pasajes = [
            ooxml.run_text(m.group(0))
            for m in ooxml.runs(texto)
            if "«ACCIONISTA_NOMBRE»" in ooxml.run_text(m.group(0))
        ]
        if len(pasajes) != 1 or "«ACCIONISTA_CAPITAL»" not in pasajes[0]:
            msg = "template drift: the shareholder passage is not one run"
            raise ValueError(msg)
        texto = _envolver_run(texto, pasajes[0], CADA_ACCIONISTA, FIN)
        return comun.marcadores({**MARCADORES, **ACCIONISTA})(texto)

    return _en_parrafo(doc, PASAJE, editar)


def _facultan(doc: str) -> str:
    """The closing sentence names every shareholder again, then the agent.

    Typed in runs "don" … "«ACCIONISTA_NOMBRE»" … "«ACCIONISTA_RUT»": the
    loop opens in the first and closes in the last.
    """

    def editar(texto: str) -> str:
        texto = _envolver_run(texto, "don", CADA_ACCIONISTA, "")
        texto = _envolver_run(texto, "«ACCIONISTA_RUT»", "", FIN)
        return comun.marcadores({**MARCADORES, **ACCIONISTA})(texto)

    return _en_parrafo(doc, FACULTAN, editar)


def _firmas(doc: str) -> str:
    """One signature line per shareholder: the whole paragraph repeats."""

    def editar(texto: str) -> str:
        return (
            _parrafo("{%p for a in accionistas %}")
            + comun.marcadores(ACCIONISTA)(texto)
            + _parrafo("{%p endfor %}")
        )

    return _en_parrafo(doc, FIRMA, editar)


def _articulos(doc: str) -> str:
    """Each article prints when chosen, in the chosen order, numbered from 1."""
    primero, ultimo = ARTICULOS[0][0], ARTICULOS[-1][0]
    for tipo, aguja, numero, marcadores in ARTICULOS:

        def editar(
            texto: str,
            tipo: str = tipo,
            numero: int = numero,
            marcadores: dict[str, str] = marcadores,
        ) -> str:
            hallado = NUMERO.search(texto)
            if hallado is None or int(hallado.group(2)) != numero:
                msg = f"template drift: article {tipo!r} is not numbered {numero}"
                raise ValueError(msg)
            texto = (
                texto[: hallado.start()]
                + f"{hallado.group(1)}{{{{ loop.index }}}}."
                + texto[hallado.end() :]
            )
            texto = (
                _parrafo(f"{{%p if art.tipo == '{tipo}' %}}")
                + comun.marcadores({**MARCADORES, **marcadores})(texto)
                + _parrafo("{%p endif %}")
            )
            if tipo == primero:
                texto = _parrafo("{%p for art in articulos %}") + texto
            if tipo == ultimo:
                texto += _parrafo("{%p endfor %}")
            return texto

        doc = _en_parrafo(doc, aguja, editar)
    return doc


def convertir(origen: bytes) -> bytes:
    """PLT-05 as Easy Office wrote it → the docxtpl template for version 1.

    Raises:
        ValueError: The template does not have the expected structure.
        KeyError: A marker has no source in its map.
    """
    return comun.convertir(
        origen,
        [_pasaje, _facultan, _firmas, _articulos, comun.marcadores(MARCADORES)],
    )
