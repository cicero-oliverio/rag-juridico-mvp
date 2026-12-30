from datetime import date
import unittest
from unittest.mock import Mock, patch

from calculadoras import (
    calcular_correcao_monetaria,
    calcular_prazo_processual,
    consultar_serie_bcb,
    feriados_nacionais,
)


class TestCalculadoras(unittest.TestCase):
    def test_feriados_nacionais_inclui_fixos_e_moveis(self):
        feriados_2026 = feriados_nacionais(2026)
        self.assertIn(date(2026, 1, 1), feriados_2026)
        self.assertIn(date(2026, 11, 20), feriados_2026)
        self.assertIn(date(2026, 12, 25), feriados_2026)
        # Páscoa 2026: 05/04/2026 -> Sexta-feira Santa: 03/04/2026
        self.assertIn(date(2026, 4, 3), feriados_2026)
        self.assertIn(date(2026, 6, 4), feriados_2026)  # Corpus Christi

    def test_prazo_dias_uteis_pula_fim_de_semana_e_feriado(self):
        # Quinta-feira 02/04/2026 -> sexta 03/04 é Sexta-feira Santa, seg 06/04 inicia
        res = calcular_prazo_processual(date(2026, 4, 2), 3, modo="uteis")
        self.assertEqual(res["primeiro_dia"], date(2026, 4, 6))
        self.assertEqual(res["data_final"], date(2026, 4, 8))

    def test_prazo_dias_corridos_prorroga_vencimento_em_fim_de_semana(self):
        # Sexta 10/04/2026 -> 1º dia útil seg 13/04 -> 6 dias corridos = sáb 18/04 -> prorroga seg 20/04
        res = calcular_prazo_processual(date(2026, 4, 10), 6, modo="corridos")
        self.assertEqual(res["primeiro_dia"], date(2026, 4, 13))
        self.assertEqual(res["data_final"], date(2026, 4, 20))

    def test_prazo_respeita_feriado_local_extra(self):
        res = calcular_prazo_processual(
            date(2026, 4, 6),
            2,
            modo="uteis",
            feriados_extras={date(2026, 4, 7)},
        )
        self.assertEqual(res["primeiro_dia"], date(2026, 4, 8))
        self.assertEqual(res["data_final"], date(2026, 4, 9))

    def test_calcular_correcao_monetaria_composta_com_juros(self):
        indices = [
            {"data": "01/01/2026", "valor": "1.0"},
            {"data": "01/02/2026", "valor": "2.0"},
        ]
        res = calcular_correcao_monetaria(1000.0, indices, juros_mensal_pct=1.0)
        # 1000 * 1.01 * 1.02 = 1030.20 | juros = 1030.20 * 0.01 * 2 = 20.604 -> total = 1050.80
        self.assertEqual(res["valor_corrigido"], 1030.20)
        self.assertEqual(res["correcao"], 30.20)
        self.assertEqual(res["juros"], 20.60)
        self.assertEqual(res["valor_total"], 1050.80)
        self.assertEqual(res["meses"], 2)

    def test_consultar_serie_bcb_chama_endpoint_correto(self):
        resposta = Mock()
        resposta.json.return_value = [{"data": "01/01/2026", "valor": "0.5"}]
        with patch("calculadoras.requests.get", return_value=resposta) as get_mock:
            dados = consultar_serie_bcb(433, date(2026, 1, 1), date(2026, 1, 31))

        self.assertEqual(len(dados), 1)
        get_mock.assert_called_once()
        self.assertIn("bcdata.sgs.433/dados", get_mock.call_args.args[0])


if __name__ == "__main__":
    unittest.main()
