# Dados - Microdados Enade

## Arquivos de entrada

| Arquivo | Uso |
| --- | --- |
| `enade_<ano>_ce.txt` | Microdados do Componente Especifico, equivalente ao `arq3`. |
| `enade_<ano>_qe.txt` | Microdados do Questionario do Estudante, equivalente ao `arq4`. |
| `base_db.csv` | Liga `CO_CURSO` a `CO_IES`, `CO_GRUPO`, `NOME_CURSO` e municipio. |
| `CPC_<ano>.csv` | Traz `CO_CATEGAD` e `CO_ORGACAD`. |
| `hei.csv` | Traduz codigo de IES em nome. |
| `questions_subjects/*.csv` | Liga questoes do CE a temas. |

## Sanitizacao

- Cabecalhos viram uppercase tecnico.
- Acentos sao removidos.
- Hifens e pontos viram `_`.
- Textos ficam em uppercase.
- Valores vazios, `NA`, `N/A`, `NULL`, `NONE` e `NAN` viram vazio.

## Regras herdadas do Streamlit

- UFPA: `CO_IES = 569`.
- Participante elegivel CE:
  - `TP_PRES = 555`;
  - `TP_PR_GER = 555`;
  - `DS_VT_ESC_OCE` preenchido.
- Comparativo nacional usa o mesmo `CO_GRUPO` dos cursos UFPA.
- QE e restrito aos cursos UFPA encontrados no CE.
- Ranking federal publico usa:
  - `CO_CATEGAD = 1`;
  - `CO_ORGACAD = 10028`.

## Calculo CE por tema

Para cada tema:

```text
nota_percentual = acertos_do_tema * 100 / (questoes_do_tema * participantes)
```

Uma questao pode contar para ate tres temas:

- `FIRST_SUBJECT`
- `SECOND_SUBJECT`
- `THIRD_SUBJECT`

Temas com `VALIDITY` falso sao removidos.

## Calculo QE

Dimensoes:

- `organizacao_didatico_pedagogica`
- `infraestrutura`
- `ampliacao_da_formacao`

Media:

- usa apenas respostas `1..6`;
- ignora `7` e `8`.

Contagem:

- `respostas_1_2`
- `respostas_3_4`
- `respostas_5_6`
- `respostas_7_8`

## Saidas no banco

Os insumos dos graficos passam a ser consultas SQL nas tabelas `microdados.*`.
Nenhum CSV resumido e gerado como contrato de consumo do site.
