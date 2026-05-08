from __future__ import annotations

from typing import Any, Iterable

import pandas as pd
from psycopg2.extras import execute_values

from src.db import queries


def fetch_existing_dimension_values(connection: Any) -> dict[str, set[str] | set[tuple[str, str]]]:
    with connection.cursor() as cursor:
        cursor.execute(queries.SELECT_LOCALIDADES)
        localidade_rows = cursor.fetchall()

        cursor.execute(queries.SELECT_DISCIPLINAS)
        disciplina_rows = cursor.fetchall()

        cursor.execute(queries.SELECT_PERGUNTAS)
        pergunta_rows = cursor.fetchall()

    localidade_pairs = {(row[0], row[1]) for row in localidade_rows}
    campi = {row[0] for row in localidade_rows}
    cursos = {row[1] for row in localidade_rows}
    disciplinas = {row[0] for row in disciplina_rows}
    perguntas = {row[0] for row in pergunta_rows}

    return {
        "localidade_pairs": localidade_pairs,
        "campi": campi,
        "cursos": cursos,
        "disciplinas": disciplinas,
        "perguntas": perguntas,
    }


def upsert_periodo(connection: Any, periodo: str) -> int:
    with connection.cursor() as cursor:
        cursor.execute(queries.UPSERT_PERIODO, (periodo,))
        return int(cursor.fetchone()[0])


def upsert_localidades(
    connection: Any, localidades: Iterable[tuple[str, str]]
) -> dict[tuple[str, str], int]:
    id_map: dict[tuple[str, str], int] = {}
    with connection.cursor() as cursor:
        for campus, curso in localidades:
            cursor.execute(queries.UPSERT_LOCALIDADE, (campus, curso))
            id_map[(campus, curso)] = int(cursor.fetchone()[0])
    return id_map


def upsert_alunos(connection: Any, matriculas: Iterable[str]) -> dict[str, int]:
    id_map: dict[str, int] = {}
    with connection.cursor() as cursor:
        for matricula in matriculas:
            cursor.execute(queries.UPSERT_ALUNO, (matricula,))
            id_map[matricula] = int(cursor.fetchone()[0])
    return id_map


def upsert_professores(connection: Any, professores: Iterable[str]) -> dict[str, int]:
    id_map: dict[str, int] = {}
    with connection.cursor() as cursor:
        for professor in professores:
            cursor.execute(queries.UPSERT_PROFESSOR, (professor,))
            id_map[professor] = int(cursor.fetchone()[0])
    return id_map


def upsert_disciplinas(
    connection: Any, disciplinas: Iterable[tuple[str, str, int]]
) -> dict[tuple[str, str, int], int]:
    id_map: dict[tuple[str, str, int], int] = {}
    with connection.cursor() as cursor:
        for nome_disciplina, codigo_turma, id_professor in disciplinas:
            cursor.execute(
                queries.UPSERT_DISCIPLINA, (nome_disciplina, codigo_turma, id_professor)
            )
            id_map[(nome_disciplina, codigo_turma, id_professor)] = int(cursor.fetchone()[0])
    return id_map


def upsert_perguntas(
    connection: Any,
    perguntas_config: dict[str, dict[str, str]],
    question_codes: Iterable[str],
) -> dict[str, int]:
    id_map: dict[str, int] = {}
    with connection.cursor() as cursor:
        for codigo in sorted(set(question_codes)):
            payload = perguntas_config[codigo]
            dimensao = payload.get("dimensao", "NAO_INFORMADA")
            subdimensao = payload.get("subdimensao", "NAO_INFORMADA")
            publico_alvo = payload.get("publico_alvo", "DISCENTE")
            cursor.execute(
                queries.UPSERT_PERGUNTA, (codigo, dimensao, subdimensao, publico_alvo)
            )
            id_map[codigo] = int(cursor.fetchone()[0])
    return id_map


def build_context_with_ids(
    context_df: pd.DataFrame,
    id_localidade: dict[tuple[str, str], int],
    id_aluno: dict[str, int],
    id_professor: dict[str, int],
    id_disciplina: dict[tuple[str, str, int], int],
) -> pd.DataFrame:
    enriched = context_df.copy()
    enriched["id_localidade"] = enriched.apply(
        lambda row: id_localidade[(row["CAMPUS"], row["CURSO"])], axis=1
    )
    enriched["id_aluno"] = enriched["MATRICULA"].map(id_aluno)
    enriched["id_professor"] = enriched["PROFESSOR"].map(id_professor)
    enriched["id_disciplina"] = enriched.apply(
        lambda row: id_disciplina[(row["DISCIPLINA"], row["TURMA"], row["id_professor"])], axis=1
    )
    return enriched


def prepare_fact_frame(
    melted_df: pd.DataFrame,
    context_ids_df: pd.DataFrame,
    pergunta_ids: dict[str, int],
    id_periodo: int,
) -> pd.DataFrame:
    keys = ["MATRICULA", "CAMPUS", "CURSO", "DISCIPLINA", "PROFESSOR", "TURMA"]
    context_keys = keys + ["id_localidade", "id_aluno", "id_disciplina"]

    merged = melted_df.merge(
        context_ids_df[context_keys].drop_duplicates(),
        on=keys,
        how="left",
    )
    merged["id_pergunta"] = merged["codigo_planilha"].map(pergunta_ids)
    merged["id_periodo"] = id_periodo

    merged = merged.dropna(
        subset=["id_localidade", "id_aluno", "id_disciplina", "id_pergunta", "valor_resposta"]
    ).copy()

    merged["id_localidade"] = merged["id_localidade"].astype(int)
    merged["id_aluno"] = merged["id_aluno"].astype(int)
    merged["id_disciplina"] = merged["id_disciplina"].astype(int)
    merged["id_pergunta"] = merged["id_pergunta"].astype(int)
    merged["id_periodo"] = merged["id_periodo"].astype(int)

    return merged[
        [
            "id_periodo",
            "id_localidade",
            "id_aluno",
            "id_disciplina",
            "id_pergunta",
            "valor_resposta",
        ]
    ]


def bulk_insert_fact(connection: Any, fact_df: pd.DataFrame, page_size: int = 10_000) -> int:
    if fact_df.empty:
        return 0

    rows = [tuple(record) for record in fact_df.to_records(index=False)]
    with connection.cursor() as cursor:
        execute_values(
            cursor,
            queries.INSERT_FACT_DISCENTE,
            rows,
            page_size=page_size,
        )

    return len(rows)
