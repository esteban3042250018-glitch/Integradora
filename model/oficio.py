"""Entidad de dominio para encapsular los datos de un oficio."""


class Oficio:
    ESTADOS_VALIDOS = frozenset({
        'Borrador', 'Creado', 'Aprobado', 'Enviado', 'Acusado',
    })

    def __init__(
        self, folio, asunto, area_emisora, recepcion, cuerpo='', estado='Borrador',
    ):
        self._folio = ''
        self._asunto = ''
        self._area_emisora = ''
        self._recepcion = ''
        self._cuerpo = ''
        self._estado = ''
        self.set_folio(folio)
        self.set_asunto(asunto)
        self.set_area_emisora(area_emisora)
        self.set_recepcion(recepcion)
        self.set_cuerpo(cuerpo)
        self.estado = estado

    def get_folio(self):
        return self._folio

    def set_folio(self, valor):
        valor = str(valor or '').strip()
        if not valor:
            raise ValueError('El folio del oficio es obligatorio.')
        self._folio = valor

    def get_asunto(self):
        return self._asunto

    def set_asunto(self, valor):
        valor = str(valor or '').strip()
        if not valor:
            raise ValueError('El asunto del oficio es obligatorio.')
        self._asunto = valor

    def get_area_emisora(self):
        return self._area_emisora

    def set_area_emisora(self, valor):
        valor = str(valor or '').strip()
        if not valor:
            raise ValueError('El área emisora del oficio es obligatoria.')
        self._area_emisora = valor

    def get_recepcion(self):
        return self._recepcion

    def set_recepcion(self, valor):
        valor = str(valor or '').strip()
        if not valor:
            raise ValueError('La recepción del oficio es obligatoria.')
        self._recepcion = valor

    def get_cuerpo(self):
        return self._cuerpo

    def set_cuerpo(self, valor):
        self._cuerpo = str(valor or '').strip()

    @property
    def estado(self):
        return self._estado

    @estado.setter
    def estado(self, valor):
        estado = str(valor or '').strip().title()
        if estado not in self.ESTADOS_VALIDOS:
            raise ValueError(f'El estado {valor!r} no es válido para un oficio.')
        self._estado = estado

    def get_estado(self):
        return self.estado

    def set_estado(self, valor):
        self.estado = valor

    def to_dict(self):
        return {
            'folio': self.get_folio(),
            'asunto': self.get_asunto(),
            'area_emisora': self.get_area_emisora(),
            'recepcion': self.get_recepcion(),
            'cuerpo': self.get_cuerpo(),
            'estado': self.estado,
        }
