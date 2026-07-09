from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.append(str(PROJECT_ROOT))

from scripts.config import (
    CE_REDUCED_COLUMNS,
    COURSE_NAME_SUBJECT_KEYS,
    CSV_SEPARATOR,
    DATA_DIR,
    DEFAULT_YEAR,
    FEDERAL_ORG_CATEGORY,
    FILES,
    PRESENT_STUDENT_CODE,
    PUBLIC_ADMIN_CATEGORY,
    QE_DIMENSIONS,
    QUESTIONS_SUBJECTS_DIR,
    TEXT_DTYPES,
    UFPA_CODE,
    ensure_data_dirs,
    path_for,
)
from src.utils.logger import error, info, section, success, warning
from src.utils.normalizer import normalize_text, parse_bool, sanitize_dataframe


SUBJECT_COLUMNS = ["FIRST_SUBJECT", "SECOND_SUBJECT", "THIRD_SUBJECT"]

SCHEMA_SQL = """
CREATE SCHEMA IF NOT EXISTS microdados;

CREATE TABLE IF NOT EXISTS microdados.etl_carga (
    carga_id BIGSERIAL PRIMARY KEY,
    ano SMALLINT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('PENDENTE', 'SUCESSO', 'ERRO')),
    iniciado_em TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    finalizado_em TIMESTAMPTZ,
    mensagem_erro TEXT
);

CREATE TABLE IF NOT EXISTS microdados.dim_curso_ufpa (
    ano SMALLINT NOT NULL,
    co_curso INTEGER NOT NULL,
    co_grupo INTEGER NOT NULL,
    nome_curso TEXT NOT NULL,
    municipio TEXT NOT NULL,
    temas_arquivo TEXT,
    participantes_ufpa INTEGER NOT NULL CHECK (participantes_ufpa >= 0),
    PRIMARY KEY (ano, co_curso)
);

CREATE INDEX IF NOT EXISTS idx_microdados_curso_filtros
    ON microdados.dim_curso_ufpa (ano, municipio, nome_curso);

CREATE TABLE IF NOT EXISTS microdados.dim_tema_ce (
    ano SMALLINT NOT NULL,
    temas_arquivo TEXT NOT NULL,
    tema TEXT NOT NULL,
    questoes SMALLINT NOT NULL CHECK (questoes > 0),
    ativo BOOLEAN NOT NULL DEFAULT TRUE,
    PRIMARY KEY (ano, temas_arquivo, tema)
);

CREATE TABLE IF NOT EXISTS microdados.fato_ce_comparativo (
    ano SMALLINT NOT NULL,
    co_curso INTEGER NOT NULL,
    co_grupo INTEGER NOT NULL,
    tema TEXT NOT NULL,
    participantes_ufpa INTEGER NOT NULL CHECK (participantes_ufpa >= 0),
    participantes_brasil INTEGER NOT NULL CHECK (participantes_brasil >= 0),
    nota_ufpa_percentual NUMERIC(5,2) NOT NULL CHECK (nota_ufpa_percentual >= 0),
    nota_brasil_percentual NUMERIC(5,2) NOT NULL CHECK (nota_brasil_percentual >= 0),
    razao_ufpa_brasil NUMERIC(8,4) NOT NULL CHECK (razao_ufpa_brasil >= 0),
    PRIMARY KEY (ano, co_curso, tema),
    FOREIGN KEY (ano, co_curso)
        REFERENCES microdados.dim_curso_ufpa (ano, co_curso)
        ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_microdados_ce_comparativo_grupo
    ON microdados.fato_ce_comparativo (ano, co_grupo, tema);

CREATE TABLE IF NOT EXISTS microdados.fato_ce_ranking_top1 (
    ano SMALLINT NOT NULL,
    co_curso_ufpa INTEGER NOT NULL,
    co_grupo INTEGER NOT NULL,
    tema TEXT NOT NULL,
    recorte TEXT NOT NULL CHECK (recorte IN ('GERAL', 'FEDERAL_PUBLICO')),
    co_curso_top1 INTEGER NOT NULL,
    co_ies_top1 INTEGER NOT NULL,
    nome_ies_top1 TEXT NOT NULL,
    participantes_top1 INTEGER NOT NULL CHECK (participantes_top1 >= 0),
    nota_top1_percentual NUMERIC(5,2) NOT NULL CHECK (nota_top1_percentual >= 0),
    nota_ufpa_percentual NUMERIC(5,2) NOT NULL CHECK (nota_ufpa_percentual >= 0),
    PRIMARY KEY (ano, co_curso_ufpa, tema, recorte),
    FOREIGN KEY (ano, co_curso_ufpa)
        REFERENCES microdados.dim_curso_ufpa (ano, co_curso)
        ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_microdados_ce_ranking_recorte
    ON microdados.fato_ce_ranking_top1 (ano, recorte, co_grupo);

CREATE TABLE IF NOT EXISTS microdados.fato_qe_resumo (
    ano SMALLINT NOT NULL,
    co_curso INTEGER NOT NULL,
    dimensao TEXT NOT NULL,
    questao TEXT NOT NULL,
    ordem SMALLINT NOT NULL CHECK (ordem > 0),
    media_1_6 NUMERIC(4,2),
    respostas_1_2 INTEGER NOT NULL CHECK (respostas_1_2 >= 0),
    respostas_3_4 INTEGER NOT NULL CHECK (respostas_3_4 >= 0),
    respostas_5_6 INTEGER NOT NULL CHECK (respostas_5_6 >= 0),
    respostas_7_8 INTEGER NOT NULL CHECK (respostas_7_8 >= 0),
    total_respostas INTEGER NOT NULL CHECK (total_respostas >= 0),
    PRIMARY KEY (ano, co_curso, questao),
    FOREIGN KEY (ano, co_curso)
        REFERENCES microdados.dim_curso_ufpa (ano, co_curso)
        ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_microdados_qe_dimensao
    ON microdados.fato_qe_resumo (ano, co_curso, dimensao, ordem);
"""


