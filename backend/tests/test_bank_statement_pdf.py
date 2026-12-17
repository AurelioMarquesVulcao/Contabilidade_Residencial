from processor.bank_statement_pdf import is_bank_statement_pdf, parse_bank_statement_pdf


SAMPLE = """
Extrato por período
Período de 15/09/2026 a 15/12/2026
DLUberRides SAO PAULO BR 17/09/2026 11 00 -R$ 9,95 R$ 252,01 -
PIX enviado para 99 FOOD LTDA 16/09/2026 12 04 -R$ 48,07 R$ 18,20 -
PIX recebido de pessoa 15/09/2026 11 15 R$ 3.000,00 R$ 3.122,13 -
Resgate em Cofrinho 15/09/2026 15 42 R$ 500,00 R$ 619,91 -
Pagamento Fatura 29/09/2026 14 11 -R$ 70,00 R$ 499,05 -
Estorno de DLUberRides SAO PAULO BR 15/10/2026 08 12 R$ 8,94 R$ 3.506,70 -
"""


def test_detects_and_classifies_neon_period_statement_rows():
    assert is_bank_statement_pdf(SAMPLE)
    rows = parse_bank_statement_pdf(SAMPLE)

    assert [row.classification for row in rows] == [
        "expense", "expense", "income", "transfer", "card_bill", "refund",
    ]
    assert rows[0].merchant == "Uber"
    assert rows[0].date == "2026-09-17"
    assert rows[0].time == "11:00"
    assert rows[1].merchant == "99Food"
    assert rows[-1].amount == "-8.94"


def test_identical_rows_in_one_statement_are_not_collapsed():
    line = "GLOBO GLOBOPLAY RJ BR 15/10/2026 14 42 R$ 39,90 R$ 1.136,90 -"
    rows = parse_bank_statement_pdf(
        "Extrato por período\nPeríodo de 15/09/2026 a 15/12/2026\n" + line + "\n" + line
    )

    assert len(rows) == 2
    assert rows[0].idempotency_key != rows[1].idempotency_key


def test_running_balance_recovers_an_omitted_credit_sign():
    text = """
    Extrato por período
    Período de 15/09/2026 a 15/12/2026
    Uber Trip 15/10/2026 08 00 R$ 10,00 R$ 100,00 -
    Uber Trip 15/10/2026 08 05 R$ 5,00 R$ 105,00 -
    """

    rows = parse_bank_statement_pdf(text)

    assert [row.classification for row in rows] == ["expense", "refund"]
    assert rows[1].amount == "-5.00"
