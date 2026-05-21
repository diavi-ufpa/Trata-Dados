# Modelagem de Banco - Avalia (Neon/PostgreSQL)

## Objetivo
Definir uma modelagem relacional robusta para suportar:
- carga semestral de CSVs DISC e DOC;
- consultas rapidas para API/dashboard;
- evolucao do questionario sem mudanca estrutural em fatos (star schema despivotado/unpivot).

## Premissas adotadas
- O ETL sanitiza colunas e textos antes da carga (`normalize_header`, `normalize_text`).
- O grao da resposta objetiva e: **1 linha por avaliacao por item**.
- O grao de media e: **1 linha por avaliacao por item com media pre-calculada** (hoje so DISC).
- O grao de atividade academica e: **1 linha por avaliacao por item de atividade**.
- Novos itens entram por cadastro na dimensao de itens, sem alterar tabelas fato.

## Desenho logico

### 1) Dimensoes principais
- `dim_periodo`: ano/periodo letivo.
- `dim_oferta`: contexto academico da avaliacao (docente, disciplina, curso, campus, etc.).
- `dim_item`: cadastro semantico do item (codigo, eixo, dimensao, subdimensao, ordem, tipo).
- `dim_escala_likert`: legenda fixa da escala 1..4.

### 2) Controle de carga
- `etl_carga`: rastreia lote, arquivos e status da execucao.

### 3) Fato de contexto (cabecalho da avaliacao)
- `fato_avaliacao`: 1 linha por avaliacao de origem (linha do CSV sanitizado).
- Amarra `periodo`, `oferta`, `instrumento` (DISC/DOC), origem de arquivo e hash de deduplicacao.

### 4) Fatos metricos
- `fato_resposta_likert`: respostas objetivas 1..4.
- `fato_media_item`: medias por item (0..4).
- `fato_atividade`: atividades academicas (binario derivado + valor bruto para auditoria).

## Decisoes criticas para estabilidade
- Chave natural de oferta fica em `oferta_nk` (gerada no ETL) para deduplicacao forte.
- Deduplicacao de linha de origem por `(instrumento, hash_linha)`.
- `fato_avaliacao` usa indices parciais para preservar regra de unicidade:
- DISC: `periodo + oferta + matricula`
- DOC: `periodo + oferta`
- Em atividades, guarda-se `valor_bruto` para auditar sujeira de origem sem perder historico.
- Item `4.1.1.P` (especial da API antiga) deve ser tratado no ETL e registrado em `regra_conversao`.

## DDL completo (schema + estrutura + seeds de dimensao)

Observacao de execucao:
- Execute este script como SQL normal (sem prefixar com `EXPLAIN`).
- `EXPLAIN`/`EXPLAIN ANALYZE` deve ser usado apenas em consultas DML (`SELECT/INSERT/UPDATE/DELETE`), nao em DDL.

