from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import pandas as pd

ROOT_DIR = Path(__file__).resolve().parent
if str(ROOT_DIR) not in sys.path:
    sys.path.append(str(ROOT_DIR))

from src.db.connection import get_connection
from src.etl.extractor import load_csv_with_schema
from src.etl.loader import (
    build_context_with_ids,
    bulk_insert_fact,
    fetch_existing_dimension_values,
    prepare_fact_frame,
    upsert_alunos,
    upsert_disciplinas,
    upsert_localidades,
    upsert_perguntas,
    upsert_periodo,
    upsert_professores,
)
from src.etl.transformer import (
    REQUIRED_CONTEXT_COLUMNS,
    filter_valid_rows,
    melt_responses,
    normalize_context_data,
)
from src.utils.logger import error, info, preview_list, section, success, warning
from src.utils.normalizer import build_normalized_mapping


CONFIG_DIR = ROOT_DIR / "config"
MAPPINGS_PATH = CONFIG_DIR / "mappings.json"
QUESTOES_PATH = CONFIG_DIR / "questoes_discente.json"


def load_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise FileNotFoundError(f"Arquivo de configuracao nao encontrado: {path}")
    with path.open("r", encoding="utf-8") as file:
        data = json.load(file)
    if not isinstance(data, dict):
        raise ValueError(f"Arquivo de configuracao invalido: {path}")
    return data


def run_inspection(
    valid_df: pd.DataFrame,
    ignored_columns: list[str],
    found_questions: list[str],
) -> None:
    connection = get_connection()
    try:
        existing = fetch_existing_dimension_values(connection)
    finally:
        connection.close()

    csv_campi = set(valid_df["CAMPUS"].dropna().unique())
    csv_cursos = set(valid_df["CURSO"].dropna().unique())
    csv_pairs = set(valid_df[["CAMPUS", "CURSO"]].drop_duplicates().itertuples(index=False, name=None))
    csv_disciplinas = set(valid_df["DISCIPLINA"].dropna().unique())
    csv_perguntas = set(found_questions)

    novos_campi = sorted(csv_campi - set(existing["campi"]))
    novos_cursos = sorted(csv_cursos - set(existing["cursos"]))
    novas_localidades = sorted(csv_pairs - set(existing["localidade_pairs"]))
    novas_disciplinas = sorted(csv_disciplinas - set(existing["disciplinas"]))
    novas_perguntas = sorted(csv_perguntas - set(existing["perguntas"]))

    section("Relatorio de Inspecao (sem escrita no banco)")
    info(f"Linhas validas no CSV: {len(valid_df):,}".replace(",", "."))
    info(f"Perguntas mapeadas identificadas no arquivo: {len(found_questions)}")
    info(f"Colunas ignoradas: {len(ignored_columns)}")
    if ignored_columns:
        preview_list("Amostra de colunas ignoradas", sorted(ignored_columns), limit=20)

    print()
    preview_list("Novos campi", novos_campi)
    preview_list("Novos cursos", novos_cursos)
    preview_list(
        "Novas combinacoes campus+curso (dim_localidade)",
        [f"{campus} | {curso}" for campus, curso in novas_localidades],
    )
    preview_list("Novas disciplinas", novas_disciplinas)
    preview_list("Novas perguntas", novas_perguntas)

    if any([novos_campi, novos_cursos, novas_localidades, novas_disciplinas, novas_perguntas]):
        warning(
            "Foram detectados novos valores para dimensoes. "
            "Revise com atencao para evitar erros de digitacao."
        )
    else:
        success("Nenhum valor novo de dimensao foi detectado.")


def run_load(
    valid_df: pd.DataFrame,
    periodo: str,
    questoes_config: dict[str, dict[str, str]],
    found_questions: list[str],
) -> None:
    context_df = valid_df[REQUIRED_CONTEXT_COLUMNS].drop_duplicates().copy()
    melted_df = melt_responses(valid_df, found_questions)

    connection = get_connection()
    try:
        id_periodo = upsert_periodo(connection, periodo)

        localidades = sorted(
            set(context_df[["CAMPUS", "CURSO"]].itertuples(index=False, name=None))
        )
        id_localidade = upsert_localidades(connection, localidades)

        matriculas = sorted(set(context_df["MATRICULA"]))
        id_aluno = upsert_alunos(connection, matriculas)

        professores = sorted(set(context_df["PROFESSOR"]))
        id_professor = upsert_professores(connection, professores)

        disciplinas_set: set[tuple[str, str, int]] = set()
        for row in context_df.itertuples(index=False):
            professor_id = id_professor[row.PROFESSOR]
            disciplinas_set.add((row.DISCIPLINA, row.TURMA, professor_id))
        id_disciplina = upsert_disciplinas(connection, sorted(disciplinas_set))

        id_pergunta = upsert_perguntas(connection, questoes_config, found_questions)

        context_with_ids = build_context_with_ids(
            context_df=context_df,
            id_localidade=id_localidade,
            id_aluno=id_aluno,
            id_professor=id_professor,
            id_disciplina=id_disciplina,
        )
        fact_df = prepare_fact_frame(
            melted_df=melted_df,
            context_ids_df=context_with_ids,
            pergunta_ids=id_pergunta,
            id_periodo=id_periodo,
        )
        inserted_rows = bulk_insert_fact(connection, fact_df)
        connection.commit()

        section("Resumo da Carga")
        success(f"Periodo carregado (id_periodo): {id_periodo}")
        info(f"Linhas de contexto validas: {len(valid_df):,}".replace(",", "."))
        info(f"Linhas apos despivotamento com resposta: {len(melted_df):,}".replace(",", "."))
        info(f"Registros enviados para fato: {inserted_rows:,}".replace(",", "."))
        success("Carga finalizada com sucesso.")
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "ETL de respostas discentes para Star Schema desnormalizado "
            "em PostgreSQL (AVALIA)."
        )
    )
    parser.add_argument("--arquivo", required=True, help="Caminho para o CSV de respostas.")
    parser.add_argument("--periodo", required=True, help="Periodo no formato AAAA-S (ex: 2024-2).")
    parser.add_argument(
        "--inspecionar",
        action="store_true",
        help="Executa apenas profiling e comparacao com o banco, sem gravar dados.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()

    try:
        raw_mapping = load_json(MAPPINGS_PATH)
        questoes_config = load_json(QUESTOES_PATH)
        normalized_mapping = build_normalized_mapping(raw_mapping)
        question_codes = sorted(code.upper() for code in questoes_config.keys())

        section("Extracao")
        info(f"Lendo CSV: {args.arquivo}")
        df, ignored_columns, found_questions = load_csv_with_schema(
            file_path=args.arquivo,
            question_codes=question_codes,
        )
        info(f"Linhas brutas lidas: {len(df):,}".replace(",", "."))
        info(f"Perguntas encontradas no CSV: {len(found_questions)}")

        section("Transformacao")
        transformed_df = normalize_context_data(df, normalized_mapping)
        valid_df = filter_valid_rows(transformed_df)
        discarded_rows = len(transformed_df) - len(valid_df)
        if discarded_rows > 0:
            warning(f"Linhas descartadas por contexto incompleto: {discarded_rows:,}".replace(",", "."))
        if valid_df.empty:
            warning("Nenhuma linha valida apos limpeza. Encerrando.")
            return 0

        if args.inspecionar:
            run_inspection(valid_df, ignored_columns, found_questions)
        else:
            section("Carga")
            run_load(
                valid_df=valid_df,
                periodo=args.periodo,
                questoes_config=questoes_config,
                found_questions=found_questions,
            )

        return 0
    except Exception as exc:
        error(str(exc))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
