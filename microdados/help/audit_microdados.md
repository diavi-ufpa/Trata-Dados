# Auditoria de Cobertura - Repo Microdados

## Veredito

A modelagem atual atende os insumos dos graficos existentes do repo
`microdados`, desde que o site renderize os graficos a partir das tabelas
agregadas.

Ela nao substitui a aplicacao Streamlit inteira: UI, assets, PDF e textos
institucionais continuam sendo responsabilidade do site.

## Cobertura por funcionalidade

| Funcionalidade no repo `microdados` | Cobertura no ETL |
| --- | --- |
| Filtro por municipio e curso UFPA | `dim_curso_ufpa` |
| Grafico razao UFPA/Brasil por tema CE | `fato_ce_comparativo.razao_ufpa_brasil` |
| Grafico percentual UFPA x Brasil por tema CE | `fato_ce_comparativo` |
| Tabela ranking por tema, apenas federais publicas | `fato_ce_ranking_top1`, recorte `FEDERAL_PUBLICO` |
| Tabela ranking por tema, geral | `fato_ce_ranking_top1`, recorte `GERAL` |
| Grafico QE de medias por dimensao | `fato_qe_resumo.media_1_6` |
| Grafico QE de contagens agrupadas | `fato_qe_resumo.respostas_*` |
| Relatorio em PDF | Parcial: dados cobertos; geracao visual/PDF fica no site |
| Visualizacao do anexo PDF do QE | Fora do banco; deve ser asset estatico do site |
| Pagina inicial, logos e CSS | Fora do banco; deve ser implementado no site |

## Regras comparadas

### CE - elegibilidade

Repo original:

- `CO_GRUPO` pertence aos grupos dos cursos UFPA;
- `TP_PRES = 555`;
- `TP_PR_GER = 555`;
- `DS_VT_ESC_OCE` preenchido.

ETL atual: mesma regra.

### CE - percentual por tema

Repo original:

```text
nota = acertos * 100 / (questoes_do_tema * participantes)
```

ETL atual: mesma formula, usando `FIRST_SUBJECT`, `SECOND_SUBJECT` e
`THIRD_SUBJECT`.

### CE - razao

Repo original:

```text
razao = nota_ufpa / nota_brasil
```

Se Brasil for zero, razao fica zero.

ETL atual: mesma regra.

### Ranking

Repo original:

- calcula nota por curso dentro do mesmo `CO_GRUPO`;
- usa `idxmax` para pegar o melhor curso por tema;
- quando `public_only=True`, filtra `CO_CATEGAD = 1` e `CO_ORGACAD = 10028`.

ETL atual: mesma regra, gravando os dois recortes:

- `GERAL`;
- `FEDERAL_PUBLICO`.

### QE

Repo original:

- media usa respostas `1..6`;
- respostas `7` e `8` nao entram na media;
- contagens agrupam `1-2`, `3-4`, `5-6`, `7-8`.

ETL atual: mesma regra.

## Riscos e limites

1. O mapeamento curso -> arquivo de temas foi tornado explicito por nome de
   curso. Isso e mais reproduzivel que a lista por ordem do Streamlit, mas novos
   cursos/areas podem exigir atualizar `COURSE_NAME_SUBJECT_KEYS`.
2. O ETL nao guarda respostas individuais. Se no futuro surgir um grafico novo
   que dependa de outro corte nao agregado, sera necessario recalcular a partir
   dos TXT originais.
3. O banco nao guarda assets como `anexo_qe_2023.pdf`, capa, logos ou CSS.
4. A paridade visual depende do frontend ordenar e colorir os dados como o
   Streamlit fazia.

## Conclusao

Para reproduzir os graficos atuais, a modelagem e suficiente. Para reproduzir a
aplicacao inteira, faltam componentes de apresentacao no site, nao no ETL.
