"""
WB / Ozon Price Cleaner & Retail Price Calculator (zero external dependencies).

Cleans a messy supplier CSV (extra spaces, currency symbols, comma decimals, duplicates)
and calculates recommended marketplace retail price, break-even price, and expected net profit.
"""

from __future__ import annotations

import csv
import re
import sys
from pathlib import Path


def parse_number(raw: str) -> float | None:
    if not raw:
        return None
    cleaned = raw.strip().replace("\u00a0", "").replace(" ", "")
    cleaned = re.sub(r"[^\d,.\-]", "", cleaned)
    if not cleaned:
        return None
    if "," in cleaned and "." in cleaned:
        cleaned = cleaned.replace(",", "")
    elif "," in cleaned:
        cleaned = cleaned.replace(",", ".")
    try:
        return float(cleaned)
    except ValueError:
        return None


def clean_text(raw: str) -> str:
    return re.sub(r"\s+", " ", (raw or "").strip())


def detect_delimiter(sample: str) -> str:
    return ";" if sample.count(";") >= sample.count(",") else ","


def process_price_list(
    input_path: Path,
    output_path: Path,
    commission_pct: float = 23.0,
    logistics_rub: float = 110.0,
    ads_pct: float = 10.0,
    tax_pct: float = 6.0,
    target_margin_pct: float = 20.0,
) -> dict[str, int]:
    raw_text = input_path.read_text(encoding="utf-8-sig")
    delim = detect_delimiter(raw_text.splitlines()[0] if raw_text else ";")

    rows = list(csv.reader(raw_text.splitlines(), delimiter=delim))
    if not rows:
        raise ValueError("Input CSV is empty")

    header = [clean_text(h).lower() for h in rows[0]]
    sku_idx = next((i for i, h in enumerate(header) if "артик" in h or "sku" in h), 0)
    name_idx = next((i for i, h in enumerate(header) if "назв" in h or "товар" in h or "name" in h), 1)
    cost_idx = next((i for i, h in enumerate(header) if "цен" in h or "закуп" in h or "cost" in h or "price" in h), 2)

    seen_skus: set[str] = set()
    output_rows = [[
        "Артикул",
        "Название (очищенное)",
        "Закупка (₽)",
        "Цена в ноль (₽)",
        f"Рекомендованная цена (маржа {target_margin_pct:.0f}%)",
        "Ожидаемая прибыль / шт (₽)",
    ]]

    kept = 0
    skipped_dupes = 0
    skipped_bad = 0

    comm = commission_pct / 100.0
    ads = ads_pct / 100.0
    tax = tax_pct / 100.0
    target = target_margin_pct / 100.0

    denom_be = 1.0 - comm - ads - tax
    denom_target = 1.0 - comm - ads - tax - target
    if denom_be <= 0.05 or denom_target <= 0.05:
        raise ValueError("Sum of percentage deductions is too high")

    for row in rows[1:]:
        if len(row) <= max(sku_idx, name_idx, cost_idx):
            skipped_bad += 1
            continue
        sku = clean_text(row[sku_idx]).upper()
        name = clean_text(row[name_idx])
        cost = parse_number(row[cost_idx])

        if not sku or not name or cost is None or cost <= 0:
            skipped_bad += 1
            continue
        if sku in seen_skus:
            skipped_dupes += 1
            continue
        seen_skus.add(sku)

        break_even = (cost + logistics_rub) / denom_be
        rec_price = (cost + logistics_rub) / denom_target
        rec_price_rounded = round(rec_price / 10) * 10
        profit = rec_price_rounded * denom_be - cost - logistics_rub

        output_rows.append([
            sku,
            name,
            f"{cost:.0f}",
            f"{break_even:.0f}",
            f"{rec_price_rounded:.0f}",
            f"{profit:.0f}",
        ])
        kept += 1

    with output_path.open("w", encoding="utf-8-sig", newline="") as f:
        csv.writer(f, delimiter=";").writerows(output_rows)

    return {"kept": kept, "duplicates_removed": skipped_dupes, "invalid_removed": skipped_bad}


if __name__ == "__main__":
    src = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).with_name("sample_supplier.csv")
    dst = Path(sys.argv[2]) if len(sys.argv) > 2 else Path(__file__).with_name("cleaned_wb_price.csv")
    stats = process_price_list(src, dst)
    print(f"Done: saved {dst.name} | {stats}")