@dataclass
class PreparedData:
    courses: pd.DataFrame
    themes: pd.DataFrame
    ce_comparison: pd.DataFrame
    ce_ranking: pd.DataFrame
    qe_summary: pd.DataFrame


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Carrega agregados dos microdados Enade no PostgreSQL.")
    parser.add_argument("--year", type=int, default=DEFAULT_YEAR)
    parser.add_argument("--data-dir", type=Path, default=DATA_DIR)
    parser.add_argument("--skip-schema", action="store_true", help="Nao cria/atualiza o schema antes da carga.")
    return parser.parse_args()


def read_delimited(path: Path, sep: str = CSV_SEPARATOR, **kwargs: Any) -> pd.DataFrame:
    if not path.exists():
        raise FileNotFoundError(f"Arquivo obrigatorio nao encontrado: {path}")

    encodings = ("utf-8-sig", "utf-8", "latin1", "cp1252")
    last_error: Exception | None = None
    for encoding in encodings:
        try:
            return sanitize_dataframe(
                pd.read_csv(path, sep=sep, encoding=encoding, low_memory=False, **kwargs)
            )
        except UnicodeDecodeError as exc:
            last_error = exc
    if last_error:
        raise last_error
    raise RuntimeError(f"Nao foi possivel ler {path}.")


