from __future__ import annotations

from typing import Iterable

import pandas as pd

from src.utils.normalizer import apply_mapping, is_nullish, normalize_text


REQUIRED_CONTEXT_COLUMNS = ["MATRICULA", "CAMPUS", "CURSO", "DISCIPLINA", "PROFESSOR", "TURMA"]
MAPPED_TEXT_COLUMNS = ["CAMPUS", "CURSO", "DISCIPLINA", "PROFESSOR"]


def normalize_context_data(
    df: pd.DataFrame, normalized_mapping: dict[str, str]
) -> pd.DataFrame:
    transformed = df.copy()

    for col in REQUIRED_CONTEXT_COLUMNS:
        if col not in transformed.columns:
            continue
        if col in MAPPED_TEXT_COLUMNS:
            transformed[col] = transformed[col].map(
                lambda value: apply_mapping(value, normalized_mapping)
            )
        else:
            transformed[col] = transformed[col].map(normalize_text)

    return transformed


def filter_valid_rows(df: pd.DataFrame) -> pd.DataFrame:
    def has_value(value: object) -> bool:
        return not is_nullish(value)

    validity_mask = df[REQUIRED_CONTEXT_COLUMNS].applymap(has_value).all(axis=1)
    return df[validity_mask].copy()


def _to_numeric(series: pd.Series) -> pd.Series:
    prepared = series.astype(str).str.strip()
    prepared = prepared.replace(
        {
            "": None,
            "NAN": None,
            "NONE": None,
            "NULL": None,
            "NA": None,
            "N/A": None,
        }
    )
    prepared = prepared.str.replace(",", ".", regex=False)
    return pd.to_numeric(prepared, errors="coerce")


def melt_responses(df: pd.DataFrame, question_codes: Iterable[str]) -> pd.DataFrame:
    value_vars = [code for code in question_codes if code in df.columns]
    melted = df.melt(
        id_vars=REQUIRED_CONTEXT_COLUMNS,
        value_vars=value_vars,
        var_name="codigo_planilha",
        value_name="valor_resposta",
    )

    melted["valor_resposta"] = _to_numeric(melted["valor_resposta"])
    melted = melted.dropna(subset=["valor_resposta"]).copy()

    return melted
