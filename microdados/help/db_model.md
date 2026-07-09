# Modelagem de Banco - Microdados Enade

## Objetivo

Guardar somente agregados necessarios aos graficos da feature Microdados,
preservando espaco no PostgreSQL gratuito de 500 MB.

## Principio de modelagem

Nao armazenar granularidade de estudante. O grao salvo e:

- 1 linha por curso UFPA e tema CE;
- 1 linha por curso UFPA, tema CE e recorte de ranking;
- 1 linha por curso UFPA e questao QE.

## DDL

O script `scripts/etl_load_db.py` executa este DDL automaticamente.

```sql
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
    participantes_ufpa INTEGER NOT NULL,
    participantes_brasil INTEGER NOT NULL,
    nota_ufpa_percentual NUMERIC(5,2) NOT NULL,
    nota_brasil_percentual NUMERIC(5,2) NOT NULL,
    razao_ufpa_brasil NUMERIC(8,4) NOT NULL,
    PRIMARY KEY (ano, co_curso, tema),
    FOREIGN KEY (ano, co_curso)
        REFERENCES microdados.dim_curso_ufpa (ano, co_curso)
        ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS microdados.fato_ce_ranking_top1 (
    ano SMALLINT NOT NULL,
    co_curso_ufpa INTEGER NOT NULL,
    co_grupo INTEGER NOT NULL,
    tema TEXT NOT NULL,
    recorte TEXT NOT NULL CHECK (recorte IN ('GERAL', 'FEDERAL_PUBLICO')),
    co_curso_top1 INTEGER NOT NULL,
    co_ies_top1 INTEGER NOT NULL,
    nome_ies_top1 TEXT NOT NULL,
    participantes_top1 INTEGER NOT NULL,
    nota_top1_percentual NUMERIC(5,2) NOT NULL,
    nota_ufpa_percentual NUMERIC(5,2) NOT NULL,
    PRIMARY KEY (ano, co_curso_ufpa, tema, recorte),
    FOREIGN KEY (ano, co_curso_ufpa)
        REFERENCES microdados.dim_curso_ufpa (ano, co_curso)
        ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS microdados.fato_qe_resumo (
    ano SMALLINT NOT NULL,
    co_curso INTEGER NOT NULL,
    dimensao TEXT NOT NULL,
    questao TEXT NOT NULL,
    ordem SMALLINT NOT NULL,
    media_1_6 NUMERIC(4,2),
    respostas_1_2 INTEGER NOT NULL,
    respostas_3_4 INTEGER NOT NULL,
    respostas_5_6 INTEGER NOT NULL,
    respostas_7_8 INTEGER NOT NULL,
    total_respostas INTEGER NOT NULL,
    PRIMARY KEY (ano, co_curso, questao),
    FOREIGN KEY (ano, co_curso)
        REFERENCES microdados.dim_curso_ufpa (ano, co_curso)
        ON DELETE CASCADE
);
```

## Consultas esperadas pelo site

Cursos por municipio:

```sql
SELECT co_curso, nome_curso
FROM microdados.dim_curso_ufpa
WHERE ano = $1 AND municipio = $2
ORDER BY nome_curso;
```

Comparativo CE:

```sql
SELECT tema, nota_ufpa_percentual, nota_brasil_percentual, razao_ufpa_brasil
FROM microdados.fato_ce_comparativo
WHERE ano = $1 AND co_curso = $2
ORDER BY tema;
```

Ranking:

```sql
SELECT tema, nome_ies_top1, participantes_top1, nota_top1_percentual, nota_ufpa_percentual
FROM microdados.fato_ce_ranking_top1
WHERE ano = $1 AND co_curso_ufpa = $2 AND recorte = $3
ORDER BY tema;
```

Questionario:

```sql
SELECT dimensao, questao, ordem, media_1_6, respostas_1_2,
       respostas_3_4, respostas_5_6, respostas_7_8
FROM microdados.fato_qe_resumo
WHERE ano = $1 AND co_curso = $2
ORDER BY dimensao, ordem;
```
