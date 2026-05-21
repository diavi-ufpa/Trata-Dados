# ETL de Carga para PostgreSQL (Neon)

Este diretorio contem o script de carga do Avalia para o banco relacional (`schema avalia`), cobrindo base **discente** e **docente**.

## Script principal

- Arquivo: `scripts/etl_load_db.py`
- O script executa, nesta ordem:
1. Sanitiza todos os CSVs brutos em `data/` (gerando `*_SNTZD.csv` no mesmo diretorio).
2. Descobre os semestres sanitizados e organiza os pares `DISC`/`DOC`.
3. Faz carga no PostgreSQL com rastreio em `avalia.etl_carga`.
4. Grava fatos para:
- `avalia.fato_resposta_likert`
- `avalia.fato_media_item` (DISC)
- `avalia.fato_atividade` (DISC e DOC)

## Requisitos

1. Python 3.10+.
2. Dependencias do projeto:
```bash
pip install -r requirements.txt
```
3. Variaveis de conexao no `.env`:
- `DATABASE_URL` **ou**
- `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_SSLMODE`
4. Schema/tabelas do banco criados previamente conforme `db_model.md`.

## Como executar

Na pasta `avalia-etl`:

```bash
python scripts/etl_load_db.py
```

## Opcoes uteis

- Processar apenas um semestre:
```bash
python scripts/etl_load_db.py --semester 2024-2
```

- Forcar regeneracao dos arquivos sanitizados:
```bash
python scripts/etl_load_db.py --overwrite-sanitized
```

- Definir outro diretorio de dados:
```bash
python scripts/etl_load_db.py --data-dir data
```

## Regras de carga aplicadas

1. Contexto obrigatorio por instrumento:
- `DISC`: `DEPARTAMENTO`, `DOCENTE`, `CODIGO`, `DISCIPLINA`, `CURSO`, `UND_ACAD_CURSO`, `CAMPUS`, `MATRICULA`
- `DOC`: `DEPARTAMENTO`, `DOCENTE`, `CODIGO`, `DISCIPLINA`, `CURSO`, `UND_ACAD_CURSO`, `CAMPUS`
2. Respostas Likert aceitam apenas escala `1..4`.
3. Medias DISC (`MEDIAP...`) sao convertidas para numerico `0..4`.
4. Atividades academicas:
- vazios viram `0` (`regra: VAZIO_PARA_ZERO`)
- `4_1_1_P` segue regra legada da API antiga: valor diferente de `0/1` vira `1`
- valores nao conversiveis ficam auditaveis com `valor_bruto` e `regra_conversao`

## Idempotencia e reexecucao

- O script usa `UPSERT` nas dimensoes e fatos.
- A tabela `avalia.etl_carga` registra `PENDENTE`, `SUCESSO` ou `ERRO` por semestre processado.
- Reexecutar o script para o mesmo semestre atualiza os fatos sem duplicar chaves naturais.
