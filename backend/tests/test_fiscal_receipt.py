from decimal import Decimal

from processor.fiscal_receipt import parse_fiscal_receipt
from app.receipts import product_key, valid_gtin
from processor.bank_activity import detect_activity_type


def test_fiscal_receipt_extracts_items_discounts_and_metadata():
    text = """CNPJ do Emitente 12.345.678/0001-95
Mercado Exemplo LTDA
Rua das Flores, 10, Rio de Janeiro RJ
Documento Auxiliar da Nota Fiscal
15/12/26 20:56:53
CODIGO DESCRICAO QTDE UN VL UNIT VL TOTAL
1234 TOMATE 0,135KG 48,90 6,60
7896004400075 LEITE 1UN 9,98 9,98
DESCONTO -30,96% R$ -3,09 6,89
QTDE TOTAL DE ITENS 2
Valor a Pagar R$ 13,49
NFC-e n. 123456 Serie 607 15/12/26 20:56:53
"""
    receipt = parse_fiscal_receipt(text)
    assert receipt["company"] == "Mercado Exemplo LTDA"
    assert receipt["date"] == "2026-12-15"
    assert receipt["time"] == "20:56:53"
    assert receipt["total"] == "13.49"
    assert receipt["items_validated"]
    assert receipt["products"][0]["quantity"] == "0.135"
    assert receipt["products"][0]["unit"] == "KG"
    assert Decimal(receipt["products"][1]["net"]) == Decimal("6.89")


def test_non_fiscal_and_mismatched_receipts_do_not_validate():
    assert parse_fiscal_receipt("Extrato bancário\nTotal 10,00") is None
    receipt = parse_fiscal_receipt("Nota fiscal\n1234 ARROZ 1UN 10,00 10,00\nValor a pagar 12,00")
    assert not receipt["items_validated"]


def test_product_identity_respects_unit_and_local_codes():
    assert valid_gtin("7896004400075")
    assert product_key({"code": "7896004400075", "unit": "UN"}, {"company": "A"}) == product_key(
        {"code": "7896004400075", "unit": "UN"}, {"company": "B"})
    assert product_key({"code": "1234", "unit": "KG"}, {"company": "A"}) != product_key(
        {"code": "1234", "unit": "KG"}, {"company": "B"})


def test_card_payment_on_fiscal_note_is_not_a_card_statement():
    assert detect_activity_type("Nota Fiscal\nMercado Exemplo\nForma pagamento Cartão Débito\nValor a pagar 10,00") is None
