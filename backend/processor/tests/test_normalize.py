import unittest
from decimal import Decimal

from processor.normalize import normalize_receipt


class NormalizeReceiptTests(unittest.TestCase):
    def test_purchase_is_single_expense_and_card_is_linked_payment(self):
        text = """MERCADO CENTRAL
CNPJ: 12.345.678/0001-90
Data: 14/12/2026
TOTAL R$ 128,90
CARTAO DE CREDITO R$ 128,90
"""
        result = normalize_receipt(text)
        self.assertEqual(result.merchant, "MERCADO CENTRAL")
        self.assertEqual(str(result.purchase_amount), "128.90")
        self.assertEqual(result.purchase_date, "2026-12-14")
        self.assertEqual(result.expense_count, 1)
        self.assertEqual(len(result.payments), 1)
        self.assertEqual(result.payments[0].method, "cartao_credito")
        self.assertEqual(str(result.payments[0].amount), "128.90")

    def test_multiple_payment_methods_do_not_create_extra_expenses(self):
        text = """PADARIA DO BAIRRO
TOTAL R$ 100,00
PIX R$ 40,00
VALE ALIMENTACAO R$ 60,00
"""
        result = normalize_receipt(text)
        self.assertEqual(result.purchase_amount, 100)
        self.assertEqual(result.expense_count, 1)
        self.assertEqual([p.method for p in result.payments], ["pix", "vale"])
        self.assertEqual([p.amount for p in result.payments], [40, 60])

    def test_payment_amount_after_total_does_not_replace_purchase_value(self):
        result = normalize_receipt("LOJA\nTOTAL R$ 100,00\nPIX R$ 80,00")
        self.assertEqual(result.purchase_amount, Decimal("100.00"))
        self.assertEqual(result.payments[0].amount, Decimal("80.00"))

    def test_fiscal_invoice_and_brazilian_thousands_separator(self):
        text = """DANFE - NOTA FISCAL ELETRONICA
Loja Exemplo
Número: 12345
14/12/2026
SUBTOTAL R$ 1.200,00
VALOR TOTAL R$ 1.234,56
"""
        result = normalize_receipt(text)
        self.assertEqual(result.document_type, "nota_fiscal")
        self.assertEqual(result.purchase_amount, Decimal("1234.56"))
        self.assertEqual(result.invoice_number, "12345")
        self.assertEqual(result.merchant, "Loja Exemplo")

    def test_missing_total_is_not_guessed_from_payment(self):
        result = normalize_receipt("LOJA\nCARTAO DEBITO R$ 22,50")
        self.assertIsNone(result.purchase_amount)
        self.assertEqual(result.expense_count, 0)
        self.assertIn("total_da_compra_nao_identificado", result.warnings)

    def test_validates_invoice_discount_without_counting_payment_twice(self):
        result = normalize_receipt("MERCADO\nSUBTOTAL R$ 100,00\nDESCONTO R$ 10,00\nTOTAL A PAGAR R$ 90,00\nVALE R$ 40,00\nCARTAO R$ 50,00")
        self.assertEqual(result.gross_amount, Decimal("100.00"))
        self.assertEqual(result.discount_amount, Decimal("10.00"))
        self.assertEqual(result.purchase_amount, Decimal("90.00"))
        self.assertTrue(result.discount_validation)
        self.assertEqual(sum((payment.amount for payment in result.payments)), result.purchase_amount)
        self.assertEqual(result.expense_count, 1)

    def test_flags_invalid_discount_math(self):
        result = normalize_receipt("MERCADO\nSUBTOTAL R$ 100,00\nDESCONTO R$ 12,00\nTOTAL R$ 90,00")
        self.assertFalse(result.discount_validation)
        self.assertIn("desconto_nao_confere_com_total_liquido", result.warnings)

    def test_statement_total_is_never_counted_as_a_new_expense(self):
        result = normalize_receipt("FATURA DO CARTAO\nTOTAL DA FATURA R$ 500,00")
        self.assertEqual(result.document_type, "extrato")
        self.assertIsNone(result.purchase_amount)
        self.assertEqual(result.expense_count, 0)
        self.assertIn("extrato_aguardando_vinculacao", result.warnings)

    def test_idempotency_key_ignores_whitespace_only_changes(self):
        one = normalize_receipt("LOJA\nTOTAL R$ 10,00")
        two = normalize_receipt(" LOJA  \n TOTAL R$ 10,00 \n")
        self.assertEqual(one.idempotency_key, two.idempotency_key)


if __name__ == "__main__":
    unittest.main()
