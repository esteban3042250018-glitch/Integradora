import unittest

from model.flujo_estados import validar_transicion as _validar_transicion
from model.flujo_estados import oficio_ya_supero_creacion


class FlujoEstadosTests(unittest.TestCase):
    def test_reserved_folio_is_not_treated_as_an_advanced_state(self):
        for estado in (None, 'Borrador', 'Creado'):
            with self.subTest(estado=estado):
                self.assertFalse(oficio_ya_supero_creacion(estado))

    def test_only_later_workflow_states_block_initial_creation(self):
        for estado in ('Aprobado', 'Enviado', 'Acusado'):
            with self.subTest(estado=estado):
                self.assertTrue(oficio_ya_supero_creacion(estado))

    def test_only_next_state_is_allowed(self):
        for actual, nuevo in (
            ('Creado', 'Aprobado'),
            ('Aprobado', 'Enviado'),
            ('Enviado', 'Acusado'),
        ):
            with self.subTest(actual=actual, nuevo=nuevo):
                _validar_transicion(actual, nuevo)

    def test_cannot_skip_a_state(self):
        for actual, nuevo in (
            ('Creado', 'Enviado'),
            ('Creado', 'Acusado'),
            ('Aprobado', 'Acusado'),
        ):
            with self.subTest(actual=actual, nuevo=nuevo):
                with self.assertRaisesRegex(ValueError, 'Primero debes completar'):
                    _validar_transicion(actual, nuevo)

    def test_cannot_return_to_a_previous_or_same_state(self):
        for actual, nuevo in (
            ('Aprobado', 'Creado'),
            ('Enviado', 'Aprobado'),
            ('Acusado', 'Enviado'),
            ('Creado', 'Creado'),
        ):
            with self.subTest(actual=actual, nuevo=nuevo):
                with self.assertRaisesRegex(ValueError, 'No se puede regresar'):
                    _validar_transicion(actual, nuevo)


if __name__ == '__main__':
    unittest.main()
