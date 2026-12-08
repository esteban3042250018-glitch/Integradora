"""Reconocimiento de folios únicamente para los mensajes de Gmail."""
import re

from decouple import AutoConfig

from controller.app_paths import application_dir
from model.folio_format import folio_search_pattern


CONFIG = AutoConfig(search_path=str(application_dir()))
FOLIO_PATRON = re.compile(
    r'(?<![A-Za-z0-9/._-])(?P<folio>'
    r'(?:[A-Z][A-Z0-9]{0,31}\s*[-/._]\s*){1,8}\d{1,12}'
    r'(?:\s*[-/._]\s*[A-Z0-9]*[A-Z][A-Z0-9]*){0,6}'
    r'(?:\s*[-/._]\s*(?:19|20)\d{2})?'
    r'(?:\s*[-/._]\s*[A-Z0-9]*[A-Z][A-Z0-9]*){0,6}'
    r'|(?:[A-Z][A-Z0-9]{0,31}\s*[-/._]\s*){1,8}'
    r'(?:19|20)\d{2}\s*[-/._]\s*\d{1,12}'
    r'(?:\s*[-/._]\s*[A-Z0-9]*[A-Z][A-Z0-9]*){0,6}'
    r'|CVDR\s*-\s*DGO\s*-\s*\d{1,8}'
    r'|(?:FOLIO|OFICIO)\s*(?:N[O°º.]*)?\s*[:#-]?\s*'
    r'\d{1,12}(?:\s*[-/._]\s*(?:(?:19|20)\d{2}|[A-Z][A-Z0-9]*)){0,6}'
    r')(?![A-Za-z0-9]|[-/._]\s*[A-Za-z0-9])',
    re.IGNORECASE,
)


def clasificar_folio_en_texto(texto, configuraciones=()):
    """Devuelve el folio detectado y si coincide con un formato guardado."""
    for configuracion in configuraciones:
        folio = _extraer_con_patron(
            texto, folio_search_pattern(configuracion), False)
        if folio:
            return folio, True

    patron_personalizado = CONFIG('CVDR_FOLIO_REGEX', default='').strip()
    if patron_personalizado:
        try:
            patron = re.compile(patron_personalizado, re.IGNORECASE)
        except re.error as error:
            raise ValueError(
                f'CVDR_FOLIO_REGEX no es válida: {error}') from error
        folio = _extraer_con_patron(texto, patron, True)
        if folio:
            return folio, False

    return _extraer_con_patron(texto, FOLIO_PATRON, False), False


def _extraer_con_patron(texto, patron, personalizado):
    coincidencia = patron.search(texto or '')
    if not coincidencia:
        return None
    folio = coincidencia.groupdict().get('folio') or (
        coincidencia.group(1) if personalizado and coincidencia.lastindex
        else coincidencia.group(0)
    )
    folio = re.sub(r'\s*([/._-])\s*', r'\1', folio).strip()
    if not personalizado:
        folio = re.sub(
            r'^(?:FOLIO|OFICIO)\s*(?:N[O°º.]*)?\s*[:#-]?\s*',
            '', folio, flags=re.IGNORECASE)
    return folio or None
