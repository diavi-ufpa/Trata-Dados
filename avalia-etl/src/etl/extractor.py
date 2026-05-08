from __future__ import annotations

from pathlib import Path
from typing import Iterable

import pandas as pd

from src.utils.normalizer import normalize_header


CONTEXT_ALIASES: dict[str, list[str]] = {
    "MATRICULA": ["MATRICULA", "IDENTIFICADOR_ALUNO"],
    "CAMPUS": ["CAMPUS"],
    "CURSO": ["CURSO", "CURSO2"],
    "DISCIPLINA": ["DISCIPLINA", "NOME_DISCIPLINA"],
    "PROFESSOR": ["PROFESSOR", "DOCENTE"],
    "TURMA": ["TURMA", "CODIGO", "CODIGO_TURMA"],
}


def read_discente_csv(file_path: str | Path) -> pd.DataFrame:
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"Arquivo nao encontrado: {path}")

    encodings = ("utf-8", "latin1", "cp1252")
    for encoding in encodings:
        try:
            return pd.read_csv(path, sep=";", dtype=str, encoding=encoding, low_memory=False)
        except UnicodeDecodeError:
            continue
    return pd.read_csv(path, sep=";", dtype=str, low_memory=False)


def _build_column_lookup(columns: Iterable[str]) -> dict[str, str]:
    lookup: dict[str, str] = {}
    for col in columns:
        normalized = normalize_header(col)
        if normalized and normalized not in lookup:
            lookup[normalized] = col
    return lookup


def _resolve_context_columns(lookup: dict[str, str]) -> dict[str, str]:
    selected: dict[str, str] = {}
    missing: list[str] = []

    for canonical, aliases in CONTEXT_ALIASES.items():
        found = None
        for alias in aliases:
            alias_normalized = normalize_header(alias)
            if alias_normalized in lookup:
                found = lookup[alias_normalized]
                break
        if found:
            selected[canonical] = found
        else:
            missing.append(canonical)

    if missing:
        missing_str = ", ".join(missing)
        raise ValueError(
            "Colunas obrigatorias ausentes no CSV: "
            f"{missing_str}. Esperado pelo menos: Matricula, Campus, Curso, "
            "Disciplina, Professor e Turma."
        )
    return selected


def load_csv_with_schema(
    file_path: str | Path, question_codes: Iterable[str]
) -> tuple[pd.DataFrame, list[str], list[str]]:
    raw_df = read_discente_csv(file_path)
    lookup = _build_column_lookup(raw_df.columns)
    context_columns = _resolve_context_columns(lookup)

    selected_columns = list(context_columns.values())
    question_original_to_code: dict[str, str] = {}

    for code in question_codes:
        normalized_code = normalize_header(code)
        if normalized_code in lookup:
            original_col = lookup[normalized_code]
            question_original_to_code[original_col] = code.upper()
            selected_columns.append(original_col)

    if not question_original_to_code:
        raise ValueError(
            "Nenhuma coluna de pergunta mapeada foi encontrada no CSV. "
            "Verifique config/questoes_discente.json."
        )

    selected_columns = list(dict.fromkeys(selected_columns))
    filtered_df = raw_df[selected_columns].copy()

    rename_map = {source: target for target, source in context_columns.items()}
    rename_map.update(question_original_to_code)
    filtered_df = filtered_df.rename(columns=rename_map)

    selected_set = set(selected_columns)
    ignored_columns = [column for column in raw_df.columns if column not in selected_set]
    found_questions = sorted(set(question_original_to_code.values()))

    return filtered_df, ignored_columns, found_questions
