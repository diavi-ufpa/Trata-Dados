# data.md

Documentacao de dados para onboarding do ETL do Avalia.

## 1. Estrutura de arquivos

- Cada semestre fica em uma pasta propria, no formato `data/<ano>-<periodo>/`.
- Dentro da pasta, devem existir dois arquivos CSV:
- `DISC_<ANO>_<PERIODO>.csv` (base discente)
- `DOC_<ANO>_<PERIODO>.csv` (base docente)
- Exemplo atual:
- `data/24-2/DISC_2024_2.csv`
- `data/24-2/DOC_2024_2.csv`

## 2. Formato bruto dos CSV

- Delimitador: `;`
- Encabecalhos com inconsistencias de espaco (ex.: `" CODIGO"`, `" TURNO"`).
- Valores textuais com acento e caixa mista.
- Valores numericos de media na base discente (`mediap...`) usam virgula decimal (ex.: `3,63`).
- Escala das respostas objetivas:
- `1 = Insuficiente`
- `2 = Regular`
- `3 = Bom`
- `4 = Excelente`

## 3. Regras obrigatorias de normalizacao (entrada do ETL)

- Remover espacos no inicio/fim dos nomes de coluna e dos valores textuais.
- Padronizar cabecalhos para formato tecnico:
- remover acentos
- uppercase
- trocar `-` e `.` por `_`
- remover caracteres fora de `[A-Z0-9_]`
- reduzir repeticao de `_`
- Padronizar texto de dimensoes/filtros para uppercase sem acento.
- Tratar nulos textuais como vazio (`""`, `NA`, `N/A`, `NULL`, `NONE`, `NAN`).
- Converter respostas de itens para numerico quando aplicavel.
- Converter medias `mediap...` para numerico com ponto decimal.

## 4. Colunas usadas no ETL (com base no old-api.R + 1_config.R)

### 4.1 Base DISC (`DISC_2024_2.csv`)

Contexto/filtro:
- `DEPARTAMENTO`, `DOCENTE`, `CODIGO`, `MATRICULA`, `DISCIPLINA`, `LOCAL`, `CURSO`, `UND-ACAD-CURSO`, `CAMPUS`, `ID`, `Contagem`, `TURNO`

Medias por item (usadas em boxplots/distribuicao):
- `mediap111` a `mediap117`
- `mediap211` a `mediap214`
- `mediap221` a `mediap228`
- `mediap231` a `mediap234`
- `mediap311` a `mediap314`

Respostas objetivas (Likert):
- Autoavaliacao discente: `P111` a `P117`
- Acao docente: `P211` a `P214`, `P221` a `P228`, `P231` a `P234`
- Instalacoes fisicas: `P311` a `P314`

Atividades academicas:
- `4.1.1.A` a `4.1.1.R`

### 4.2 Base DOC (`DOC_2024_2.csv`)

Contexto/filtro:
- `ANO`, `PERIODO`, `DEPARTAMENTO`, `DOCENTE`, `CODIGO`, `DISCIPLINA`, `CODIGO_TURMA`, `HORARIO`, `LOCAL`, `CURSO`, `UND-ACAD-CURSO`, `CAMPUS`

Respostas objetivas (Likert):
- Avaliacao da turma: `111` a `117`
- Autoavaliacao da acao docente: `211` a `214`, `221` a `228`, `231` a `234`
- Instalacoes fisicas: `311` a `314`

Atividades academicas:
- `4.1.1.A` a `4.1.1.P`

## 5. Colunas atualmente nao usadas no ETL

### 5.1 Base DISC

- `OBSERVACOES`
- `QUANTIDADE_TRANCAMENTOS`
- `CURSO2`
- `UND-ACAD-CURSO3`
- `MOD4`
- `COD_INEP`

### 5.2 Base DOC

- `OBSERVACOES_DOCENTE_TURMA`
- `OBSERVACOES_GERAIS`
- `CODIGO_copy`
- `MATRIZ`

## 6. Regras de negocio herdadas da API antiga (old-api.R)

- Dimensoes principais (discente):
- Autoavaliacao discente
- Acao docente
- Instalacoes fisicas
- Subdimensoes de acao docente:
- Atitude profissional (`211-214`)
- Gestao didatica (`221-228`)
- Processo avaliativo (`231-234`)
- Dimensoes principais (docente):
- Avaliacao da turma
- Autoavaliacao da acao docente
- Instalacoes fisicas
- Para atividades academicas, a API antiga forca tratamento especial em `4.1.1.P`:
- se valor for diferente de `0` e `1`, considerar `1`
- Percentuais sao calculados como:
- `qtd_respostas_opcao / total_respostas * 100`
- Medias sao calculadas por item e por dimensao com `na.rm = TRUE`.

## 7. Observacoes para modelagem ETL (star schema despivotado)

- O ETL deve despivotar os itens de pergunta (ex.: `P111`, `112`) para linhas em tabela fato.
- A chave semantica do item deve preservar o codigo da pergunta para manter compatibilidade com novos semestres.
- Novas perguntas futuras devem entrar por cadastro de dimensao/item, sem alterar estrutura da fato.

## 8. Sanitizacao previa dos CSVs (script separado do ETL)

- Antes de rodar o ETL, execute o script de sanitizacao para padronizar os arquivos brutos.
- Script: `avalia-etl/scripts/sanitize_csvs.py`
- Execucao (na raiz `avalia-etl`):
- `python scripts/sanitize_csvs.py`
- O script:
- remove colunas nao usadas (secao 5)
- normaliza cabecalhos e textos internos (trim, uppercase, sem acento, tratamento de nulos textuais)
- salva um novo arquivo no mesmo diretorio do original, sem alterar o bruto
- Regra de nome: adicionar sufixo `_SNTZD` antes de `.csv`.
- Exemplo:
- `data/24-2/DISC_2024_2.csv`
- `data/24-2/DISC_2024_2_SNTZD.csv`