def to_int_columns(df: pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    result = df.copy()
    for column in columns:
        if column in result.columns:
            result[column] = pd.to_numeric(result[column], errors="coerce").astype("Int64")
    return result


def normalize_course_name(value: object) -> str:
    text = normalize_text(value).replace(" I", "").strip()
    return " ".join(text.split())


def subject_key_for_course(course_name: object) -> str:
    return COURSE_NAME_SUBJECT_KEYS.get(normalize_course_name(course_name), "")


def filter_present_students(df: pd.DataFrame, group_codes: pd.Series) -> pd.DataFrame:
    filtered = df[df["CO_GRUPO"].isin(group_codes)].copy()
    return filtered[
        (filtered["TP_PRES"] == PRESENT_STUDENT_CODE)
        & (filtered["TP_PR_GER"] == PRESENT_STUDENT_CODE)
        & (filtered["DS_VT_ESC_OCE"].notna())
        & (filtered["DS_VT_ESC_OCE"].astype(str).str.len() > 0)
    ].copy()


def reduce_ce_columns(df: pd.DataFrame) -> pd.DataFrame:
    return df[[column for column in CE_REDUCED_COLUMNS if column in df.columns]].copy()


def build_course_catalog(ufpa_data: pd.DataFrame) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for course_code in sorted(ufpa_data["CO_CURSO"].dropna().unique()):
        course_rows = ufpa_data[ufpa_data["CO_CURSO"] == course_code]
        if course_rows.empty:
            continue
        first = course_rows.iloc[0]
        rows.append(
            {
                "co_curso": int(course_code),
                "co_grupo": int(first["CO_GRUPO"]),
                "nome_curso": first.get("NOME_CURSO", ""),
                "municipio": first.get("NOME_MUNIC_CURSO", ""),
                "temas_arquivo": subject_key_for_course(first.get("NOME_CURSO", "")),
                "participantes_ufpa": int(course_rows.shape[0]),
            }
        )
    return pd.DataFrame(rows)


def read_hei_names(data_dir: Path) -> dict[int, str]:
    path = data_dir / FILES.hei
    if not path.exists():
        warning(f"Arquivo HEI ausente; nomes de IES serao genericos: {path}")
        return {}

    hei = read_delimited(path, sep=",", header=None)
    if hei.shape[1] < 2:
        return {}

    first_col, second_col = hei.columns[:2]
    names: dict[int, str] = {}
    for _, row in hei.iterrows():
        raw_code = str(row[first_col]).strip()
        if raw_code.isdigit():
            names[int(raw_code)] = str(row[second_col])
    return names


def read_questions(subject_key: str, data_dir: Path) -> pd.DataFrame | None:
    path = data_dir / "questions_subjects" / f"{subject_key}_questions_subjects.csv"
    if not path.exists():
        warning(f"Arquivo de temas ausente: {path}")
        return None
    return read_delimited(path)


def invalid_subjects(questions: pd.DataFrame) -> set[str]:
    if "VALIDITY" not in questions.columns:
        return set()
    validity = questions.assign(_VALID=questions["VALIDITY"].map(parse_bool))
    grouped = validity.groupby("FIRST_SUBJECT")["_VALID"].any()
    return set(grouped[~grouped].index.tolist())


def subjects_per_question(questions: pd.DataFrame) -> pd.Series:
    return questions[SUBJECT_COLUMNS].stack().value_counts().sort_index().astype(int)


def active_subjects(questions: pd.DataFrame) -> list[str]:
    subjects = pd.unique(questions[SUBJECT_COLUMNS].values.ravel("K"))
    subjects = pd.Series(subjects).dropna()
    invalid = invalid_subjects(questions)
    return sorted([subject for subject in subjects.unique() if subject and subject not in invalid])


def score_per_subject(questions: pd.DataFrame, data: pd.DataFrame) -> pd.DataFrame:
    subjects = active_subjects(questions)
    scores = pd.DataFrame({"tema": subjects, "acertos": 0})
    if not subjects:
        return pd.DataFrame(columns=["tema", "participantes", "nota_percentual"])

    marked_keys = data["DS_VT_ACE_OCE"].fillna("").astype(str)
    for index, row in questions.iterrows():
        if marked_keys.empty or marked_keys.str.len().max() <= index:
            continue
        subjects_to_update = [subject for subject in row[SUBJECT_COLUMNS].dropna().tolist() if subject in subjects]
        if not subjects_to_update:
            continue
        hits = marked_keys[marked_keys.str[index] == "1"].shape[0]
        scores.loc[scores["tema"].isin(subjects_to_update), "acertos"] += hits

    participants = int(data.shape[0])
    per_question = subjects_per_question(questions).reindex(subjects).replace(0, np.nan)
    if participants > 0:
        scores["nota_percentual"] = (
            scores["acertos"].to_numpy() * 100 / (per_question.to_numpy() * participants)
        ).round(2)
    else:
        scores["nota_percentual"] = 0
    scores["participantes"] = participants
    return scores[["tema", "participantes", "nota_percentual"]]


def score_per_subject_by_course(questions: pd.DataFrame, data: pd.DataFrame) -> pd.DataFrame:
    subjects = active_subjects(questions)
    participants = data.groupby("CO_CURSO").size()
    if participants.empty or not subjects:
        return pd.DataFrame(columns=["CO_CURSO", "tema", "participantes", "nota_percentual"])

    hits = pd.DataFrame(0, index=participants.index, columns=subjects, dtype="int64")
    marked_keys = data["DS_VT_ACE_OCE"].fillna("").astype(str)
    max_len = marked_keys.str.len().max() if not marked_keys.empty else 0

    for index, row in questions.iterrows():
        if max_len <= index:
            continue
        subjects_to_update = [subject for subject in row[SUBJECT_COLUMNS].dropna().tolist() if subject in subjects]
        if not subjects_to_update:
            continue
        hit_counts = data.loc[marked_keys.str[index] == "1"].groupby("CO_CURSO").size()
        for subject in subjects_to_update:
            hits.loc[hit_counts.index, subject] += hit_counts

    per_question = subjects_per_question(questions).reindex(subjects).replace(0, np.nan)
    notes = hits.div(participants, axis=0).div(per_question, axis=1).mul(100).round(2)
    long = notes.reset_index().melt(id_vars=["CO_CURSO"], var_name="tema", value_name="nota_percentual")
    long["participantes"] = long["CO_CURSO"].map(participants).astype(int)
    return long[["CO_CURSO", "tema", "participantes", "nota_percentual"]]


def build_ce_outputs(
    year: int,
    data_dir: Path,
    enade: pd.DataFrame,
    courses: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    hei_names = read_hei_names(data_dir)
    comparison_rows: list[dict[str, Any]] = []
    ranking_rows: list[dict[str, Any]] = []
    theme_rows: list[dict[str, Any]] = []

    for _, course in courses.iterrows():
        course_code = int(course["co_curso"])
        group_code = int(course["co_grupo"])
        subject_key = str(course["temas_arquivo"])
        if not subject_key:
            warning(f"Curso sem mapeamento de temas: {course.get('nome_curso')} ({course_code})")
            continue

        questions = read_questions(subject_key, data_dir)
        if questions is None:
            continue

        for theme, count in subjects_per_question(questions).items():
            if theme not in invalid_subjects(questions):
                theme_rows.append(
                    {
                        "ano": year,
                        "temas_arquivo": subject_key,
                        "tema": theme,
                        "questoes": int(count),
                    }
                )

        national = enade[enade["CO_GRUPO"] == group_code]
        ufpa = national[national["CO_CURSO"] == course_code]
        ufpa_scores = score_per_subject(questions, ufpa).rename(
            columns={"participantes": "participantes_ufpa", "nota_percentual": "nota_ufpa_percentual"}
        )
        national_scores = score_per_subject(questions, national).rename(
            columns={"participantes": "participantes_brasil", "nota_percentual": "nota_brasil_percentual"}
        )
        comparison = ufpa_scores.merge(national_scores, on="tema", how="outer")
        comparison["razao_ufpa_brasil"] = np.where(
            comparison["nota_brasil_percentual"].fillna(0) != 0,
            (comparison["nota_ufpa_percentual"] / comparison["nota_brasil_percentual"]).round(4),
            0,
        )

        for row in comparison.fillna(0).to_dict("records"):
            comparison_rows.append(
                {
                    "ano": year,
                    "co_curso": course_code,
                    "co_grupo": group_code,
                    **row,
                }
            )

        course_scores = score_per_subject_by_course(questions, national)
        ufpa_by_theme = ufpa_scores.set_index("tema")["nota_ufpa_percentual"]
        course_to_ies = national.groupby("CO_CURSO")["CO_IES"].first()
        recortes = {
            "GERAL": national["CO_CURSO"].dropna().unique(),
            "FEDERAL_PUBLICO": national[
                (national["CO_CATEGAD"] == PUBLIC_ADMIN_CATEGORY)
                & (national["CO_ORGACAD"] == FEDERAL_ORG_CATEGORY)
            ]["CO_CURSO"].dropna().unique(),
        }

        for recorte, course_codes in recortes.items():
            scoped = course_scores[course_scores["CO_CURSO"].isin(course_codes)].copy()
            if scoped.empty:
                continue
            idx = scoped.groupby("tema")["nota_percentual"].idxmax()
            for _, top in scoped.loc[idx].iterrows():
                best_course = int(top["CO_CURSO"])
                best_ies = int(course_to_ies.get(best_course, 0))
                theme = top["tema"]
                ranking_rows.append(
                    {
                        "ano": year,
                        "co_curso_ufpa": course_code,
                        "co_grupo": group_code,
                        "tema": theme,
                        "recorte": recorte,
                        "co_curso_top1": best_course,
                        "co_ies_top1": best_ies,
                        "nome_ies_top1": hei_names.get(best_ies, f"IES COD: {best_ies}"),
                        "participantes_top1": int(top["participantes"]),
                        "nota_top1_percentual": round(float(top["nota_percentual"]), 2),
                        "nota_ufpa_percentual": round(float(ufpa_by_theme.get(theme, 0)), 2),
                    }
                )

    return pd.DataFrame(theme_rows).drop_duplicates(), pd.DataFrame(comparison_rows), pd.DataFrame(ranking_rows)


def build_qe_summary(year: int, qe: pd.DataFrame, courses: pd.DataFrame) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for _, course in courses.iterrows():
        course_code = int(course["co_curso"])
        course_df = qe[qe["CO_CURSO"] == course_code]
        for dimension, questions in QE_DIMENSIONS.items():
            for order, question in enumerate(questions, start=1):
                if question not in course_df.columns:
                    continue
                answers = pd.to_numeric(course_df[question], errors="coerce")
                valid_average = answers[answers.isin([1, 2, 3, 4, 5, 6])].mean()
                rows.append(
                    {
                        "ano": year,
                        "co_curso": course_code,
                        "dimensao": dimension,
                        "questao": question,
                        "ordem": order,
                        "media_1_6": round(float(valid_average), 2) if pd.notna(valid_average) else None,
                        "respostas_1_2": int(answers.isin([1, 2]).sum()),
                        "respostas_3_4": int(answers.isin([3, 4]).sum()),
                        "respostas_5_6": int(answers.isin([5, 6]).sum()),
                        "respostas_7_8": int(answers.isin([7, 8]).sum()),
                        "total_respostas": int(answers.notna().sum()),
                    }
                )
    return pd.DataFrame(rows)


def prepare_data(year: int, data_dir: Path) -> PreparedData:
    ce_path = path_for(FILES.ce_txt, year, data_dir)
    qe_path = path_for(FILES.qe_txt, year, data_dir)
    base_path = data_dir / FILES.base_db
    cpc_path = path_for(FILES.cpc, year, data_dir)

    section("Leitura e sanitizacao")
    ce = read_delimited(ce_path, decimal=",", dtype=TEXT_DTYPES)
    qe = read_delimited(qe_path, decimal=",")
    base = read_delimited(base_path)
    cpc = read_delimited(cpc_path)

    ce = to_int_columns(ce, ["CO_CURSO", "TP_PRES", "TP_PR_GER"])
    qe = to_int_columns(qe, ["CO_CURSO"])
    base = to_int_columns(base, ["CO_CURSO", "CO_IES", "CO_GRUPO"])
    cpc = to_int_columns(cpc, ["CO_CURSO", "CO_CATEGAD", "CO_ORGACAD"])

    section("Recorte UFPA/Brasil")
    ce = ce.merge(
        base[["CO_CURSO", "CO_IES", "CO_GRUPO", "NOME_CURSO", "NOME_MUNIC_CURSO"]],
        on="CO_CURSO",
        how="left",
    )
    ce = ce.merge(cpc[["CO_CURSO", "CO_CATEGAD", "CO_ORGACAD"]], on="CO_CURSO", how="left")
    ce = to_int_columns(ce, ["CO_IES", "CO_GRUPO", "CO_CATEGAD", "CO_ORGACAD"])

    ufpa_raw = ce[ce["CO_IES"] == UFPA_CODE].copy()
    group_codes = ufpa_raw["CO_GRUPO"].dropna().unique()
    enade = reduce_ce_columns(filter_present_students(ce, pd.Series(group_codes)))
    ufpa = enade[enade["CO_IES"] == UFPA_CODE].copy()
    courses = build_course_catalog(ufpa)

    if courses.empty:
        raise RuntimeError("Nenhum curso UFPA elegivel foi encontrado.")

    qe = qe[qe["CO_CURSO"].isin(courses["co_curso"].tolist())].copy()

    section("Agregacoes compactas")
    themes, ce_comparison, ce_ranking = build_ce_outputs(year, data_dir, enade, courses)
    qe_summary = build_qe_summary(year, qe, courses)
    return PreparedData(courses, themes, ce_comparison, ce_ranking, qe_summary)


def execute_schema(cursor: Any) -> None:
    cursor.execute(SCHEMA_SQL)


def start_load(cursor: Any, year: int) -> int:
    cursor.execute(
        "INSERT INTO microdados.etl_carga (ano, status) VALUES (%s, 'PENDENTE') RETURNING carga_id;",
        (year,),
    )
    return int(cursor.fetchone()[0])


def finish_load(cursor: Any, carga_id: int, status: str, message: str | None = None) -> None:
    cursor.execute(
        """
        UPDATE microdados.etl_carga
        SET status = %s, finalizado_em = NOW(), mensagem_erro = %s
        WHERE carga_id = %s;
        """,
        (status, message, carga_id),
    )


def replace_year(cursor: Any, year: int) -> None:
    cursor.execute("DELETE FROM microdados.fato_qe_resumo WHERE ano = %s;", (year,))
    cursor.execute("DELETE FROM microdados.fato_ce_ranking_top1 WHERE ano = %s;", (year,))
    cursor.execute("DELETE FROM microdados.fato_ce_comparativo WHERE ano = %s;", (year,))
    cursor.execute("DELETE FROM microdados.dim_tema_ce WHERE ano = %s;", (year,))
    cursor.execute("DELETE FROM microdados.dim_curso_ufpa WHERE ano = %s;", (year,))


def insert_values(cursor: Any, sql: str, rows: list[tuple[Any, ...]]) -> None:
    if rows:
        from psycopg2.extras import execute_values

        execute_values(cursor, sql, rows, page_size=10_000)


def load_prepared_data(connection: Any, year: int, data: PreparedData, create_schema: bool) -> int:
    with connection.cursor() as cursor:
        if create_schema:
            execute_schema(cursor)
        carga_id = start_load(cursor, year)
    connection.commit()

    try:
        with connection.cursor() as cursor:
            replace_year(cursor, year)

            insert_values(
                cursor,
                """
                INSERT INTO microdados.dim_curso_ufpa (
                    ano, co_curso, co_grupo, nome_curso, municipio, temas_arquivo, participantes_ufpa
                ) VALUES %s
                ON CONFLICT (ano, co_curso) DO UPDATE SET
                    co_grupo = EXCLUDED.co_grupo,
                    nome_curso = EXCLUDED.nome_curso,
                    municipio = EXCLUDED.municipio,
                    temas_arquivo = EXCLUDED.temas_arquivo,
                    participantes_ufpa = EXCLUDED.participantes_ufpa;
                """,
                [
                    (
                        year,
                        int(row.co_curso),
                        int(row.co_grupo),
                        str(row.nome_curso),
                        str(row.municipio),
                        str(row.temas_arquivo) if row.temas_arquivo else None,
                        int(row.participantes_ufpa),
                    )
                    for row in data.courses.itertuples(index=False)
                ],
            )

            insert_values(
                cursor,
                """
                INSERT INTO microdados.dim_tema_ce (ano, temas_arquivo, tema, questoes)
                VALUES %s
                ON CONFLICT (ano, temas_arquivo, tema) DO UPDATE SET
                    questoes = EXCLUDED.questoes,
                    ativo = TRUE;
                """,
                [
                    (int(row.ano), str(row.temas_arquivo), str(row.tema), int(row.questoes))
                    for row in data.themes.itertuples(index=False)
                ],
            )

            insert_values(
                cursor,
                """
                INSERT INTO microdados.fato_ce_comparativo (
                    ano, co_curso, co_grupo, tema, participantes_ufpa, participantes_brasil,
                    nota_ufpa_percentual, nota_brasil_percentual, razao_ufpa_brasil
                ) VALUES %s
                ON CONFLICT (ano, co_curso, tema) DO UPDATE SET
                    co_grupo = EXCLUDED.co_grupo,
                    participantes_ufpa = EXCLUDED.participantes_ufpa,
                    participantes_brasil = EXCLUDED.participantes_brasil,
                    nota_ufpa_percentual = EXCLUDED.nota_ufpa_percentual,
                    nota_brasil_percentual = EXCLUDED.nota_brasil_percentual,
                    razao_ufpa_brasil = EXCLUDED.razao_ufpa_brasil;
                """,
                [
                    (
                        int(row.ano),
                        int(row.co_curso),
                        int(row.co_grupo),
                        str(row.tema),
                        int(row.participantes_ufpa),
                        int(row.participantes_brasil),
                        float(row.nota_ufpa_percentual),
                        float(row.nota_brasil_percentual),
                        float(row.razao_ufpa_brasil),
                    )
                    for row in data.ce_comparison.itertuples(index=False)
                ],
            )

            insert_values(
                cursor,
                """
                INSERT INTO microdados.fato_ce_ranking_top1 (
                    ano, co_curso_ufpa, co_grupo, tema, recorte, co_curso_top1, co_ies_top1,
                    nome_ies_top1, participantes_top1, nota_top1_percentual, nota_ufpa_percentual
                ) VALUES %s
                ON CONFLICT (ano, co_curso_ufpa, tema, recorte) DO UPDATE SET
                    co_grupo = EXCLUDED.co_grupo,
                    co_curso_top1 = EXCLUDED.co_curso_top1,
                    co_ies_top1 = EXCLUDED.co_ies_top1,
                    nome_ies_top1 = EXCLUDED.nome_ies_top1,
                    participantes_top1 = EXCLUDED.participantes_top1,
                    nota_top1_percentual = EXCLUDED.nota_top1_percentual,
                    nota_ufpa_percentual = EXCLUDED.nota_ufpa_percentual;
                """,
                [
                    (
                        int(row.ano),
                        int(row.co_curso_ufpa),
                        int(row.co_grupo),
                        str(row.tema),
                        str(row.recorte),
                        int(row.co_curso_top1),
                        int(row.co_ies_top1),
                        str(row.nome_ies_top1),
                        int(row.participantes_top1),
                        float(row.nota_top1_percentual),
                        float(row.nota_ufpa_percentual),
                    )
                    for row in data.ce_ranking.itertuples(index=False)
                ],
            )

            insert_values(
                cursor,
                """
                INSERT INTO microdados.fato_qe_resumo (
                    ano, co_curso, dimensao, questao, ordem, media_1_6, respostas_1_2,
                    respostas_3_4, respostas_5_6, respostas_7_8, total_respostas
                ) VALUES %s
                ON CONFLICT (ano, co_curso, questao) DO UPDATE SET
                    dimensao = EXCLUDED.dimensao,
                    ordem = EXCLUDED.ordem,
                    media_1_6 = EXCLUDED.media_1_6,
                    respostas_1_2 = EXCLUDED.respostas_1_2,
                    respostas_3_4 = EXCLUDED.respostas_3_4,
                    respostas_5_6 = EXCLUDED.respostas_5_6,
                    respostas_7_8 = EXCLUDED.respostas_7_8,
                    total_respostas = EXCLUDED.total_respostas;
                """,
                [
                    (
                        int(row.ano),
                        int(row.co_curso),
                        str(row.dimensao),
                        str(row.questao),
                        int(row.ordem),
                        None if pd.isna(row.media_1_6) else float(row.media_1_6),
                        int(row.respostas_1_2),
                        int(row.respostas_3_4),
                        int(row.respostas_5_6),
                        int(row.respostas_7_8),
                        int(row.total_respostas),
                    )
                    for row in data.qe_summary.itertuples(index=False)
                ],
            )

            finish_load(cursor, carga_id, "SUCESSO")
        connection.commit()
        return carga_id
    except Exception as exc:
        connection.rollback()
        with connection.cursor() as cursor:
            finish_load(cursor, carga_id, "ERRO", str(exc)[:5000])
        connection.commit()
        raise


def print_summary(data: PreparedData, carga_id: int) -> None:
    section(f"Resumo da carga {carga_id}")
    info(f"Cursos UFPA: {len(data.courses)}")
    info(f"Temas CE: {len(data.themes)}")
    info(f"Comparativos CE: {len(data.ce_comparison)}")
    info(f"Rankings CE: {len(data.ce_ranking)}")
    info(f"Resumos QE: {len(data.qe_summary)}")


def main() -> int:
    args = parse_args()
    try:
        ensure_data_dirs()
        data_dir = args.data_dir.resolve()
        data = prepare_data(args.year, data_dir)

        section("Carga no PostgreSQL")
        from src.db.connection import get_connection

        connection = get_connection()
        try:
            carga_id = load_prepared_data(connection, args.year, data, create_schema=not args.skip_schema)
        finally:
            connection.close()

        print_summary(data, carga_id)
        success("ETL dos microdados concluido.")
        return 0
    except Exception as exc:
        error(str(exc))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
