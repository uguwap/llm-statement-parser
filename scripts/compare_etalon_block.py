from __future__ import annotations

from pathlib import Path

import pandas as pd

ETALON = [
    ("27.09.2017", "59.00", "debit", "sms"),
    ("27.09.2017", "590.00", "debit", "обслуж"),
    ("27.09.2017", "69.76", "debit", "страх"),
    ("22.10.2017", "590.00", "debit", "штраф"),
    ("26.10.2017", "8700.00", "credit", "пополн"),
    ("27.10.2017", "256.32", "debit", "процент"),
    ("27.10.2017", "59.00", "debit", "sms"),
    ("27.10.2017", "1.01", "debit", "страх"),
    ("20.11.2017", "200.00", "credit", "пополн"),
    ("27.11.2017", "2.72", "debit", "процент"),
    ("27.11.2017", "59.00", "debit", "sms"),
    ("15.12.2017", "260.00", "debit", "avtomoyka"),
    ("18.12.2017", "19000.00", "debit", "magazin"),
    ("27.12.2017", "59.00", "debit", "sms"),
    ("27.12.2017", "171.72", "debit", "страх"),
    ("20.01.2018", "1500.00", "credit", "пополн"),
    ("27.01.2018", "59.00", "debit", "sms"),
]


def norm_amt(value: object) -> str:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return ""
    text = str(value).replace(" ", "").replace(",", ".")
    try:
        return f"{float(text):.2f}"
    except ValueError:
        return text


def format_date(value: object) -> str:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return ""
    if hasattr(value, "strftime"):
        return value.strftime("%d.%m.%Y")
    text = str(value).strip()
    if len(text) >= 10 and text[4] == "-":
        parts = text[:10].split("-")
        if len(parts) == 3:
            return f"{parts[2]}.{parts[1]}.{parts[0]}"
    return text[:10]


def load_ops(path: Path) -> pd.DataFrame:
    raw = pd.read_excel(path, sheet_name=0, header=None)
    data = raw.iloc[8:].copy()
    data = data.iloc[:, [2, 7, 8, 9]]
    data.columns = ["date", "debit", "credit", "purpose"]
    return data.dropna(subset=["date"], how="all")


ETALON_DATES = (
    "27.09.2017",
    "22.10.2017",
    "26.10.2017",
    "27.10.2017",
    "20.11.2017",
    "27.11.2017",
    "15.12.2017",
    "18.12.2017",
    "27.12.2017",
    "20.01.2018",
    "27.01.2018",
)


def window_rows(data: pd.DataFrame) -> list[tuple[str, str, str, str]]:
    rows: list[tuple[str, str, str, str]] = []
    for _, record in data.iterrows():
        date_text = str(record["date"])
        if not any(token in date_text for token in ETALON_DATES):
            continue
        purpose = str(record["purpose"]) if pd.notna(record["purpose"]) else ""
        rows.append(
            (
                date_text,
                norm_amt(record["debit"]),
                norm_amt(record["credit"]),
                purpose,
            )
        )
    return rows


def check_etalon(rows: list[tuple[str, str, str, str]]) -> None:
    for date, amount, side, keyword in ETALON:
        debit_hits = [
            row
            for row in rows
            if date in row[0] and norm_amt(row[1]) == norm_amt(amount)
        ]
        credit_hits = [
            row
            for row in rows
            if date in row[0] and norm_amt(row[2]) == norm_amt(amount)
        ]
        if side == "debit":
            correct, wrong = debit_hits, credit_hits
        else:
            correct, wrong = credit_hits, debit_hits
        if correct:
            status = "OK"
        elif wrong:
            status = "SWAPPED"
        else:
            status = "MISS"
        sample = (correct or wrong)[0][3][:60] if (correct or wrong) else ""
        print(f"  {date} {amount} {side}: {status} | {sample}")


def main() -> None:
    for version in ("v5", "final"):
        path = Path("output") / (
            f"Тинькофф_-{version}.xlsx" if version != "final" else "Тинькофф_.xlsx"
        )
        if not path.exists() and version == "final":
            path = Path("output") / "Тинькофф_-v6.xlsx"
        if not path.exists():
            print(f"skip {version}: no file")
            continue
        data = load_ops(path)
        rows = window_rows(data)
        label = version
        print(f"=== {label} total_ops={len(data)} window_ops={len(rows)} ===")
        for row in rows:
            side = f"D={row[1]}" if float(row[1] or 0) > 0 else f"C={row[2]}"
            print(f"  {row[0]} {side} | {row[3][:75]}")
        print("--- etalon ---")
        check_etalon(rows)
        print()
        continue

    for version in ("v3", "v4"):
        path = Path("output") / f"Тинькофф_-{version}.xlsx"
        if not path.exists():
            print(f"skip {version}: no file")
            continue
        data = load_ops(path)
        rows = window_rows(data)
        print(f"=== {version} total_ops={len(data)} window_ops={len(rows)} ===")
        for row in rows:
            side = f"D={row[1]}" if float(row[1] or 0) > 0 else f"C={row[2]}"
            print(f"  {row[0]} {side} | {row[3][:75]}")
        print("--- etalon ---")
        check_etalon(rows)
        print()


if __name__ == "__main__":
    main()
