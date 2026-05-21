# Especificação do Sistema de Avaliação Institucional (`Spec.md`)

## 1. Contexto e Descrição do Problema Atual
* Atualmente, meu site consome as informações do "Avalia Presencial" através de uma API em R hospedada na plataforma Hugging Face.
* Essa hospedagem gratuita possui recursos limitados e "dorme" quando não está sendo utilizada, necessitando ser ativada a cada nova requisição.
* Devido ao fato de a API consultar planilhas diretamente e depois retornar um JSON para o site na Vercel, existe um gargalo de 20 a 30 segundos para qualquer requisição.

## 2. Solução e Arquitetura Proposta
* O objetivo principal é criar um esquema rápido e sustentável para armazenar e atualizar os dados do sistema.
* A operação recebe, a cada semestre, planilhas longas e extensas que contêm milhares de linhas de avaliações discentes e autoavaliações docentes.
* A arquitetura projetada extrairá os dados desses arquivos estáticos e os estruturará em um banco de dados relacional focado em análises ágeis.
* O banco de dados selecionado é o Neon DB (PostgreSQL), justificado por ser gratuito e possuir integração direta com a Vercel.
* Para popular a base de dados, será utilizado um repositório externo em Python que processará as informações das planilhas e realizará a inserção.
* Essa estratégia delega a complexidade do processamento para fora da aplicação principal, mantendo o repositório do site mais leve.

## 3. Padrão de Modelagem e Justificativas Técnicas
* O banco de dados foi desenhado com uma separação estrita entre "contexto" e "métrica.
* Foi adotado o padrão *Star Schema despivotado* (unpivot).
* O despivotamento quebra a estrutura horizontal das planilhas, transformando múltiplas colunas de códigos de perguntas (como P111, P112) em linhas individuais de respostas no banco de dados.
* Esse modelo é imune a mudanças no questionário.
* Se novas perguntas forem adicionadas em semestres futuros, não será necessário alterar a estrutura das tabelas ou reescrever a API.
* As novas perguntas serão cadastradas apenas na tabela de dimensões, e as respostas cairão naturalmente como novas linhas empilhadas nas tabelas de fatos.
* Essa abordagem exige pouco espaço de armazenamento, permite fácil customização de consultas e viabiliza que a API e o dashboard calculem proporções e médias estatísticas em milissegundos.
