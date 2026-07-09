from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
QUESTIONS_SUBJECTS_DIR = DATA_DIR / "questions_subjects"

DEFAULT_YEAR = 2023
CSV_SEPARATOR = ";"

UFPA_CODE = 569
PRESENT_STUDENT_CODE = 555
PUBLIC_ADMIN_CATEGORY = 1
FEDERAL_ORG_CATEGORY = 10028

TEXT_DTYPES = {
    "DS_VT_ACE_OFG": str,
    "DS_VT_ACE_OCE": str,
    "DS_VT_ESC_OCE": str,
    "DS_VT_ESC_OFG": str,
}


@dataclass(frozen=True)
class DataFiles:
    ce_txt: str = "enade_{year}_ce.txt"
    qe_txt: str = "enade_{year}_qe.txt"
    base_db: str = "base_db.csv"
    cpc: str = "CPC_{year}.csv"
    hei: str = "hei.csv"


FILES = DataFiles()

COURSE_NAME_SUBJECT_KEYS = {
    "AGRONOMIA": "AGR",
    "ARQUITETURA E URBANISMO": "ARQ",
    "BIOMEDICINA": "BIO",
    "ENFERMAGEM": "ENF",
    "ENGENHARIA AMBIENTAL": "ENG_AMB",
    "ENGENHARIA CIVIL": "ENG_CIV",
    "ENGENHARIA DE ALIMENTOS": "ENG_ALI",
    "ENGENHARIA DE COMPUTACAO": "ENG_COM",
    "ENGENHARIA ELETRICA": "ENG_ELE",
    "ENGENHARIA FLORESTAL": "ENG_FLO",
    "ENGENHARIA MECANICA": "ENG_MEC",
    "ENGENHARIA QUIMICA": "ENG_QUI",
    "FARMACIA": "FAR",
    "FISIOTERAPIA": "FIS",
    "MEDICINA": "MED",
    "MEDICINA VETERINARIA": "MED_VET",
    "NUTRICAO": "NUT",
    "ODONTOLOGIA": "ODO",
}

CE_REDUCED_COLUMNS = [
    "NU_ANO",
    "CO_IES",
    "CO_GRUPO",
    "CO_CURSO",
    "NOME_CURSO",
    "NOME_MUNIC_CURSO",
    "CO_CATEGAD",
    "CO_ORGACAD",
    "DS_VT_ACE_OCE",
    "DS_VT_ACE_OFG",
    "DS_VT_ESC_OCE",
    "NT_CE",
    "NT_GER",
    "NT_OBJ_CE",
    "TP_PRES",
    "TP_PR_GER",
]

QE_DIMENSIONS = {
    "organizacao_didatico_pedagogica": [
        "QE_I27", "QE_I28", "QE_I29", "QE_I30", "QE_I31", "QE_I32", "QE_I33",
        "QE_I34", "QE_I35", "QE_I36", "QE_I37", "QE_I38", "QE_I39", "QE_I40",
        "QE_I42", "QE_I47", "QE_I48", "QE_I49", "QE_I51", "QE_I55", "QE_I57",
        "QE_I66",
    ],
    "infraestrutura": [
        "QE_I50", "QE_I54", "QE_I56", "QE_I58", "QE_I59", "QE_I60", "QE_I61",
        "QE_I62", "QE_I63", "QE_I64", "QE_I65", "QE_I67", "QE_I68",
    ],
    "ampliacao_da_formacao": ["QE_I43", "QE_I44", "QE_I45", "QE_I46", "QE_I52", "QE_I53"],
}


def ensure_data_dirs() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    QUESTIONS_SUBJECTS_DIR.mkdir(parents=True, exist_ok=True)


def path_for(template: str, year: int, data_dir: Path = DATA_DIR) -> Path:
    return data_dir / template.format(year=year)
