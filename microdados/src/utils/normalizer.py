from __future__ import annotations

import math
import re
import unicodedata
from typing import Any

import pandas as pd


NULL_TOKENS = {"", "NAN", "NONE", "NULL", "N/A", "NA"}


def is_nullish(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, float) and math.isnan(value):
        return True
    return str(value).strip().upper() in NULL_TOKENS


def remove_accents(value: str) -> str:
    return "".join(
        char
        for char in unicodedata.normalize("NFD", value)
        if unicodedata.category(char) != "Mn"
    )


def normalize_text(value: Any) -> str:
    if is_nullish(value):
        return ""
    text = remove_accents(str(value).strip())
    text = re.sub(r"\s+", " ", text)
    return text.upper()


def normalize_header(value: Any) -> str:
    text = normalize_text(value)
    text = text.replace("-", "_").replace(".", "_")
    text = re.sub(r"[^A-Z0-9_]", "", text)
    return re.sub(r"_+", "_", text).strip("_")


def sanitize_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    sanitized = df.copy()
    sanitized.columns = [normalize_header(column) for column in sanitized.columns]
    for column in sanitized.select_dtypes(include=["object", "string"]).columns:
        sanitized[column] = sanitized[column].map(normalize_text)
    return sanitized


def parse_bool(value: Any) -> bool:
    text = normalize_text(value)
    return text in {"1", "TRUE", "T", "SIM", "S", "YES", "Y"}
