import React, { useState, useEffect } from "react";
import Navbar from "./Navbar";
import Rodape from "./Rodape";
import TelaInicial from "./modulo_30_tela_inicial/TelaInicial";
import { DashboardPerfil } from "./modulo_30_tela_inicial/DashboardPerfil";
import CadastrarProfessor from "./modulo_34_cadastrar_professor/CadastrarProfessor";
import Login from "./Login";
import { PERFIS, PerfilId } from "./modulo_30_tela_inicial/perfisDados";
import { checarStatusBackend } from "./api";

export type Pagina = "home" | "professores" | "login";

export interface UsuarioLogado {
  nome: string;
  perfil: PerfilId;
  matricula: string;
}

/**
 * App — Orquestrador do Portal SGA-Edu
 * 1. Inicializa em estado NÃO autenticado (visitante público).
 * 2. Exibe tela inicial pública alinhada rigorosamente ao protótipo.
 * 3. O acesso se dá exclusivamente por matrícula e senha (registro define o perfil).
 * 4. Após o login, exibe o painel do perfil correspondente.
 */
const STORAGE_KEY = "sga_edu_usuario";

function lerUsuarioSalvo(): UsuarioLogado | null {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    return raw ? (JSON.parse(raw) as UsuarioLogado) : null;
  } catch {
    return null;
  }
}

const App: React.FC = () => {
  const [pagina, setPagina] = useState<Pagina>("home");
  const [usuarioLogado, setUsuarioLogado] = useState<UsuarioLogado | null>(lerUsuarioSalvo);
  const [isOnline, setIsOnline] = useState(false);
  const [statusTexto, setStatusTexto] = useState("Verificando...");

  // Verificação de conectividade com o backend FastAPI ao carregar a página
  useEffect(() => {
    checarStatusBackend().then(({ online, rotulo }) => {
      setIsOnline(online);
      setStatusTexto(rotulo);
    });
  }, []);

  function handleNavegar(destino: Pagina) {
    setPagina(destino);
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  function handleIrParaLogin() {
    setPagina("login");
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  function handleEfetuarLogin(perfil: PerfilId, usuario: string) {
    const configPerfil = PERFIS[perfil] || PERFIS.discente;
    const novoUsuario: UsuarioLogado = {
      nome: usuario || configPerfil.name,
      perfil: perfil,
      matricula: configPerfil.role,
    };
    setUsuarioLogado(novoUsuario);
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(novoUsuario));
    } catch {
      // ignora erro de storage
    }
    setPagina("home");
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  function handleLogout() {
    setUsuarioLogado(null);
    try {
      localStorage.removeItem(STORAGE_KEY);
    } catch {
      // ignora erro de storage
    }
    setPagina("home");
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  const isHomePublica = !usuarioLogado && pagina === "home";

  return (
    <div className={isHomePublica ? "app-shell home-public-theme" : "app-shell"}>
      {/* NAVBAR INSTITUCIONAL: exibida quando na Home pública ou no Cadastro de Professores */}
      {(!usuarioLogado || pagina === "professores") && pagina !== "login" && (
        <Navbar
          paginaAtual={pagina}
          onNavegar={handleNavegar}
          statusTexto={statusTexto}
          isOnline={isOnline}
          usuarioLogado={usuarioLogado}
          onLogout={handleLogout}
        />
      )}

      {/* ROTEAMENTO DE CONTEÚDO */}

      {/* 1. Página HOME */}
      {pagina === "home" && (
        <>
          {usuarioLogado ? (
            // Usuário autenticado: exibe o dashboard completo com sidebar e indicadores do perfil
            <DashboardPerfil
              perfilId={usuarioLogado.perfil}
              onNavegar={handleNavegar}
              onLogout={handleLogout}
            />
          ) : (
            // Usuário não autenticado: exibe a Home pública alinhada ao protótipo
            <TelaInicial
              onNavegar={handleNavegar}
              onIrParaLogin={handleIrParaLogin}
              isOnline={isOnline}
            />
          )}
        </>
      )}

      {/* 2. Página de Cadastro e Gestão de Professores (GL4-34 / SGA-16) - RBAC protegido */}
      {pagina === "professores" && (
        usuarioLogado && (usuarioLogado.perfil === "docente" || usuarioLogado.perfil === "colegiado" || usuarioLogado.perfil === "ti_suporte") ? (
          <CadastrarProfessor />
        ) : (
          <main style={{ padding: "40px 20px", textAlign: "center", minHeight: "60vh" }}>
            <div className="alerta alerta-erro" style={{ maxWidth: "500px", margin: "0 auto 20px" }}>
              Acesso Restrito: Seu perfil ({usuarioLogado ? usuarioLogado.perfil : "Visitante"}) não tem permissão para acessar o módulo de cadastro de professores.
            </div>
            <button className="btn btn-primario" onClick={() => handleNavegar("home")}>
              Voltar ao Início
            </button>
          </main>
        )
      )}

      {/* 3. Página de Login & Recuperação de Senha (SGA-13 / SGA-14) */}
      {pagina === "login" && (
        <Login
          onLogin={handleEfetuarLogin}
          onVoltar={() => handleNavegar("home")}
        />
      )}

      {/* RODAPÉ INSTITUCIONAL: exibido na Home pública e na página de Professores */}
      {(!usuarioLogado || pagina === "professores") && pagina !== "login" && (
        <Rodape comOndas />
      )}
    </div>
  );
};

export default App;
