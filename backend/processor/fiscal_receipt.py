"""Extract reviewable fiscal receipt fields from local OCR text."""
import hashlib
import re
import unicodedata
from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from io import BytesIO

MONEY = re.compile(r"(?<![\d,])\d[\d.]*,\s*\d{2}(?![\d,%])")
QUANTITY = re.compile(r"(?<!\w)(\d+(?:[.,]\d+)?)\s*(UN|K[G6]|PC|CX|LT|L)\b", re.I)
CODE = re.compile(r"(?<!\d)(\d{4}|\d{8,14})\s+([A-Za-zÀ-ÿ][^\n]*)")
CNPJ = re.compile(r"\b\d{2}\s*\.\s*\d{3}\s*\.\s*\d{3}\s*/\s*\d{4}\s*-\s*\d{2}\b")


def plain(value):
    return "".join(c for c in unicodedata.normalize("NFKD", value.lower()) if not unicodedata.combining(c))


def decimal_br(value):
    return Decimal(re.sub(r"\s", "", value).replace(".", "").replace(",", "."))


def amount_text(value):
    return str(value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def image_as_png(data):
    from PIL import Image, ImageOps
    from pillow_heif import register_heif_opener
    register_heif_opener()
    with Image.open(BytesIO(data)) as image:
        image = ImageOps.exif_transpose(image).convert("RGB")
        image.thumbnail((3000, 3000))
        output = BytesIO()
        image.save(output, format="PNG")
        return output.getvalue()


def fiscal_crop(data, layout):
    """Crop a photographed receipt using its fiscal header and item heading."""
    words = layout.words
    codes = [w for w in words if plain(w.text).strip(".,:") in {"codigo", "descricao"}]
    cnpjs = [w for w in words if "cnpj" in plain(w.text)]
    if not codes or not cnpjs or not layout.width or not layout.height:
        return None
    heading = min(codes, key=lambda w: w.top)
    header = min(cnpjs, key=lambda w: abs(w.top - heading.top))
    if header.top > heading.top or heading.top - header.top > layout.height * .5:
        return None
    totals = [w for w in words if plain(w.text).strip(".,:") == "total" and w.top > heading.top + layout.height * .07]
    if not totals:
        return None
    end = min(totals, key=lambda w: w.top)
    width, height = layout.width, layout.height
    left = max(0, int(heading.left - width * .04))
    limit = min(width, int(heading.left + width * .5))
    nearby = [w for w in words if header.top - height * .02 <= w.top <= end.top
              and left <= w.left < limit and w.confidence >= 35]
    right = min(width, max((w.left + w.width for w in nearby), default=limit) + int(width * .02))
    top = max(0, int(header.top - height * .025))
    bottom = min(height, int(end.top + height * .30))
    if right - left < width * .12 or bottom <= top:
        return None
    from PIL import Image
    with Image.open(BytesIO(data)) as image:
        output = BytesIO()
        image.crop((left, top, right, bottom)).save(output, format="PNG")
        return output.getvalue()


def parse_fiscal_receipt(text):
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    normalized = plain(text)
    if not any(marker in normalized for marker in ("nfc-e", "nota fiscal", "danfe", "codigo descricao")):
        return None
    cnpj = CNPJ.search(text)
    date = time = None
    dates = list(re.finditer(r"\b(\d{2})[/.](\d{2})[/.](\d{4}|\d{2})\s+(\d{2}:\d{2}(?::\d{2})?)", text))
    if dates:
        day, month, year, time = dates[-1].groups()
        try:
            date = datetime.strptime(f"{day}/{month}/{year}", "%d/%m/%Y" if len(year) == 4 else "%d/%m/%y").date().isoformat()
        except ValueError:
            time = None
    company = address = None
    if cnpj:
        pos = next((i for i, line in enumerate(lines) if CNPJ.search(line)), -1)
        if pos >= 0:
            following = lines[pos + 1:pos + 5]
            company = next((s for s in following if any(k in plain(s) for k in ("mercado", "supermerc", "ltda", "s/a", "comercio"))), None)
            if not company and following:
                company = following[0]
            address = next((s for s in following if re.search(r"\b(rua|avenida|av\.?|rodovia|estrada|praça)\b", s, re.I)), None)
            if address:
                address = re.split(r",?\s+FONE\b", address, flags=re.I)[0].strip()
    number = re.search(r"NFC.?e\s*n[.º°o]?\s*(\d+)\s+s[ée]rie\s*(\d+)", text, re.I)
    total = None
    for i, line in enumerate(lines):
        if re.search(r"valor\s+a\s+pagar|total\s+a\s+pagar|valor\s+total", plain(line)):
            matches = MONEY.findall(line) or (MONEY.findall(lines[i + 1]) if i + 1 < len(lines) else [])
            if matches:
                total = decimal_br(matches[-1])
                break
    products = []
    current = None

    def update_product(product, fragment):
        qty = list(QUANTITY.finditer(fragment))
        if qty:
            match = qty[-1]
            product["quantity"] = str(Decimal(match.group(1).replace(",", ".")))
            product["unit"] = match.group(2).upper().replace("K6", "KG")
            fragment = fragment[match.end():]
        values = MONEY.findall(fragment)
        if len(values) >= 2:
            product["unit_price"] = amount_text(decimal_br(values[-2]))
            product["gross"] = amount_text(decimal_br(values[-1]))
            expected = (Decimal(product["quantity"]) * Decimal(product["unit_price"])).quantize(Decimal(".01"), rounding=ROUND_HALF_UP)
            if abs(Decimal(product["gross"]) - expected) > Decimal(".02"):
                product["gross"] = amount_text(expected)
        elif len(values) == 1 and not product.get("gross"):
            product["unit_price"] = amount_text(decimal_br(values[0]))
            product["gross"] = amount_text(decimal_br(values[0]))

    for line in lines:
        clean = plain(line)
        if re.search(r"qtde\.?\s*total\s*de\s*itens|quantidade\s*total|valor\s+a\s+pagar", clean):
            break
        match = CODE.search(line)
        if match:
            code, fragment = match.groups()
            qty = list(QUANTITY.finditer(fragment))
            if qty and re.search(r"[{(]\s*UN\b", fragment[qty[-1].end():], re.I):
                qty = []
            cut = qty[-1].start() if qty else len(fragment)
            name = MONEY.split(fragment[:cut])[0].strip(" -:;{")
            current = {"code": code, "name": name, "quantity": "1", "unit": "UN",
                       "unit_price": None, "gross": None, "discount": "0.00"}
            if not qty and re.search(r"[{(]\s*UN\b", fragment, re.I):
                split = re.search(r"[{(]\s*UN\b", fragment, re.I)
                current["name"] = fragment[:split.start()].strip()
                update_product(current, fragment[split.start():])
            else:
                update_product(current, fragment[cut:] if qty else fragment[len(name):])
            products.append(current)
        elif current and "desconto" in clean:
            negative = re.search(r"-\s*(\d[\d.]*,\s*\d{2})(?![\d,%])", line)
            if negative:
                current["discount"] = amount_text(decimal_br(negative.group(1)))
        elif current:
            if QUANTITY.search(line) or MONEY.search(line):
                update_product(current, line)
            elif not current["gross"] and re.search(r"[A-Za-zÀ-ÿ]{2}", line):
                current["name"] += " " + line.strip(" -:;{")
    valid = bool(products) and total is not None
    subtotal = Decimal(0)
    for product in products:
        try:
            gross = Decimal(product["gross"])
            discount = Decimal(product["discount"])
            net = gross - discount
            if net < 0:
                valid = False
            product["net"] = amount_text(net)
            product["track"] = not any(word in plain(product["name"]) for word in ("sacola", "embalagem"))
            subtotal += net
        except (TypeError, InvalidOperation):
            product["net"] = None
            product["track"] = False
            valid = False
    valid = valid and subtotal == total
    cnpj_value = re.sub(r"\s+", "", cnpj.group()) if cnpj else None
    return {"company": company, "cnpj": cnpj_value, "address": address,
            "date": date, "time": time, "number": number.group(1) if number else None,
            "series": number.group(2) if number else None,
            "total": amount_text(total) if total is not None else None,
            "products": products, "items_validated": bool(valid),
            "fingerprint": hashlib.sha256((str(cnpj_value or company) + "|" +
                str(number.group(1) if number else "") + "|" + str(date) + "|" + str(time)).encode()).hexdigest()}
