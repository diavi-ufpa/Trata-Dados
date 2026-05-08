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
* Foi adotado o padrão *Star Schema despivotado* (unpivot)[cite: 72, 75].
* O despivotamento quebra a estrutura horizontal das planilhas, transformando múltiplas colunas de códigos de perguntas (como P111, P112) em linhas individuais de respostas no banco de dados[cite: 76].
* Esse modelo é imune a mudanças no questionário[cite: 16].
* Se novas perguntas forem adicionadas em semestres futuros, não será necessário alterar a estrutura das tabelas ou reescrever a API[cite: 17].
* As novas perguntas serão cadastradas apenas na tabela de dimensões, e as respostas cairão naturalmente como novas linhas empilhadas nas tabelas de fatos[cite: 18].
* Essa abordagem exige pouco espaço de armazenamento, permite fácil customização de consultas e viabiliza que a API e o dashboard calculem proporções e médias estatísticas em milissegundos[cite: 71, 75].

---

## 4. Modelagem de Dados

### 4.1. Bloco 1: Tabelas de Dimensão (O Contexto)
As tabelas de dimensão funcionam como os catálogos do sistema[cite: 10, 19]. Elas armazenam os textos descritivos, garantem que não haja repetição de dados e mantêm uma fonte única de verdade para cada categoria[cite: 11, 20].

* **`dim_periodo`**:
    * Armazena o semestre ou o ano em que a avaliação ocorreu[cite: 21].
    * Contém o campo `ano_semestre` (ex: "2024-2"), que possui uma regra de negócio de unicidade para evitar duplicações[cite: 23, 79].
* **`dim_localidade`**:
    * Mapeia a estrutura acadêmica e física da instituição[cite: 26].
    * Armazena os campos `campus` e `curso`[cite: 28, 80].
    * A combinação de Campus e Curso deve ser única no banco[cite: 29, 80].
* **`dim_aluno`**:
    * Guarda a identificação do discente responsável pela resposta[cite: 31].
    * Contém o campo `identificador_aluno` (matrícula), que deve ser único e aceita fallbacks[cite: 33, 81, 82].
* **`dim_professor`**:
    * Guarda a identificação do docente[cite: 34].
    * Contém o campo `identificador_docente` (SIAPE), que também deve ser único e aceitar fallbacks[cite: 36, 83].
* **`dim_disciplina`**:
    * Amarra a matéria lecionada, a turma específica e o professor responsável (via chave estrangeira)[cite: 37, 40, 84].
    * O campo `codigo_turma` permite valores nulos (NULL) especificamente para avaliações discentes[cite: 84].
    * A combinação dos campos `nome_disciplina`, `codigo_turma` e referência do professor deve ser única[cite: 41, 85].
* **`dim_pergunta`**:
    * Atua como o dicionário completo das perguntas do sistema[cite: 12, 43].
    * Armazena o `codigo_planilha` (que deve ser único e exato ao do Excel), a `dimensao`, a `subdimensao` e o `publico_alvo` ("Discente" ou "Docente")[cite: 45, 46, 47, 48, 85].

### 4.2. Bloco 2: Tabelas de Fato (As Métricas)
As tabelas de fato registram os eventos isolados e são estruturas "magras"[cite: 14, 15]. Elas não guardam textos, contendo apenas valores numéricos de respostas e os IDs que apontam para o contexto nas tabelas de dimensão[cite: 15, 51].

* **Valores de Resposta:** O campo numérico final registrará notas que variam de 1 a 4, ou 0 e 1 para atividades.

* **`fact_avaliacao_discente`**:
    * Armazena cada resposta individual de um aluno a uma pergunta[cite: 52].
    * Possui chaves estrangeiras apontando para o período, localidade, aluno, disciplina e pergunta[cite: 54, 55, 57, 87].
    * O ID da disciplina pode receber um valor nulo (vazio) caso a pergunta se refira à infraestrutura geral do campus[cite: 56, 87].
    * Possui uma trava de segurança (UNIQUE) que combina período, aluno, disciplina e pergunta, garantindo que não haverá duplicidade de votos[cite: 87, 88].

* **`fact_avaliacao_docente`**:
    * Armazena as respostas das autoavaliações ou das avaliações institucionais preenchidas pelos professores[cite: 59].
    * Possui chaves estrangeiras apontando para o período, localidade, professor, disciplina e pergunta[cite: 61, 62, 88].
    * O ID da disciplina deve aceitar valores nulos (NULL) caso as perguntas possuam um escopo institucional sem vínculo com uma turma[cite: 64, 88].
    * Possui uma trava de segurança (UNIQUE) que combina período, professor, disciplina e pergunta contra duplicidades[cite: 89].

---