# Especificacao - Microdados Enade

## Problema

A aplicacao Streamlit original lia TXT/CSV em tempo de execucao para montar os
graficos. Isso nao serve para o site da Diavi: os dados precisam estar no banco
e o banco tem limite de 500 MB.

## Solucao

Criar um ETL em Python que:

1. le TXT e arquivos auxiliares locais;
2. sanitiza nomes de colunas e textos;
3. aplica as regras do repo `microdados`;
4. calcula agregados pequenos;
5. carrega tudo no PostgreSQL via `MICRODADOS_DATABASE_URL`.

## Escopo atual

- Ano padrao: 2023.
- Componente Especifico:
  - grafico de razao UFPA/Brasil;
  - grafico de percentual UFPA x Brasil;
  - tabela de ranking Top 1.
- Questionario do Estudante:
  - media por questao;
  - contagens agrupadas 1-2, 3-4, 5-6 e 7-8.

## Fora do escopo

- Armazenar TXT bruto no banco.
- Armazenar resposta individual de estudante.
- Gerar imagens ou PDF.
- Baixar arquivos da internet durante o ETL.

## Reprodutibilidade

Novos anos entram com o mesmo padrao:

- `enade_<ano>_ce.txt`
- `enade_<ano>_qe.txt`
- `CPC_<ano>.csv`

O schema usa `ano` em todas as chaves. A estrutura nao precisa mudar quando um
novo ano chega, desde que os codigos de coluna do Enade continuem compativeis.
