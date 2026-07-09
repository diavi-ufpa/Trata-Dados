# ETL Microdados Enade

Este diretorio carrega no PostgreSQL os dados que alimentam a feature de
Microdados no site da Diavi.

A regra central e economizar banco: o ETL nao grava os TXT brutos nem CSVs
intermediarios. Ele le os arquivos de entrada, sanitiza em memoria, gera
agregados e salva apenas tabelas pequenas no schema `microdados`.

## Script principal

- Arquivo: `scripts/etl_load_db.py`
- Variavel de conexao: `MICRODADOS_DATABASE_URL`
- Schema criado/atualizado automaticamente: `microdados`

## Entradas esperadas

Em `data/`:

- `enade_2023_ce.txt`: arq3 do Enade, Componente Especifico.
- `enade_2023_qe.txt`: arq4 do Enade, Questionario do Estudante.
- `base_db.csv`: cadastro de curso, IES, grupo e municipio.
- `CPC_2023.csv`: categoria administrativa e organizacao academica.
- `hei.csv`: codigo e nome das IES.

Em `data/questions_subjects/`:

- `*_questions_subjects.csv`: mapeia questoes do CE para temas.

Os arquivos brutos ficam ignorados pelo Git.

## Como executar

Na pasta `trata/microdados`:

```bash
pip install -r requirements.txt
set MICRODADOS_DATABASE_URL=postgresql://...
python scripts/etl_load_db.py --year 2023
```

Opcional:

```bash
python scripts/etl_load_db.py --year 2023 --data-dir data
python scripts/etl_load_db.py --year 2023 --skip-schema
```

## Tabelas geradas

- `microdados.dim_curso_ufpa`
- `microdados.dim_tema_ce`
- `microdados.fato_ce_comparativo`
- `microdados.fato_ce_ranking_top1`
- `microdados.fato_qe_resumo`
- `microdados.etl_carga`

## Idempotencia

Para o ano processado, o ETL apaga os agregados antigos e reinsere os novos na
mesma transacao. Reexecutar `--year 2023` nao duplica dados.

## Decisao de modelagem

O banco de 500 MB nao deve receber linha a linha dos microdados. O site precisa
dos resultados dos graficos, entao o ETL grava somente:

- percentual UFPA x Brasil por tema;
- razao UFPA/Brasil por tema;
- ranking Top 1 por tema, geral e federal publico;
- medias e contagens do Questionario do Estudante;
- catalogo de cursos/municipios para filtros.

Essa modelagem cresce por ano e por curso, nao por estudante.
