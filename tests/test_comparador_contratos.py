import unittest

from comparador_contratos import comparar_textos, formatar_diff_para_auditoria


class TestComparadorContratos(unittest.TestCase):
    def test_textos_identicos(self):
        resultado = comparar_textos("Cláusula 1\nCláusula 2", "Cláusula 1\nCláusula 2")
        self.assertTrue(resultado["identicos"])
        self.assertEqual(resultado["adicionadas"], 0)
        self.assertEqual(resultado["removidas"], 0)
        self.assertEqual(resultado["inalteradas"], 2)
        self.assertEqual(resultado["similaridade"], 1.0)
        self.assertEqual(resultado["unified_diff"], "")

    def test_detecta_adicoes_e_remocoes(self):
        v1 = "Prazo: 12 meses.\nMulta: 10%."
        v2 = "Prazo: 24 meses.\nMulta: 10%.\nReajuste: IPCA."
        resultado = comparar_textos(v1, v2)

        self.assertFalse(resultado["identicos"])
        self.assertEqual(resultado["adicionadas"], 2)
        self.assertEqual(resultado["removidas"], 1)
        self.assertEqual(resultado["inalteradas"], 1)
        self.assertIn("-Prazo: 12 meses.", resultado["unified_diff"])
        self.assertIn("+Prazo: 24 meses.", resultado["unified_diff"])
        self.assertIn("+Reajuste: IPCA.", resultado["unified_diff"])

    def test_formatar_diff_para_auditoria(self):
        diff = comparar_textos("A\nB", "A\nC")
        texto = formatar_diff_para_auditoria(diff, "original", "revisada")
        self.assertIn("original -> revisada", texto)
        self.assertIn("UNIFIED DIFF", texto)
        self.assertIn("-B", texto)
        self.assertIn("+C", texto)


if __name__ == "__main__":
    unittest.main()
