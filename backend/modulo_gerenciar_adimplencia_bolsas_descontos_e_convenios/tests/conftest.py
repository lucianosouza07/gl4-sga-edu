"""Fixtures isoladas de teste para Adimplência, Bolsas, Descontos e Convênios (SGA-37)."""

from pathlib import Path
import sys
from typing import Any
from fastapi.testclient import TestClient
import pytest

MODULE_DIR = Path(__file__).resolve().parent.parent
if str(MODULE_DIR) not in sys.path:
    sys.path.insert(0, str(MODULE_DIR))

from repository import AdimplenciaBeneficiosRepository, reset_repository_cache
from router import app
from security import criar_token_sessao


@pytest.fixture()
def db_repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> AdimplenciaBeneficiosRepository:
    """Cria banco SQLite isolado por teste com seeds representativos de todos os perfis e cenários."""
    db_file = tmp_path / "test_adimplencia.db"
    monkeypatch.setenv("SGA_ADIMPLENCIA_DB_PATH", str(db_file))
    monkeypatch.setenv("SGA_SESSION_SECRET", "segredo-teste-adimplencia-sga37")
    reset_repository_cache()

    repo = AdimplenciaBeneficiosRepository(db_path=str(db_file))
    with repo._conexao() as conn:
        # Usuários dos 5 perfis + segundo aluno + conta inativa
        conn.executemany(
            """
            INSERT INTO Usuario (id_usuario, login, senha_hash, perfil_RBAC, statusCONTA)
            VALUES (?, ?, ?, ?, ?)
            """,
            [
                (1, "admin@sga.edu.br", "hash_admin", 5, 1),
                (2, "financeiro@sga.edu.br", "hash_fin", 4, 1),
                (3, "secretaria@sga.edu.br", "hash_sec", 3, 1),
                (4, "professor@sga.edu.br", "hash_prof", 2, 1),
                (5, "aluno1@sga.edu.br", "hash_a1", 1, 1),
                (6, "aluno2@sga.edu.br", "hash_a2", 1, 1),
                (7, "ingressante@sga.edu.br", "hash_a3", 1, 1),
                (8, "inativo@sga.edu.br", "hash_inativo", 4, 0),
            ],
        )

        # Períodos letivos
        conn.executemany(
            """
            INSERT INTO PeriodoLetivo (id_periodo, codigo, ano, semestre, data_inicio, data_fim, status_periodo)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (1, "2026.1", 2026, 1, "2026-02-01", "2026-06-30", "ENCERRADO"),
                (2, "2026.2", 2026, 2, "2026-08-01", "2026-12-20", "EM_ANDAMENTO"),
                (3, "2027.1", 2027, 1, "2027-02-01", "2027-06-30", "ABERTO"),
            ],
        )

        # Alunos (com dados sensíveis preenchidos na tabela para provar que nunca vazam nas respostas)
        conn.executemany(
            """
            INSERT INTO Aluno (matricula, Usuario_id_usuario, nome, email, cpf, telefone, data_nascimento, status_academico, ira)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (2026001, 5, "Ana Clara Silva", "ana.silva@sga.edu.br", "11122233344", "71999990001", "2003-04-10", "ATIVO", 8.50),
                (2026002, 6, "Bruno Santos Lima", "bruno.lima@sga.edu.br", "55566677788", "71999990002", "2002-09-21", "ATIVO", 7.10),
                (2026003, 7, "Carla Souza Rocha", "carla.rocha@sga.edu.br", "99988877766", "71999990003", "2004-01-15", "ATIVO", 0.00),
            ],
        )

        # Contratos iniciais:
        # Contrato 1: Aluno 2026001 em 2026.1 -> ADIMPLENTE (R$ 6000.00 / 6 parcelas)
        # Contrato 2: Aluno 2026002 em 2026.1 -> INADIMPLENTE (R$ 6000.00 / 6 parcelas)
        conn.executemany(
            """
            INSERT INTO ContratoFinanceiro (
                id_contrato, numero_contrato, aluno_matricula, periodo_letivo_id,
                valor_semestral_bruto, quantidade_parcelas, situacao_adimplencia,
                assinado_em, justificativa_adimplencia, atualizado_em
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (1, "CTR-2026-1-001", 2026001, 1, "6000.00", 6, "ADIMPLENTE", "2026-01-15T10:00:00+00:00", None, "2026-01-15T10:00:00+00:00"),
                (2, "CTR-2026-1-002", 2026002, 1, "6000.00", 6, "INADIMPLENTE", "2026-01-16T10:00:00+00:00", None, "2026-01-16T10:00:00+00:00"),
            ],
        )

        # Benefícios iniciais no Contrato 1 (1 ativo de 25%, 1 inativo histórico de 15%)
        conn.executemany(
            """
            INSERT INTO BolsaDesconto (
                id_beneficio, contrato_id, tipo_beneficio, percentual_desconto,
                ativo, descricao, justificativa, criado_em, atualizado_em, desativado_em
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (1, 1, "BOLSA_ESTUDO", "25.00", 1, "Bolsa Mérito Acadêmico", "Desempenho superior a 8,5", "2026-01-15T10:05:00+00:00", "2026-01-15T10:05:00+00:00", None),
                (2, 1, "CONVENIO", "15.00", 0, "Convênio Empresa Alfa", "Encerramento do vínculo corporativo", "2026-01-15T10:06:00+00:00", "2026-03-01T10:00:00+00:00", "2026-03-01T10:00:00+00:00"),
            ],
        )

        # Cobranças (com linha digitável e payload Pix preenchidos para provar higienização LGPD/bancária)
        conn.executemany(
            """
            INSERT INTO CobrancaMensalidade (
                id_cobranca, nosso_numero, contrato_id, numero_parcela, competencia,
                valor_nominal, valor_desconto, valor_final, data_vencimento,
                linha_digitavel_boleto, payload_pix_copia_cola, status_cobranca
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                # Contrato 1: parcela 1 paga, parcela 2 pendente com vencimento 2026-08-10
                (1, "NN-0001", 1, 1, "2026-02", "1000.00", "250.00", "750.00", "2026-02-10", "34191.09008 63571.277308 71444.640008 1 99990000075000", "00020126360014br.gov.bcb.pix0114chave-secreta-1", "PAGA"),
                (2, "NN-0002", 1, 2, "2026-08", "1000.00", "250.00", "750.00", "2026-08-10", "34191.09008 63571.277308 71444.640008 1 99990000075001", "00020126360014br.gov.bcb.pix0114chave-secreta-2", "PENDENTE"),
                # Contrato 2: parcela 1 vencida em 2026-03-10 (PENDENTE vencida)
                (3, "NN-0003", 2, 1, "2026-03", "1000.00", "0.00", "1000.00", "2026-03-10", "34191.09008 63571.277308 71444.640008 1 99990000100000", "00020126360014br.gov.bcb.pix0114chave-secreta-3", "PENDENTE"),
            ],
        )

        # Pagamento conciliado da cobrança 1
        conn.execute(
            """
            INSERT INTO PagamentoConciliacao (
                id_pagamento, cobranca_id, identificador_transacao, meio_pagamento,
                valor_pago, data_pagamento, conciliado_automaticamente
            )
            VALUES (1, 1, 'TX-0001', 'PIX', '750.00', '2026-02-09T14:20:00+00:00', 1)
            """
        )

    yield repo
    reset_repository_cache()


@pytest.fixture()
def client(db_repo: AdimplenciaBeneficiosRepository) -> TestClient:
    return TestClient(app)


@pytest.fixture()
def headers_por_perfil(db_repo: AdimplenciaBeneficiosRepository) -> dict[str, dict[str, str]]:
    def _auth(uid: int, pid: int) -> dict[str, str]:
        return {"Authorization": f"Bearer {criar_token_sessao(uid, pid)}"}

    return {
        "admin": _auth(1, 5),
        "financeiro": _auth(2, 4),
        "secretaria": _auth(3, 3),
        "professor": _auth(4, 2),
        "aluno1": _auth(5, 1),
        "aluno2": _auth(6, 1),
        "ingressante": _auth(7, 1),
        "inativo": _auth(8, 4),
    }


def coletar_chaves_recursivas(objeto: Any) -> set[str]:
    """Extrai todas as chaves de dicionários aninhados para validação LGPD/bancária."""
    chaves: set[str] = set()
    if isinstance(objeto, dict):
        for k, v in objeto.items():
            chaves.add(str(k).lower())
            chaves.update(coletar_chaves_recursivas(v))
    elif isinstance(objeto, list):
        for item in objeto:
            chaves.update(coletar_chaves_recursivas(item))
    return chaves
