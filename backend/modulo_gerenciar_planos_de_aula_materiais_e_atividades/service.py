"""Regras de negócio para Planos de Aula, Materiais e Atividades (SGA-34)."""

from fastapi import HTTPException, status

try:
    from .repository import PlanosMateriaisRepository
    from .schemas import (
        EventoAuditoriaPlanoSaida,
        ListaAuditoriaPlanoSaida,
        ListaMateriaisSaida,
        MaterialAulaEntrada,
        MaterialAulaSaida,
        PERFIL_ALUNO,
        PERFIL_PROFESSOR,
        PlanoEnsinoEntrada,
        PlanoEnsinoSaida,
        RemocaoMaterialSaida,
        StatusPlanoEnsinoEnum,
    )
    from .security import UsuarioPlanoAutenticado
except ImportError:
    from repository import PlanosMateriaisRepository
    from schemas import (
        EventoAuditoriaPlanoSaida,
        ListaAuditoriaPlanoSaida,
        ListaMateriaisSaida,
        MaterialAulaEntrada,
        MaterialAulaSaida,
        PERFIL_ALUNO,
        PERFIL_PROFESSOR,
        PlanoEnsinoEntrada,
        PlanoEnsinoSaida,
        RemocaoMaterialSaida,
        StatusPlanoEnsinoEnum,
    )
    from security import UsuarioPlanoAutenticado


class PlanosMateriaisService:
    def __init__(self, repo: PlanosMateriaisRepository) -> None:
        self.repo = repo

    def _garantir_turma_e_acesso(
        self, turma_id: int, ator: UsuarioPlanoAutenticado, escrita: bool
    ) -> dict:
        turma = self.repo.buscar_turma_por_id(turma_id)
        if turma is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Turma {turma_id} não encontrada.")
        if ator.perfil_id == PERFIL_PROFESSOR:
            if turma.get("professor_id") != ator.professor_id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Docentes só podem acessar ou operar suas próprias turmas.",
                )
        elif ator.perfil_id == PERFIL_ALUNO:
            if escrita or ator.aluno_matricula is None or not self.repo.aluno_matriculado_na_turma(ator.aluno_matricula, turma_id):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Estudante sem matrícula ativa nesta turma ou sem permissão de escrita.",
                )
        return turma

    def salvar_plano(
        self, turma_id: int, entrada: PlanoEnsinoEntrada, ator: UsuarioPlanoAutenticado, ip_origem: str
    ) -> PlanoEnsinoSaida:
        self._garantir_turma_e_acesso(turma_id, ator, escrita=True)
        salvo = self.repo.salvar_plano_transacional(
            turma_id=turma_id,
            dados=entrada.model_dump(mode="json"),
            usuario_id=ator.usuario_id,
            ip_origem=ip_origem,
        )
        return PlanoEnsinoSaida(**salvo)

    def consultar_plano(self, turma_id: int, ator: UsuarioPlanoAutenticado) -> PlanoEnsinoSaida:
        self._garantir_turma_e_acesso(turma_id, ator, escrita=False)
        plano = self.repo.buscar_plano_por_turma(turma_id)
        if plano is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Plano de ensino não encontrado para esta turma.")
        if ator.perfil_id == PERFIL_ALUNO and plano["status_aprovacao"] == StatusPlanoEnsinoEnum.RASCUNHO.value:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Plano de ensino ainda não publicado.")
        return PlanoEnsinoSaida(**plano)

    def publicar_material(
        self, turma_id: int, entrada: MaterialAulaEntrada, ator: UsuarioPlanoAutenticado, ip_origem: str
    ) -> MaterialAulaSaida:
        self._garantir_turma_e_acesso(turma_id, ator, escrita=True)
        criado = self.repo.publicar_material_transacional(
            turma_id=turma_id,
            dados=entrada.model_dump(),
            usuario_id=ator.usuario_id,
            ip_origem=ip_origem,
        )
        return MaterialAulaSaida(**criado)

    def listar_materiais(self, turma_id: int, ator: UsuarioPlanoAutenticado) -> ListaMateriaisSaida:
        self._garantir_turma_e_acesso(turma_id, ator, escrita=False)
        itens = [MaterialAulaSaida(**m) for m in self.repo.listar_materiais_turma(turma_id)]
        return ListaMateriaisSaida(turma_id=turma_id, total=len(itens), materiais=itens)

    def atualizar_material(
        self, turma_id: int, material_id: int, entrada: MaterialAulaEntrada, ator: UsuarioPlanoAutenticado, ip_origem: str
    ) -> MaterialAulaSaida:
        self._garantir_turma_e_acesso(turma_id, ator, escrita=True)
        atualizado = self.repo.atualizar_material_transacional(
            turma_id=turma_id,
            material_id=material_id,
            dados=entrada.model_dump(),
            usuario_id=ator.usuario_id,
            ip_origem=ip_origem,
        )
        if atualizado is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Material não encontrado nesta turma.")
        return MaterialAulaSaida(**atualizado)

    def remover_material(
        self, turma_id: int, material_id: int, ator: UsuarioPlanoAutenticado, ip_origem: str
    ) -> RemocaoMaterialSaida:
        self._garantir_turma_e_acesso(turma_id, ator, escrita=True)
        removido = self.repo.remover_material_transacional(
            turma_id=turma_id,
            material_id=material_id,
            usuario_id=ator.usuario_id,
            ip_origem=ip_origem,
        )
        if not removido:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Material não encontrado nesta turma.")
        return RemocaoMaterialSaida(id_material=material_id, turma_id=turma_id, removido=True)

    def listar_auditoria(self, limite: int = 100) -> ListaAuditoriaPlanoSaida:
        eventos = [EventoAuditoriaPlanoSaida(**e) for e in self.repo.listar_auditoria(limite=limite)]
        return ListaAuditoriaPlanoSaida(total=len(eventos), eventos=eventos)
