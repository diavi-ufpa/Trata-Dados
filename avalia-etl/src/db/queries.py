SELECT_LOCALIDADES = """
SELECT campus, curso
FROM dim_localidade;
"""

SELECT_DISCIPLINAS = """
SELECT nome_disciplina
FROM dim_disciplina;
"""

SELECT_PERGUNTAS = """
SELECT codigo_planilha
FROM dim_pergunta
WHERE publico_alvo = 'DISCENTE';
"""

UPSERT_PERIODO = """
INSERT INTO dim_periodo (ano_semestre)
VALUES (%s)
ON CONFLICT (ano_semestre)
DO UPDATE SET ano_semestre = EXCLUDED.ano_semestre
RETURNING id_periodo;
"""

UPSERT_LOCALIDADE = """
INSERT INTO dim_localidade (campus, curso)
VALUES (%s, %s)
ON CONFLICT (campus, curso)
DO UPDATE SET
    campus = EXCLUDED.campus,
    curso = EXCLUDED.curso
RETURNING id_localidade;
"""

UPSERT_ALUNO = """
INSERT INTO dim_aluno (identificador_aluno)
VALUES (%s)
ON CONFLICT (identificador_aluno)
DO UPDATE SET identificador_aluno = EXCLUDED.identificador_aluno
RETURNING id_aluno;
"""

UPSERT_PROFESSOR = """
INSERT INTO dim_professor (identificador_docente)
VALUES (%s)
ON CONFLICT (identificador_docente)
DO UPDATE SET identificador_docente = EXCLUDED.identificador_docente
RETURNING id_professor;
"""

UPSERT_DISCIPLINA = """
INSERT INTO dim_disciplina (nome_disciplina, codigo_turma, id_professor)
VALUES (%s, %s, %s)
ON CONFLICT (nome_disciplina, codigo_turma, id_professor)
DO UPDATE SET nome_disciplina = EXCLUDED.nome_disciplina
RETURNING id_disciplina;
"""

UPSERT_PERGUNTA = """
INSERT INTO dim_pergunta (codigo_planilha, dimensao, subdimensao, publico_alvo)
VALUES (%s, %s, %s, %s)
ON CONFLICT (codigo_planilha)
DO UPDATE SET
    dimensao = EXCLUDED.dimensao,
    subdimensao = EXCLUDED.subdimensao,
    publico_alvo = EXCLUDED.publico_alvo
RETURNING id_pergunta;
"""

INSERT_FACT_DISCENTE = """
INSERT INTO fact_avaliacao_discente (
    id_periodo,
    id_localidade,
    id_aluno,
    id_disciplina,
    id_pergunta,
    valor_resposta
)
VALUES %s
ON CONFLICT (id_periodo, id_aluno, id_disciplina, id_pergunta)
DO NOTHING;
"""
