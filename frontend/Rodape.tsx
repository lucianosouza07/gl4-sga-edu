import React from "react";

export interface RodapeProps {
  /** Ativa a transição orgânica em ondas duplas e a paleta vinho/rosé da tela principal. */
  comOndas?: boolean;
}

const Rodape: React.FC<RodapeProps> = ({ comOndas = true }) => {
  const ano = new Date().getFullYear();

  return (
    <footer
      className={
        comOndas
          ? "rodape-institucional rodape-institucional--ondas"
          : "rodape-institucional"
      }
      role="contentinfo"
    >
      {comOndas && (
        <div className="rodape-ondas" aria-hidden="true">
          <svg
            viewBox="0 0 1440 76"
            preserveAspectRatio="none"
            fill="none"
            focusable="false"
          >
            <path
              d="M0,42 C180,10 360,54 570,36 C780,18 980,4 1190,20 C1310,29 1385,34 1440,30 L1440,76 L0,76 Z"
              fill="var(--home-footer-wave, #EED8DA)"
            />
            <path
              d="M0,56 C160,30 330,44 520,56 C720,68 920,24 1140,32 C1280,37 1370,52 1440,48 L1440,76 L0,76 Z"
              fill="var(--home-footer-bg, #74283C)"
            />
          </svg>
        </div>
      )}

      <div className="rodape-conteudo">
        <div className="rodape-inner">
          <div>
            <strong className="rodape-marca">SGA-Edu</strong> · Sistema Integrado de Gestão Acadêmica do Ensino Superior
            <div className="rodape-subtitulo">
              Universidade do Estado da Bahia — Campus II (Alagoinhas) · Semestre Letivo 2026.2
            </div>
          </div>

          <div className="rodape-meta">
            <span>© {ano} SGA-Edu · Sprint 01 (SGA-10 a SGA-17)</span>
            <div className="rodape-sprint-ref">
              GL4-30 (Tela Inicial) &amp; GL4-34 (Professores)
            </div>
          </div>
        </div>
      </div>
    </footer>
  );
};

export default Rodape;