```sql
CREATE SCHEMA IF NOT EXISTS avalia;
SET search_path TO avalia, public;

DO $$
BEGIN
    CREATE TYPE instrumento_t AS ENUM ('DISC', 'DOC');
EXCEPTION
    WHEN duplicate_object THEN NULL;
END $$;

DO $$
BEGIN
    CREATE TYPE tipo_item_t AS ENUM ('LIKERT', 'ATIVIDADE');
EXCEPTION
    WHEN duplicate_object THEN NULL;
END $$;

-- =========================================================
-- 1) CONTROLE DE CARGA
-- =========================================================
CREATE TABLE IF NOT EXISTS etl_carga (
    carga_id               BIGSERIAL PRIMARY KEY,
    semestre_ref           TEXT NOT NULL,
    arquivo_disc           TEXT,
    arquivo_doc            TEXT,
    status                 TEXT NOT NULL DEFAULT 'PENDENTE'
                           CHECK (status IN ('PENDENTE', 'SUCESSO', 'ERRO')),
    iniciado_em            TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    finalizado_em          TIMESTAMPTZ,
    mensagem_erro          TEXT
);

-- =========================================================
-- 2) DIMENSOES
-- =========================================================
CREATE TABLE IF NOT EXISTS dim_periodo (
    periodo_id             SMALLSERIAL PRIMARY KEY,
    ano                    SMALLINT NOT NULL CHECK (ano BETWEEN 2000 AND 2100),
    periodo                SMALLINT NOT NULL CHECK (periodo BETWEEN 1 AND 6),
    codigo_periodo         TEXT GENERATED ALWAYS AS (ano::TEXT || '-' || periodo::TEXT) STORED,
    UNIQUE (ano, periodo)
);

CREATE TABLE IF NOT EXISTS dim_oferta (
    oferta_id              BIGSERIAL PRIMARY KEY,
    oferta_nk              TEXT NOT NULL UNIQUE,
    periodo_id             SMALLINT NOT NULL REFERENCES dim_periodo(periodo_id),
    departamento           TEXT NOT NULL,
    docente                TEXT NOT NULL,
    codigo_disciplina      TEXT NOT NULL,
    disciplina             TEXT NOT NULL,
    codigo_turma           TEXT,
    horario                TEXT,
    local                  TEXT,
    curso                  TEXT NOT NULL,
    und_acad_curso         TEXT NOT NULL,
    campus                 TEXT NOT NULL,
    turno                  TEXT,
    id_legacy              TEXT,
    contagem               INTEGER CHECK (contagem >= 0),
    created_at             TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_dim_oferta_filtros
    ON dim_oferta (periodo_id, campus, und_acad_curso, curso, departamento, docente);

CREATE INDEX IF NOT EXISTS idx_dim_oferta_disciplina
    ON dim_oferta (periodo_id, codigo_disciplina);

CREATE TABLE IF NOT EXISTS dim_item (
    item_id                SMALLSERIAL PRIMARY KEY,
    instrumento            instrumento_t NOT NULL,
    tipo_item              tipo_item_t NOT NULL,
    codigo_item_origem     TEXT NOT NULL,
    codigo_item_canonico   TEXT NOT NULL,
    rotulo_item            TEXT NOT NULL,
    eixo                   TEXT NOT NULL,
    dimensao_principal     TEXT NOT NULL,
    subdimensao            TEXT,
    ordem_bloco            SMALLINT NOT NULL CHECK (ordem_bloco > 0),
    ordem_item             SMALLINT NOT NULL CHECK (ordem_item > 0),
    usa_media              BOOLEAN NOT NULL DEFAULT FALSE,
    ativo                  BOOLEAN NOT NULL DEFAULT TRUE,
    UNIQUE (instrumento, tipo_item, codigo_item_origem),
    UNIQUE (instrumento, tipo_item, codigo_item_canonico)
);

CREATE INDEX IF NOT EXISTS idx_dim_item_lookup
    ON dim_item (instrumento, tipo_item, eixo, subdimensao, ordem_bloco, ordem_item);

CREATE TABLE IF NOT EXISTS dim_escala_likert (
    valor                  SMALLINT PRIMARY KEY CHECK (valor BETWEEN 1 AND 4),
    conceito               TEXT NOT NULL UNIQUE,
    ordem_exibicao         SMALLINT NOT NULL UNIQUE
);

INSERT INTO dim_escala_likert (valor, conceito, ordem_exibicao)
VALUES
    (1, 'INSUFICIENTE', 4),
    (2, 'REGULAR',      3),
    (3, 'BOM',          2),
    (4, 'EXCELENTE',    1)
ON CONFLICT (valor) DO NOTHING;

-- =========================================================
-- 3) FATO DE CONTEXTO (CABECALHO DA AVALIACAO)
-- =========================================================
CREATE TABLE IF NOT EXISTS fato_avaliacao (
    avaliacao_id           BIGSERIAL PRIMARY KEY,
    carga_id               BIGINT NOT NULL REFERENCES etl_carga(carga_id) ON DELETE RESTRICT,
    instrumento            instrumento_t NOT NULL,
    periodo_id             SMALLINT NOT NULL REFERENCES dim_periodo(periodo_id),
    oferta_id              BIGINT NOT NULL REFERENCES dim_oferta(oferta_id),
    matricula              TEXT,
    arquivo_origem         TEXT NOT NULL,
    linha_origem           INTEGER NOT NULL CHECK (linha_origem > 0),
    hash_linha             TEXT NOT NULL,
    created_at             TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ck_fato_avaliacao_matricula
        CHECK (
            (instrumento = 'DISC' AND matricula IS NOT NULL AND LENGTH(TRIM(matricula)) > 0)
            OR
            (instrumento = 'DOC' AND matricula IS NULL)
        ),
    CONSTRAINT uq_fato_avaliacao_hash UNIQUE (instrumento, hash_linha)
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_fato_avaliacao_disc_nk
    ON fato_avaliacao (periodo_id, oferta_id, matricula)
    WHERE instrumento = 'DISC';

CREATE UNIQUE INDEX IF NOT EXISTS uq_fato_avaliacao_doc_nk
    ON fato_avaliacao (periodo_id, oferta_id)
    WHERE instrumento = 'DOC';

CREATE INDEX IF NOT EXISTS idx_fato_avaliacao_periodo_instr
    ON fato_avaliacao (periodo_id, instrumento);

CREATE INDEX IF NOT EXISTS idx_fato_avaliacao_oferta
    ON fato_avaliacao (oferta_id);

-- =========================================================
-- 4) FATOS METRICOS
-- =========================================================
CREATE TABLE IF NOT EXISTS fato_resposta_likert (
    avaliacao_id           BIGINT NOT NULL REFERENCES fato_avaliacao(avaliacao_id) ON DELETE CASCADE,
    item_id                SMALLINT NOT NULL REFERENCES dim_item(item_id),
    valor                  SMALLINT NOT NULL REFERENCES dim_escala_likert(valor),
    created_at             TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (avaliacao_id, item_id)
);

CREATE INDEX IF NOT EXISTS idx_frl_item
    ON fato_resposta_likert (item_id);

CREATE INDEX IF NOT EXISTS idx_frl_item_valor
    ON fato_resposta_likert (item_id, valor);

CREATE TABLE IF NOT EXISTS fato_media_item (
    avaliacao_id           BIGINT NOT NULL REFERENCES fato_avaliacao(avaliacao_id) ON DELETE CASCADE,
    item_id                SMALLINT NOT NULL REFERENCES dim_item(item_id),
    media                  NUMERIC(4,2) NOT NULL CHECK (media >= 0 AND media <= 4),
    created_at             TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (avaliacao_id, item_id)
);

CREATE INDEX IF NOT EXISTS idx_fmi_item
    ON fato_media_item (item_id);

CREATE TABLE IF NOT EXISTS fato_atividade (
    avaliacao_id           BIGINT NOT NULL REFERENCES fato_avaliacao(avaliacao_id) ON DELETE CASCADE,
    item_id                SMALLINT NOT NULL REFERENCES dim_item(item_id),
    valor_binario          SMALLINT CHECK (valor_binario IN (0, 1)),
    valor_bruto            TEXT,
    regra_conversao        TEXT,
    created_at             TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (avaliacao_id, item_id),
    CONSTRAINT ck_fato_atividade_conteudo
        CHECK (
            valor_binario IS NOT NULL
            OR (valor_bruto IS NOT NULL AND LENGTH(TRIM(valor_bruto)) > 0)
        )
);

CREATE INDEX IF NOT EXISTS idx_fa_item_binario
    ON fato_atividade (item_id, valor_binario);

-- =========================================================
-- 5) SEEDS DE PERIODO (baseados no historico do projeto)
-- =========================================================
INSERT INTO dim_periodo (ano, periodo)
VALUES
    (2024, 2),
    (2024, 4),
    (2025, 2),
    (2025, 4)
ON CONFLICT (ano, periodo) DO NOTHING;

-- =========================================================
-- 6) SEEDS DE ITENS - DISC LIKERT (P111..P314)
-- =========================================================
WITH codigos AS (
    SELECT generate_series(111, 117) AS code
    UNION ALL SELECT generate_series(211, 214)
    UNION ALL SELECT generate_series(221, 228)
    UNION ALL SELECT generate_series(231, 234)
    UNION ALL SELECT generate_series(311, 314)
),
disc_likert AS (
    SELECT
        'DISC'::instrumento_t AS instrumento,
        'LIKERT'::tipo_item_t AS tipo_item,
        'P' || code::TEXT AS codigo_item_origem,
        code::TEXT AS codigo_item_canonico,
        CASE
            WHEN code BETWEEN 111 AND 117 THEN '1.1.' || (code - 110)::TEXT
            WHEN code BETWEEN 211 AND 214 THEN '2.1.' || (code - 210)::TEXT
            WHEN code BETWEEN 221 AND 228 THEN '2.2.' || (code - 220)::TEXT
            WHEN code BETWEEN 231 AND 234 THEN '2.3.' || (code - 230)::TEXT
            WHEN code BETWEEN 311 AND 314 THEN '3.1.' || (code - 310)::TEXT
        END AS rotulo_item,
        CASE
            WHEN code BETWEEN 111 AND 117 THEN 'AUTOAVALIACAO DISCENTE'
            WHEN code BETWEEN 211 AND 234 THEN 'ACAO DOCENTE'
            WHEN code BETWEEN 311 AND 314 THEN 'INSTALACOES FISICAS'
        END AS eixo,
        CASE
            WHEN code BETWEEN 111 AND 117 THEN 'AUTOAVALIACAO DISCENTE'
            WHEN code BETWEEN 211 AND 234 THEN 'ACAO DOCENTE'
            WHEN code BETWEEN 311 AND 314 THEN 'INSTALACOES FISICAS'
        END AS dimensao_principal,
        CASE
            WHEN code BETWEEN 211 AND 214 THEN 'ATITUDE PROFISSIONAL'
            WHEN code BETWEEN 221 AND 228 THEN 'GESTAO DIDATICA'
            WHEN code BETWEEN 231 AND 234 THEN 'PROCESSO AVALIATIVO'
            ELSE NULL
        END AS subdimensao,
        CASE
            WHEN code BETWEEN 111 AND 117 THEN 1
            WHEN code BETWEEN 211 AND 234 THEN 2
            WHEN code BETWEEN 311 AND 314 THEN 3
        END AS ordem_bloco,
        CASE
            WHEN code BETWEEN 111 AND 117 THEN code - 110
            WHEN code BETWEEN 211 AND 214 THEN code - 210
            WHEN code BETWEEN 221 AND 228 THEN code - 220
            WHEN code BETWEEN 231 AND 234 THEN code - 230
            WHEN code BETWEEN 311 AND 314 THEN code - 310
        END AS ordem_item,
        TRUE AS usa_media
    FROM codigos
)
INSERT INTO dim_item (
    instrumento, tipo_item, codigo_item_origem, codigo_item_canonico, rotulo_item,
    eixo, dimensao_principal, subdimensao, ordem_bloco, ordem_item, usa_media
)
SELECT
    instrumento, tipo_item, codigo_item_origem, codigo_item_canonico, rotulo_item,
    eixo, dimensao_principal, subdimensao, ordem_bloco, ordem_item, usa_media
FROM disc_likert
ON CONFLICT (instrumento, tipo_item, codigo_item_origem) DO NOTHING;

-- =========================================================
-- 7) SEEDS DE ITENS - DOC LIKERT (111..314)
-- =========================================================
WITH codigos AS (
    SELECT generate_series(111, 117) AS code
    UNION ALL SELECT generate_series(211, 214)
    UNION ALL SELECT generate_series(221, 228)
    UNION ALL SELECT generate_series(231, 234)
    UNION ALL SELECT generate_series(311, 314)
),
doc_likert AS (
    SELECT
        'DOC'::instrumento_t AS instrumento,
        'LIKERT'::tipo_item_t AS tipo_item,
        code::TEXT AS codigo_item_origem,
        code::TEXT AS codigo_item_canonico,
        CASE
            WHEN code BETWEEN 111 AND 117 THEN '1.1.' || (code - 110)::TEXT
            WHEN code BETWEEN 211 AND 214 THEN '2.1.' || (code - 210)::TEXT
            WHEN code BETWEEN 221 AND 228 THEN '2.2.' || (code - 220)::TEXT
            WHEN code BETWEEN 231 AND 234 THEN '2.3.' || (code - 230)::TEXT
            WHEN code BETWEEN 311 AND 314 THEN '3.1.' || (code - 310)::TEXT
        END AS rotulo_item,
        CASE
            WHEN code BETWEEN 111 AND 117 THEN 'AVALIACAO DA TURMA'
            WHEN code BETWEEN 211 AND 234 THEN 'AUTOAVALIACAO DA ACAO DOCENTE'
            WHEN code BETWEEN 311 AND 314 THEN 'INSTALACOES FISICAS'
        END AS eixo,
        CASE
            WHEN code BETWEEN 111 AND 117 THEN 'AVALIACAO DA TURMA'
            WHEN code BETWEEN 211 AND 234 THEN 'AUTOAVALIACAO DA ACAO DOCENTE'
            WHEN code BETWEEN 311 AND 314 THEN 'INSTALACOES FISICAS'
        END AS dimensao_principal,
        CASE
            WHEN code BETWEEN 211 AND 214 THEN 'ATITUDE PROFISSIONAL'
            WHEN code BETWEEN 221 AND 228 THEN 'GESTAO DIDATICA'
            WHEN code BETWEEN 231 AND 234 THEN 'PROCESSO AVALIATIVO'
            ELSE NULL
        END AS subdimensao,
        CASE
            WHEN code BETWEEN 111 AND 117 THEN 1
            WHEN code BETWEEN 211 AND 234 THEN 2
            WHEN code BETWEEN 311 AND 314 THEN 3
        END AS ordem_bloco,
        CASE
            WHEN code BETWEEN 111 AND 117 THEN code - 110
            WHEN code BETWEEN 211 AND 214 THEN code - 210
            WHEN code BETWEEN 221 AND 228 THEN code - 220
            WHEN code BETWEEN 231 AND 234 THEN code - 230
            WHEN code BETWEEN 311 AND 314 THEN code - 310
        END AS ordem_item,
        FALSE AS usa_media
    FROM codigos
)
INSERT INTO dim_item (
    instrumento, tipo_item, codigo_item_origem, codigo_item_canonico, rotulo_item,
    eixo, dimensao_principal, subdimensao, ordem_bloco, ordem_item, usa_media
)
SELECT
    instrumento, tipo_item, codigo_item_origem, codigo_item_canonico, rotulo_item,
    eixo, dimensao_principal, subdimensao, ordem_bloco, ordem_item, usa_media
FROM doc_likert
ON CONFLICT (instrumento, tipo_item, codigo_item_origem) DO NOTHING;

-- =========================================================
-- 8) SEEDS DE ITENS - ATIVIDADES (DISC A..R | DOC A..P)
-- =========================================================
WITH letras_disc AS (
    SELECT letra, ord
    FROM UNNEST(ARRAY[
        'A','B','C','D','E','F','G','H','I','J','K','L','M','N','O','P','Q','R'
    ]) WITH ORDINALITY AS t(letra, ord)
),
disc_atividades AS (
    SELECT
        'DISC'::instrumento_t AS instrumento,
        'ATIVIDADE'::tipo_item_t AS tipo_item,
        '4_1_1_' || letra AS codigo_item_origem,
        '4_1_1_' || letra AS codigo_item_canonico,
        '4.1.1.' || letra AS rotulo_item,
        'ATIVIDADES ACADEMICAS' AS eixo,
        'ATIVIDADES ACADEMICAS' AS dimensao_principal,
        NULL::TEXT AS subdimensao,
        4 AS ordem_bloco,
        ord::SMALLINT AS ordem_item,
        FALSE AS usa_media
    FROM letras_disc
)
INSERT INTO dim_item (
    instrumento, tipo_item, codigo_item_origem, codigo_item_canonico, rotulo_item,
    eixo, dimensao_principal, subdimensao, ordem_bloco, ordem_item, usa_media
)
SELECT
    instrumento, tipo_item, codigo_item_origem, codigo_item_canonico, rotulo_item,
    eixo, dimensao_principal, subdimensao, ordem_bloco, ordem_item, usa_media
FROM disc_atividades
ON CONFLICT (instrumento, tipo_item, codigo_item_origem) DO NOTHING;

WITH letras_doc AS (
    SELECT letra, ord
    FROM UNNEST(ARRAY[
        'A','B','C','D','E','F','G','H','I','J','K','L','M','N','O','P'
    ]) WITH ORDINALITY AS t(letra, ord)
),
doc_atividades AS (
    SELECT
        'DOC'::instrumento_t AS instrumento,
        'ATIVIDADE'::tipo_item_t AS tipo_item,
        '4_1_1_' || letra AS codigo_item_origem,
        '4_1_1_' || letra AS codigo_item_canonico,
        '4.1.1.' || letra AS rotulo_item,
        'ATIVIDADES ACADEMICAS' AS eixo,
        'ATIVIDADES ACADEMICAS' AS dimensao_principal,
        NULL::TEXT AS subdimensao,
        4 AS ordem_bloco,
        ord::SMALLINT AS ordem_item,
        FALSE AS usa_media
    FROM letras_doc
)
INSERT INTO dim_item (
    instrumento, tipo_item, codigo_item_origem, codigo_item_canonico, rotulo_item,
    eixo, dimensao_principal, subdimensao, ordem_bloco, ordem_item, usa_media
)
SELECT
    instrumento, tipo_item, codigo_item_origem, codigo_item_canonico, rotulo_item,
    eixo, dimensao_principal, subdimensao, ordem_bloco, ordem_item, usa_media
FROM doc_atividades
ON CONFLICT (instrumento, tipo_item, codigo_item_origem) DO NOTHING;
```

## Observacoes de implementacao no ETL
- Gerar `oferta_nk` no ETL com hash deterministico dos campos de contexto normalizados.
- Gerar `hash_linha` no ETL com hash da linha sanitizada (mais `instrumento`) para idempotencia.
- Converter `MEDIAPxxx` de virgula para ponto antes de inserir em `fato_media_item`.
- Em `fato_atividade`, aplicar regra de compatibilidade da API antiga para `4_1_1_P`:
- se valor bruto for diferente de `0` e `1`, gravar `valor_binario = 1`.
- Para demais atividades, quando nao for possivel converter com seguranca, manter `valor_binario = NULL` e `valor_bruto` preenchido.
