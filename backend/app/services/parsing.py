from pathlib import Path

import pandas as pd

from app.config import settings

ALLOWED_EXT = {".csv", ".xlsx", ".xls"}


def read_table(path: str | Path, ext: str, sheet: str | None = None):
    """Read everything as text so no information is lost (leading zeros, dates).
    Returns (dataframe, warnings, sheet_name)."""
    warnings: list[str] = []
    sheet_name = None
    if ext == ".csv":
        df = None
        for enc in ("utf-8-sig", "latin-1"):
            try:
                df = pd.read_csv(path, dtype=str, keep_default_na=False, encoding=enc)
                if enc != "utf-8-sig":
                    warnings.append("File is not UTF-8; decoded as latin-1.")
                break
            except UnicodeDecodeError:
                continue
        if df is not None and df.shape[1] == 1:  # maybe ; or tab delimited
            df2 = pd.read_csv(path, dtype=str, keep_default_na=False, sep=None, engine="python",
                              encoding="utf-8-sig" if not warnings else "latin-1")
            if df2.shape[1] > 1:
                warnings.append("Delimiter auto-detected.")
                df = df2
        if df is None:
            raise ValueError("Could not decode CSV file")
    else:
        xl = pd.ExcelFile(path)
        sheet_name = sheet or xl.sheet_names[0]
        if len(xl.sheet_names) > 1:
            warnings.append(f"Workbook has {len(xl.sheet_names)} sheets; using '{sheet_name}'.")
        df = xl.parse(sheet_name, dtype=str, keep_default_na=False)

    df.columns = [str(c).strip() for c in df.columns]
    if len(set(df.columns)) != len(df.columns):
        raise ValueError("Duplicate column names are not supported")
    if any(c == "" or c.startswith("Unnamed:") for c in df.columns):
        warnings.append("One or more columns have no header.")
    if len(df) > settings.max_rows:
        raise ValueError(f"File has {len(df)} rows; limit is {settings.max_rows}")
    if len(df) == 0:
        warnings.append("File has no data rows.")
    return df, warnings, sheet_name
