"""Suíte de testes unitários para o módulo Treinar as equipes e executar o Go-Live."""

import pytest

from modulo_treinar_as_equipes_e_executar_o_go_live import (
    AssistedOperationService,
    CategoriaChecklist,
    GoLiveBlockedError,
    GoLiveService,
    PerfilOperacional,
    SeveridadeIncidente,
    StatusCapacitacao,
    StatusChecklist,
    StatusGoLive,
    StatusIncidente,
    TrainingService,
)


def test_capacitacao_por_perfil_e_aptidao() -> None:
    service = TrainingService()
    trilha = service.criar_trilha(
        titulo="Diário de Classe Digital",
        perfil=PerfilOperacional.DOCENTE,
        obrigatoria=True,
        carga_horaria_minutos=90,
    )

    service.registrar_participacao(
        trilha_id=trilha.id,
        usuario_id="prof-1",
        perfil=PerfilOperacional.DOCENTE,
        status=StatusCapacitacao.CONCLUIDO,
    )
    service.registrar_participacao(
        trilha_id=trilha.id,
        usuario_id="prof-2",
        perfil=PerfilOperacional.DOCENTE,
        status=StatusCapacitacao.PENDENTE,
    )

    parcial = service.obter_prontidao_perfil(PerfilOperacional.DOCENTE)
    assert parcial.total == 2
    assert parcial.concluidos == 1
    assert parcial.percentual == 50.0
    assert parcial.apto is False

    service.registrar_participacao(
        trilha_id=trilha.id,
        usuario_id="prof-3",
        perfil=PerfilOperacional.DOCENTE,
        status=StatusCapacitacao.CONCLUIDO,
    )
    # Apenas prof-2 estava pendente; simulando conclusão em novo cenário limpo
    service_limpo = TrainingService()
    t2 = service_limpo.criar_trilha("Secretaria Acadêmica", PerfilOperacional.SECRETARIA)
    service_limpo.registrar_participacao(
        t2.id, "sec-1", PerfilOperacional.SECRETARIA, StatusCapacitacao.CONCLUIDO
    )
    pronto = service_limpo.obter_prontidao_perfil(PerfilOperacional.SECRETARIA)
    assert pronto.percentual == 100.0
    assert pronto.apto is True


def test_checklist_bloqueia_e_executa_golive() -> None:
    golive = GoLiveService()
    item_carga = golive.adicionar_item_checklist(
        CategoriaChecklist.CARGA_ESTRESSE,
        "Testes de carga aprovados",
        obrigatorio=True,
    )
    item_mig = golive.adicionar_item_checklist(
        CategoriaChecklist.MIGRACAO_DADOS,
        "Migração de dados legados validada",
        obrigatorio=True,
    )

    with pytest.raises(GoLiveBlockedError):
        golive.executar_golive("coord-1")

    golive.atualizar_item_checklist(
        item_carga.id, StatusChecklist.APROVADO, evidencia="Relatório OK", validado_por="qa-1"
    )
    golive.atualizar_item_checklist(
        item_mig.id, StatusChecklist.APROVADO, evidencia="Hash validado", validado_por="dba-1"
    )

    evento = golive.executar_golive("coord-1", emitir_comunicado=True)
    assert evento.status == StatusGoLive.EXECUTADO
    assert evento.comunicado_emitido is True
    assert evento.responsavel_autorizacao == "coord-1"
    assert evento.executado_em is not None


def test_operacao_assistida_bloqueia_com_critico_e_gera_relatorio() -> None:
    op = AssistedOperationService()
    inc = op.registrar_incidente(
        titulo="Erro ao emitir histórico",
        descricao="Timeout na geração de QR Code",
        severidade=SeveridadeIncidente.CRITICA,
        perfil_afetado=PerfilOperacional.SECRETARIA,
        responsavel="suporte-1",
    )

    with pytest.raises(GoLiveBlockedError):
        op.encerrar_operacao_assistida()

    op.atualizar_incidente(inc.id, StatusIncidente.RESOLVIDO, responsavel="suporte-1")
    relatorio = op.encerrar_operacao_assistida()
    assert relatorio.total_incidentes == 1
    assert relatorio.resolvidos == 1
    assert relatorio.pendentes_criticos == 0
    assert relatorio.estabilizado is True
