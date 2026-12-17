from processor.bank_activity import detect_activity_type, parse_activity_transactions
from processor.models import OCRLayout, OCRWord


def _word(text, left, top, width=42, height=16):
    return OCRWord(text=text, left=left, top=top, width=width, height=height, confidence=95)


def test_uber_activity_uses_split_month_day_badges():
    layout = OCRLayout(width=738, height=500, words=(
        _word("dez.", 50, 105, 36), _word("11", 62, 130, 20),
        _word("UberX", 210, 205, 60), _word("R$10,03", 520, 205, 80),
        _word("20:14", 440, 205, 50),
    ))

    rows = parse_activity_transactions(layout, activity_type="uber_activity", default_year=2026)

    assert len(rows) == 1
    assert rows[0].date == "2026-12-11"
    assert rows[0].time == "20:14"
    assert rows[0].classification == "supporting_uber_activity"
    assert rows[0].amount == "10.03"


def test_bank_activity_keeps_expense_and_transfer_distinct():
    layout = OCRLayout(width=600, height=600, words=(
        _word("11 dezembro 2026", 30, 130, 180),
        _word("Uber Rides Sao Paulo", 30, 230, 230), _word("10:03", 260, 230, 50),
        _word("R$10,03", 470, 230, 80),
        _word("Pix enviado para Adriana", 30, 380, 260), _word("19:06", 300, 380, 50),
        _word("R$38,50", 470, 380, 80),
    ))

    rows = parse_activity_transactions(layout, activity_type="bank_activity", default_year=2026)

    assert len(rows) == 2
    by_class = {row.classification: row for row in rows}
    assert by_class["expense"].merchant == "Uber"
    assert by_class["expense"].date == "2026-12-11"
    assert by_class["transfer"].merchant is None
    assert by_class["transfer"].amount == "38.50"


def test_cropped_bank_history_is_detected_without_screen_title():
    text = """
    Hoje 11 dezembro
    Uber Rides Sao Paulo Br Transporte R$ 10,03 20:02
    Pix enviado para pessoa Enviados R$ 38,50 19:06
    Restaurante Bares e restaurantes R$ 76,00 14:02
    """

    assert detect_activity_type(text) == "bank_activity"
