import unittest

from model.oficio import Oficio


class OficioTests(unittest.TestCase):
    def test_getters_and_setters_manage_encapsulated_fields(self):
        oficio = Oficio(
            'IPN/001',
            'Asunto original',
            'Dirección',
            'Destinatario',
            '<p>Contenido</p>',
        )

        oficio.set_asunto('  Asunto actualizado  ')
        oficio.set_area_emisora('  Informática  ')
        oficio.set_recepcion('  Oficina central  ')
        oficio.set_cuerpo('  <p>Texto</p>  ')

        self.assertEqual(oficio.get_folio(), 'IPN/001')
        self.assertEqual(oficio.get_asunto(), 'Asunto actualizado')
        self.assertEqual(oficio.get_area_emisora(), 'Informática')
        self.assertEqual(oficio.get_recepcion(), 'Oficina central')
        self.assertEqual(oficio.get_cuerpo(), '<p>Texto</p>')
        self.assertFalse(hasattr(oficio, 'asunto'))

    def test_estado_property_validates_and_normalizes_state(self):
        oficio = Oficio(
            'IPN/001',
            'Asunto',
            'Dirección',
            'Destinatario',
        )

        oficio.estado = 'creado'

        self.assertEqual(oficio.estado, 'Creado')
        self.assertEqual(oficio.get_estado(), 'Creado')
        with self.assertRaisesRegex(ValueError, 'no es válido'):
            oficio.set_estado('En proceso')

    def test_required_fields_cannot_be_set_empty(self):
        oficio = Oficio(
            'IPN/001',
            'Asunto',
            'Dirección',
            'Destinatario',
        )

        with self.assertRaisesRegex(ValueError, 'asunto'):
            oficio.set_asunto(' ')
        with self.assertRaisesRegex(ValueError, 'folio'):
            oficio.set_folio('')


if __name__ == '__main__':
    unittest.main()
