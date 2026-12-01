"""Codificador QR Code ISO/IEC 18004 e gerador de PDF 1.4 em Python 3.11 puro (SGA-30).

Gera matrizes QR Code válidas (Byte mode, ECC nível M, Reed-Solomon GF(256), versões 1–10)
e arquivos PDF 1.4 binários completos com acentuação portuguesa (WinAnsiEncoding),
paginação automática e QR Code vetorial embutido, sem dependências externas.
"""

from typing import Any

# =============================================================================
# 1. CODIFICADOR QR CODE ISO/IEC 18004 (VERSÕES 1-10, ECC NÍVEL M)
# =============================================================================

# (total_codewords, data_codewords, ec_per_block, blocks_g1, data_g1, blocks_g2, data_g2)
_QR_M_SPECS: dict[int, tuple[int, int, int, int, int, int, int]] = {
    1: (26, 16, 10, 1, 16, 0, 0),
    2: (44, 28, 16, 1, 28, 0, 0),
    3: (70, 44, 26, 1, 44, 0, 0),
    4: (100, 64, 18, 2, 32, 0, 0),
    5: (134, 86, 24, 2, 43, 0, 0),
    6: (172, 108, 16, 4, 27, 0, 0),
    7: (196, 124, 18, 4, 31, 0, 0),
    8: (242, 154, 22, 2, 38, 2, 39),
    9: (292, 182, 22, 3, 36, 2, 37),
    10: (346, 216, 26, 4, 43, 1, 44),
}

_ALIGNMENT_CENTERS: dict[int, list[int]] = {
    1: [],
    2: [6, 18],
    3: [6, 22],
    4: [6, 26],
    5: [6, 30],
    6: [6, 34],
    7: [6, 22, 38],
    8: [6, 24, 42],
    9: [6, 26, 46],
    10: [6, 28, 50],
}

_VERSION_INFO_BITS: dict[int, int] = {
    7: 0x07C94,
    8: 0x085BC,
    9: 0x09A99,
    10: 0x0A4D3,
}

# Tabelas GF(256) com polinômio primitivo x^8 + x^4 + x^3 + x^2 + 1 (0x11D)
_GF_EXP = [0] * 512
_GF_LOG = [0] * 256
_val = 1
for _i in range(255):
    _GF_EXP[_i] = _val
    _GF_LOG[_val] = _i
    _val <<= 1
    if _val & 0x100:
        _val ^= 0x11D
for _i in range(255, 512):
    _GF_EXP[_i] = _GF_EXP[_i - 255]


def _gf_mul(a: int, b: int) -> int:
    if a == 0 or b == 0:
        return 0
    return _GF_EXP[_GF_LOG[a] + _GF_LOG[b]]


def _rs_generator_poly(degree: int) -> list[int]:
    poly = [1]
    for i in range(degree):
        next_poly = [0] * (len(poly) + 1)
        factor = _GF_EXP[i]
        for j, coef in enumerate(poly):
            next_poly[j] ^= coef
            next_poly[j + 1] ^= _gf_mul(coef, factor)
        poly = next_poly
    return poly


def _rs_encode(data: list[int], ec_count: int) -> list[int]:
    gen = _rs_generator_poly(ec_count)
    res = list(data) + [0] * ec_count
    for i in range(len(data)):
        coef = res[i]
        if coef != 0:
            for j in range(1, len(gen)):
                res[i + j] ^= _gf_mul(gen[j], coef)
    return res[len(data):]


def _escolher_versao_qr(num_bytes: int) -> int:
    for versao in range(1, 11):
        data_codewords = _QR_M_SPECS[versao][1]
        cc_bits = 8 if versao <= 9 else 16
        capacidade_bytes = (data_codewords * 8 - 4 - cc_bits) // 8
        if num_bytes <= capacidade_bytes:
            return versao
    raise ValueError("Conteúdo excede a capacidade suportada para QR Code (versões 1–10, ECC M).")


def _codificar_codewords_qr(payload: bytes, versao: int) -> list[int]:
    _, data_codewords, ec_per_block, b1, d1, b2, d2 = _QR_M_SPECS[versao]
    bits: list[int] = []

    def _append_bits(valor: int, largura: int) -> None:
        for shift in range(largura - 1, -1, -1):
            bits.append((valor >> shift) & 1)

    # Modo Byte (0100) + contador de bytes
    _append_bits(0b0100, 4)
    _append_bits(len(payload), 8 if versao <= 9 else 16)
    for byte in payload:
        _append_bits(byte, 8)

    total_data_bits = data_codewords * 8
    terminator_len = min(4, total_data_bits - len(bits))
    _append_bits(0, terminator_len)
    while len(bits) % 8 != 0:
        bits.append(0)

    data_bytes = [
        int("".join(str(b) for b in bits[i : i + 8]), 2)
        for i in range(0, len(bits), 8)
    ]
    pad_cycle = (0xEC, 0x11)
    pad_idx = 0
    while len(data_bytes) < data_codewords:
        data_bytes.append(pad_cycle[pad_idx % 2])
        pad_idx += 1

    # Divisão em blocos e geração de codewords Reed-Solomon
    data_blocks: list[list[int]] = []
    ec_blocks: list[list[int]] = []
    offset = 0
    for _ in range(b1):
        bloco = data_bytes[offset : offset + d1]
        offset += d1
        data_blocks.append(bloco)
        ec_blocks.append(_rs_encode(bloco, ec_per_block))
    for _ in range(b2):
        bloco = data_bytes[offset : offset + d2]
        offset += d2
        data_blocks.append(bloco)
        ec_blocks.append(_rs_encode(bloco, ec_per_block))

    # Intercalação (interleaving) conforme ISO/IEC 18004
    resultado: list[int] = []
    max_data_len = max(len(b) for b in data_blocks)
    for idx in range(max_data_len):
        for bloco in data_blocks:
            if idx < len(bloco):
                resultado.append(bloco[idx])
    for idx in range(ec_per_block):
        for ec in ec_blocks:
            resultado.append(ec[idx])
    return resultado


def _calcular_format_bits_m(mask_id: int) -> int:
    # EC Level M = 00 (2 bits) + mask_id (3 bits)
    data = (0b00 << 3) | mask_id
    rem = data << 10
    gen = 0b10100110111
    for bit in range(14, 9, -1):
        if rem & (1 << bit):
            rem ^= gen << (bit - 10)
    return ((data << 10) | rem) ^ 0x5412


def _mascara_ativa(mask_id: int, row: int, col: int) -> bool:
    if mask_id == 0:
        return (row + col) % 2 == 0
    if mask_id == 1:
        return row % 2 == 0
    if mask_id == 2:
        return col % 3 == 0
    if mask_id == 3:
        return (row + col) % 3 == 0
    if mask_id == 4:
        return ((row // 2) + (col // 3)) % 2 == 0
    if mask_id == 5:
        return ((row * col) % 2) + ((row * col) % 3) == 0
    if mask_id == 6:
        return (((row * col) % 2) + ((row * col) % 3)) % 2 == 0
    return (((row + col) % 2) + ((row * col) % 3)) % 2 == 0


def _avaliar_penalidade_qr(matriz: list[list[bool]]) -> int:
    size = len(matriz)
    penalidade = 0

    # Regra 1: sequências >= 5 módulos iguais por linha e coluna
    for r in range(size):
        run_len = 1
        for c in range(1, size):
            if matriz[r][c] == matriz[r][c - 1]:
                run_len += 1
            else:
                if run_len >= 5:
                    penalidade += 3 + (run_len - 5)
                run_len = 1
        if run_len >= 5:
            penalidade += 3 + (run_len - 5)

    for c in range(size):
        run_len = 1
        for r in range(1, size):
            if matriz[r][c] == matriz[r - 1][c]:
                run_len += 1
            else:
                if run_len >= 5:
                    penalidade += 3 + (run_len - 5)
                run_len = 1
        if run_len >= 5:
            penalidade += 3 + (run_len - 5)

    # Regra 2: blocos 2x2 da mesma cor
    for r in range(size - 1):
        for c in range(size - 1):
            cor = matriz[r][c]
            if cor == matriz[r][c + 1] == matriz[r + 1][c] == matriz[r + 1][c + 1]:
                penalidade += 3

    # Regra 4: equilíbrio escuro/claro
    escuros = sum(1 for row in matriz for cell in row if cell)
    percentual = (escuros * 100) / (size * size)
    penalidade += int(abs(percentual - 50) // 5) * 10
    return penalidade


def gerar_matriz_qrcode(texto: str) -> list[list[bool]]:
    """Codifica um texto UTF-8 em uma matriz booleana QR Code padrão ISO/IEC 18004 (ECC M)."""
    payload = texto.encode("utf-8")
    versao = _escolher_versao_qr(len(payload))
    size = 17 + 4 * versao
    codewords = _codificar_codewords_qr(payload, versao)

    # Reserva de módulos funcionais
    is_func = [[False] * size for _ in range(size)]
    base = [[False] * size for _ in range(size)]

    def _set_func(r: int, c: int, val: bool) -> None:
        if 0 <= r < size and 0 <= c < size:
            base[r][c] = val
            is_func[r][c] = True

    # Finder patterns (7x7) + separadores (1 módulo)
    for top, left in ((0, 0), (0, size - 7), (size - 7, 0)):
        for dr in range(-1, 8):
            for dc in range(-1, 8):
                r, c = top + dr, left + dc
                if 0 <= r < size and 0 <= c < size:
                    dentro_7 = 0 <= dr <= 6 and 0 <= dc <= 6
                    escuro = dentro_7 and (
                        dr in (0, 6)
                        or dc in (0, 6)
                        or (2 <= dr <= 4 and 2 <= dc <= 4)
                    )
                    _set_func(r, c, escuro)

    # Timing patterns
    for i in range(8, size - 8):
        _set_func(6, i, i % 2 == 0)
        _set_func(i, 6, i % 2 == 0)

    # Alignment patterns
    centros = _ALIGNMENT_CENTERS[versao]
    for cy in centros:
        for cx in centros:
            if is_func[cy][cx]:
                continue
            for dr in range(-2, 3):
                for dc in range(-2, 3):
                    escuro = max(abs(dr), abs(dc)) != 1
                    _set_func(cy + dr, cx + dc, escuro)

    # Dark module obrigatório
    _set_func(4 * versao + 9, 8, True)

    # Reserva das áreas de informação de formato
    for i in range(9):
        if i != 6:
            is_func[8][i] = True
            is_func[i][8] = True
    for i in range(size - 8, size):
        is_func[8][i] = True
    for i in range(size - 7, size):
        is_func[i][8] = True

    # Informação de versão (versões 7-10)
    if versao in _VERSION_INFO_BITS:
        vbits = _VERSION_INFO_BITS[versao]
        for i in range(18):
            bit = bool((vbits >> i) & 1)
            r = i // 3
            c = size - 11 + (i % 3)
            _set_func(r, c, bit)
            _set_func(c, r, bit)

    # Preenchimento dos bits de dados em zigue-zague
    data_bits: list[bool] = []
    for cw in codewords:
        for shift in range(7, -1, -1):
            data_bits.append(bool((cw >> shift) & 1))

    bit_idx = 0
    subindo = True
    col = size - 1
    while col > 0:
        if col == 6:
            col -= 1
        linhas = range(size - 1, -1, -1) if subindo else range(size)
        for row in linhas:
            for c_offset in (0, -1):
                c = col + c_offset
                if not is_func[row][c]:
                    val = data_bits[bit_idx] if bit_idx < len(data_bits) else False
                    base[row][c] = val
                    bit_idx += 1
        subindo = not subindo
        col -= 2

    def _aplicar_mascara(mask_id: int) -> list[list[bool]]:
        m = [row[:] for row in base]
        for r in range(size):
            for c in range(size):
                if not is_func[r][c] and _mascara_ativa(mask_id, r, c):
                    m[r][c] = not m[r][c]

        fmt = _calcular_format_bits_m(mask_id)
        # Posição 1 (canto superior esquerdo)
        coords_1 = [
            (8, 0), (8, 1), (8, 2), (8, 3), (8, 4), (8, 5), (8, 7), (8, 8),
            (7, 8), (5, 8), (4, 8), (3, 8), (2, 8), (1, 8), (0, 8),
        ]
        # Posição 2 (superior direito + inferior esquerdo)
        coords_2 = [
            (size - 1, 8), (size - 2, 8), (size - 3, 8), (size - 4, 8),
            (size - 5, 8), (size - 6, 8), (size - 7, 8),
            (8, size - 8), (8, size - 7), (8, size - 6), (8, size - 5),
            (8, size - 4), (8, size - 3), (8, size - 2), (8, size - 1),
        ]
        for idx in range(15):
            bit = bool((fmt >> (14 - idx)) & 1)
            r1, c1 = coords_1[idx]
            r2, c2 = coords_2[idx]
            m[r1][c1] = bit
            m[r2][c2] = bit
        return m

    melhor_matriz: list[list[bool]] | None = None
    menor_penalidade = 10**9
    for mask_id in range(8):
        candidata = _aplicar_mascara(mask_id)
        pen = _avaliar_penalidade_qr(candidata)
        if pen < menor_penalidade:
            menor_penalidade = pen
            melhor_matriz = candidata

    assert melhor_matriz is not None
    return melhor_matriz


# =============================================================================
# 2. MOTOR GERADOR DE PDF 1.4 COM QR CODE VETORIAL EM PYTHON PURO
# =============================================================================

_PAGE_WIDTH = 595.28   # A4 pt
_PAGE_HEIGHT = 841.89  # A4 pt
_MARGIN_X = 42.0


def _escape_pdf_text(texto: str) -> str:
    """Codifica texto em WinAnsiEncoding (CP1252) com escape seguro para strings PDF."""
    raw = texto.encode("cp1252", errors="replace")
    partes: list[str] = []
    for byte in raw:
        if byte in (0x28, 0x29, 0x5C):  # '(', ')', '\\'
            partes.append("\\" + chr(byte))
        elif 0x20 <= byte <= 0x7E:
            partes.append(chr(byte))
        else:
            partes.append(f"\\{byte:03o}")
    return "".join(partes)


def _quebrar_linha(texto: str, largura_max_chars: int) -> list[str]:
    palavras = texto.split()
    if not palavras:
        return [""]
    linhas: list[str] = []
    atual = palavras[0]
    for palavra in palavras[1:]:
        if len(atual) + 1 + len(palavra) <= largura_max_chars:
            atual = f"{atual} {palavra}"
        else:
            linhas.append(atual)
            atual = palavra
    linhas.append(atual)
    return linhas


def _comandos_qrcode_pdf(
    matriz: list[list[bool]],
    x_origem: float,
    y_base: float,
    tamanho_pt: float,
) -> list[str]:
    """Gera comandos gráficos vetoriais PDF para desenhar o QR Code com quiet zone."""
    modulos = len(matriz)
    quiet = 2
    total = modulos + 2 * quiet
    escala = tamanho_pt / total
    cmds = [
        "q",
        "1 1 1 rg",
        f"{x_origem:.2f} {y_base:.2f} {tamanho_pt:.2f} {tamanho_pt:.2f} re f",
        "0 0 0 rg",
    ]
    for r, linha in enumerate(matriz):
        for c, escuro in enumerate(linha):
            if escuro:
                rx = x_origem + (c + quiet) * escala
                ry = y_base + (total - 1 - (r + quiet)) * escala
                cmds.append(f"{rx:.2f} {ry:.2f} {escala:.2f} {escala:.2f} re f")
    cmds.append("Q")
    return cmds


class _ConstrutorPDF:
    """Construtor mínimo e aderente à especificação PDF 1.4 com suporte multipágina."""

    def __init__(self, titulo_documento: str) -> None:
        self._titulo = titulo_documento
        self._paginas: list[list[str]] = []
        self._cmds_atual: list[str] = []
        self._y = _PAGE_HEIGHT - 50.0
        self.nova_pagina()

    def nova_pagina(self) -> None:
        self._cmds_atual = []
        self._paginas.append(self._cmds_atual)
        self._y = _PAGE_HEIGHT - 46.0
        # Cabeçalho institucional
        self._cmds_atual.extend([
            "q",
            "0.10 0.24 0.44 rg",
            f"{_MARGIN_X:.2f} {_PAGE_HEIGHT - 78.0:.2f} {_PAGE_WIDTH - 2 * _MARGIN_X:.2f} 44.00 re f",
            "Q",
        ])
        self.texto(
            "SGA-EDU | SISTEMA DE GESTÃO ACADÊMICA DO ENSINO SUPERIOR",
            _MARGIN_X + 12.0,
            _PAGE_HEIGHT - 51.0,
            tamanho=11.0,
            negrito=True,
            cor=(1.0, 1.0, 1.0),
        )
        self.texto(
            self._titulo,
            _MARGIN_X + 12.0,
            _PAGE_HEIGHT - 68.0,
            tamanho=9.5,
            negrito=False,
            cor=(0.90, 0.94, 1.0),
        )
        self._y = _PAGE_HEIGHT - 98.0

    def garantir_espaco(self, altura_necessaria: float) -> None:
        if self._y - altura_necessaria < 68.0:
            self.nova_pagina()

    def texto(
        self,
        conteudo: str,
        x: float,
        y: float,
        tamanho: float = 9.5,
        negrito: bool = False,
        cor: tuple[float, float, float] = (0.12, 0.14, 0.18),
    ) -> None:
        fonte = "F2" if negrito else "F1"
        r, g, b = cor
        escapado = _escape_pdf_text(conteudo)
        self._cmds_atual.append(
            f"BT /{fonte} {tamanho:.1f} Tf {r:.2f} {g:.2f} {b:.2f} rg 1 0 0 1 {x:.2f} {y:.2f} Tm ({escapado}) Tj ET"
        )

    def linha_horizontal(self, y: float) -> None:
        self._cmds_atual.append(
            f"q 0.78 0.82 0.88 RG 0.7 w {_MARGIN_X:.2f} {y:.2f} m {_PAGE_WIDTH - _MARGIN_X:.2f} {y:.2f} l S Q"
        )

    def secao(self, titulo: str) -> None:
        self.garantir_espaco(28.0)
        self._y -= 6.0
        self.texto(titulo.upper(), _MARGIN_X, self._y, tamanho=10.0, negrito=True, cor=(0.10, 0.24, 0.44))
        self._y -= 5.0
        self.linha_horizontal(self._y)
        self._y -= 13.0

    def paragrafo(self, conteudo: str, largura_chars: int = 92, tamanho: float = 9.5, negrito: bool = False) -> None:
        for linha in _quebrar_linha(conteudo, largura_chars):
            self.garantir_espaco(15.0)
            self.texto(linha, _MARGIN_X, self._y, tamanho=tamanho, negrito=negrito)
            self._y -= 13.5

    def bloco_autenticidade_qrcode(
        self,
        codigo_verificacao: str,
        hash_sha256: str,
        url_validacao: str,
        emitido_em: str,
        portaria_referencia: str,
    ) -> None:
        self.garantir_espaco(118.0)
        self._y -= 8.0
        altura_box = 104.0
        y_box = self._y - altura_box
        largura_box = _PAGE_WIDTH - 2 * _MARGIN_X

        self._cmds_atual.extend([
            "q",
            "0.96 0.97 0.99 rg",
            "0.75 0.80 0.88 RG 0.8 w",
            f"{_MARGIN_X:.2f} {y_box:.2f} {largura_box:.2f} {altura_box:.2f} re B",
            "Q",
        ])

        matriz_qr = gerar_matriz_qrcode(url_validacao)
        tamanho_qr = 88.0
        x_qr = _MARGIN_X + 8.0
        y_qr = y_box + 8.0
        self._cmds_atual.extend(_comandos_qrcode_pdf(matriz_qr, x_qr, y_qr, tamanho_qr))

        x_info = x_qr + tamanho_qr + 14.0
        y_txt = y_box + altura_box - 16.0
        self.texto(
            "AUTENTICIDADE DIGITAL E VERIFICAÇÃO PÚBLICA (QR CODE)",
            x_info,
            y_txt,
            tamanho=9.0,
            negrito=True,
            cor=(0.10, 0.24, 0.44),
        )
        y_txt -= 14.0
        self.texto(f"Código verificador: {codigo_verificacao}", x_info, y_txt, tamanho=8.5, negrito=True)
        y_txt -= 12.5
        self.texto(f"Carimbo do tempo (UTC): {emitido_em}", x_info, y_txt, tamanho=8.2)
        y_txt -= 12.5
        self.texto(f"Custódia MEC: {portaria_referencia} (Acervo Acadêmico Digital)", x_info, y_txt, tamanho=8.2)
        y_txt -= 12.5
        self.texto(f"Hash SHA-256: {hash_sha256[:36]}", x_info, y_txt, tamanho=7.8)
        y_txt -= 11.0
        self.texto(f"              {hash_sha256[36:]}", x_info, y_txt, tamanho=7.8)
        y_txt -= 12.5
        url_exibicao = url_validacao if len(url_validacao) <= 78 else url_validacao[:75] + "..."
        self.texto(f"Validação pública: {url_exibicao}", x_info, y_txt, tamanho=7.8, cor=(0.15, 0.30, 0.55))

        self._y = y_box - 10.0

    def finalizar(self) -> bytes:
        """Serializa todas as páginas em um binário PDF 1.4 com tabela xref exata."""
        total_paginas = len(self._paginas)
        for idx, cmds in enumerate(self._paginas, start=1):
            rodape = _escape_pdf_text(f"SGA-Edu — Documento eletrônico autêntico | Página {idx} de {total_paginas}")
            cmds.append(
                f"BT /F1 8.0 Tf 0.42 0.46 0.52 rg 1 0 0 1 {_MARGIN_X:.2f} 24.00 Tm ({rodape}) Tj ET"
            )

        # Objetos:
        # 1: Catalog, 2: Pages, 3: Font Helvetica (WinAnsi), 4: Font Helvetica-Bold (WinAnsi)
        # Para cada página i: (5 + 2*i) = Page, (6 + 2*i) = Contents stream
        objetos: list[bytes] = []
        kids_refs = " ".join(f"{5 + 2 * i} 0 R" for i in range(total_paginas))

        objetos.append(b"<< /Type /Catalog /Pages 2 0 R >>")
        objetos.append(f"<< /Type /Pages /Kids [{kids_refs}] /Count {total_paginas} >>".encode("ascii"))
        objetos.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
        objetos.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>")

        for i, cmds in enumerate(self._paginas):
            page_obj_num = 5 + 2 * i
            content_obj_num = 6 + 2 * i
            stream_bytes = ("\n".join(cmds) + "\n").encode("ascii")
            page_dict = (
                f"<< /Type /Page /Parent 2 0 R "
                f"/MediaBox [0 0 {_PAGE_WIDTH:.2f} {_PAGE_HEIGHT:.2f}] "
                f"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> "
                f"/Contents {content_obj_num} 0 R >>"
            ).encode("ascii")
            content_obj = (
                f"<< /Length {len(stream_bytes)} >>\nstream\n".encode("ascii")
                + stream_bytes
                + b"endstream"
            )
            assert page_obj_num == len(objetos) + 1
            objetos.append(page_dict)
            objetos.append(content_obj)

        saida = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
        offsets: list[int] = [0]
        for num, corpo in enumerate(objetos, start=1):
            offsets.append(len(saida))
            saida.extend(f"{num} 0 obj\n".encode("ascii"))
            saida.extend(corpo)
            saida.extend(b"\nendobj\n")

        xref_offset = len(saida)
        saida.extend(f"xref\n0 {len(objetos) + 1}\n".encode("ascii"))
        saida.extend(b"0000000000 65535 f \n")
        for off in offsets[1:]:
            saida.extend(f"{off:010d} 00000 n \n".encode("ascii"))

        saida.extend(
            (
                f"trailer\n<< /Size {len(objetos) + 1} /Root 1 0 R >>\n"
                f"startxref\n{xref_offset}\n%%EOF\n"
            ).encode("ascii")
        )
        return bytes(saida)


def gerar_pdf_historico_escolar(
    conteudo: dict[str, Any],
    codigo_verificacao: str,
    hash_sha256: str,
    url_validacao: str,
    emitido_em: str,
    portaria_referencia: str,
) -> bytes:
    """Gera PDF 1.4 do Histórico Escolar (completo ou parcial) com QR Code vetorial."""
    escopo = conteudo.get("escopo_referencia", "COMPLETO")
    subtitulo = (
        "HISTÓRICO ESCOLAR DIGITAL — COMPLETO"
        if escopo == "COMPLETO"
        else f"HISTÓRICO ESCOLAR DIGITAL — PARCIAL ({escopo})"
    )
    pdf = _ConstrutorPDF(subtitulo)

    discente = conteudo["discente"]
    curso = conteudo["curso"]
    resumo = conteudo["resumo_academico"]
    disciplinas: list[dict[str, Any]] = conteudo["disciplinas"]

    pdf.secao("Identificação do Discente e Curso")
    pdf.paragrafo(
        f"Discente: {discente['nome']}  |  Matrícula: {discente['matricula']}  |  "
        f"Situação Acadêmica: {discente['status_academico']}"
    )
    pdf.paragrafo(
        f"Curso: {curso['nome']} ({curso['grau_academico']} - {curso['modalidade']})  |  "
        f"Código MEC: {curso['codigo_mec']}  |  Matriz: {curso.get('codigo_matriz', 'N/D')}"
    )

    pdf.secao("Resumo do Desempenho e Integralização")
    pdf.paragrafo(
        f"IRA (Índice de Rendimento Acadêmico): {resumo['ira']:.2f}  |  "
        f"Carga Horária Integralizada: {resumo['carga_horaria_integralizada']}h / {resumo['carga_horaria_minima']}h "
        f"({resumo['percentual_integralizacao']:.2f}%)"
    )
    pdf.paragrafo(
        f"Disciplinas no histórico: {resumo['total_disciplinas']}  |  "
        f"Aprovadas/Aproveitadas: {resumo['disciplinas_aprovadas']}  |  "
        f"Em curso: {resumo['disciplinas_em_curso']}"
    )

    pdf.secao("Componentes Curriculares")
    if not disciplinas:
        pdf.paragrafo(
            "Nenhum componente curricular registrado para o recorte solicitado até a data de emissão."
        )
    else:
        pdf.garantir_espaco(20.0)
        pdf.texto("PERÍODO", _MARGIN_X, pdf._y, tamanho=8.2, negrito=True)
        pdf.texto("CÓDIGO", _MARGIN_X + 48.0, pdf._y, tamanho=8.2, negrito=True)
        pdf.texto("DISCIPLINA", _MARGIN_X + 102.0, pdf._y, tamanho=8.2, negrito=True)
        pdf.texto("CH", _MARGIN_X + 310.0, pdf._y, tamanho=8.2, negrito=True)
        pdf.texto("MÉDIA", _MARGIN_X + 340.0, pdf._y, tamanho=8.2, negrito=True)
        pdf.texto("FREQ.", _MARGIN_X + 382.0, pdf._y, tamanho=8.2, negrito=True)
        pdf.texto("SITUAÇÃO", _MARGIN_X + 426.0, pdf._y, tamanho=8.2, negrito=True)
        pdf._y -= 5.0
        pdf.linha_horizontal(pdf._y)
        pdf._y -= 12.0

        for item in disciplinas:
            pdf.garantir_espaco(16.0)
            nome_curto = item["nome_disciplina"][:36]
            media_str = f"{item['media_final']:.2f}" if item["media_final"] is not None else "--"
            freq_str = f"{item['percentual_frequencia']:.1f}%"
            pdf.texto(str(item["periodo_letivo"]), _MARGIN_X, pdf._y, tamanho=8.0)
            pdf.texto(str(item["codigo_disciplina"]), _MARGIN_X + 48.0, pdf._y, tamanho=8.0)
            pdf.texto(nome_curto, _MARGIN_X + 102.0, pdf._y, tamanho=8.0)
            pdf.texto(f"{item['carga_horaria']}h", _MARGIN_X + 310.0, pdf._y, tamanho=8.0)
            pdf.texto(media_str, _MARGIN_X + 340.0, pdf._y, tamanho=8.0)
            pdf.texto(freq_str, _MARGIN_X + 382.0, pdf._y, tamanho=8.0)
            pdf.texto(str(item["situacao"])[:18], _MARGIN_X + 426.0, pdf._y, tamanho=8.0)
            pdf._y -= 13.0

    if conteudo.get("observacoes"):
        pdf.secao("Observações Institucionais")
        pdf.paragrafo(str(conteudo["observacoes"]))

    pdf.bloco_autenticidade_qrcode(
        codigo_verificacao=codigo_verificacao,
        hash_sha256=hash_sha256,
        url_validacao=url_validacao,
        emitido_em=emitido_em,
        portaria_referencia=portaria_referencia,
    )
    return pdf.finalizar()


def gerar_pdf_declaracao(
    conteudo: dict[str, Any],
    codigo_verificacao: str,
    hash_sha256: str,
    url_validacao: str,
    emitido_em: str,
    portaria_referencia: str,
) -> bytes:
    """Gera PDF 1.4 de Atestado de Matrícula ou Declaração Acadêmica com QR Code vetorial."""
    tipo = conteudo["tipo_documento"]
    titulos = {
        "ATESTADO_MATRICULA": "ATESTADO OFICIAL DE MATRÍCULA",
        "DECLARACAO_SITUACAO_ACADEMICA": "DECLARAÇÃO DE SITUAÇÃO ACADÊMICA",
        "DECLARACAO_INTEGRALIZACAO": "DECLARAÇÃO DE INTEGRALIZAÇÃO CURRICULAR",
    }
    pdf = _ConstrutorPDF(titulos.get(tipo, "DECLARAÇÃO ACADÊMICA DIGITAL"))

    discente = conteudo["discente"]
    curso = conteudo["curso"]

    pdf.secao("Dados do Discente")
    pdf.paragrafo(
        f"Discente: {discente['nome']}  |  Matrícula: {discente['matricula']}  |  "
        f"Status Acadêmico: {discente['status_academico']}"
    )
    pdf.paragrafo(
        f"Curso: {curso['nome']} ({curso['grau_academico']} - {curso['modalidade']})  |  "
        f"Código MEC: {curso['codigo_mec']}"
    )

    pdf.secao("Texto Declaratório")
    pdf.paragrafo(str(conteudo["texto_declaratorio"]), largura_chars=90, tamanho=10.0)

    if conteudo.get("finalidade"):
        pdf.paragrafo(f"Finalidade declarada: {conteudo['finalidade']}", tamanho=9.2, negrito=True)

    disciplinas_periodo = conteudo.get("disciplinas_periodo") or []
    if disciplinas_periodo:
        pdf.secao(f"Disciplinas Matriculadas no Período {conteudo.get('periodo_letivo', '')}")
        for disc in disciplinas_periodo:
            pdf.paragrafo(
                f"- {disc['codigo_disciplina']} — {disc['nome_disciplina']} "
                f"({disc['carga_horaria']}h | Turma: {disc['codigo_turma']} | Turno: {disc['turno']})",
                tamanho=8.8,
            )

    resumo = conteudo.get("resumo_academico")
    if resumo and tipo == "DECLARACAO_INTEGRALIZACAO":
        pdf.secao("Indicadores de Integralização")
        provavel_txt = "SIM" if resumo["provavel_concluinte"] else "NÃO"
        pdf.paragrafo(
            f"Carga Horária Integralizada: {resumo['carga_horaria_integralizada']}h de "
            f"{resumo['carga_horaria_minima']}h ({resumo['percentual_integralizacao']:.2f}%)  |  "
            f"IRA: {resumo['ira']:.2f}  |  Provável Concluinte: {provavel_txt}"
        )

    pdf.bloco_autenticidade_qrcode(
        codigo_verificacao=codigo_verificacao,
        hash_sha256=hash_sha256,
        url_validacao=url_validacao,
        emitido_em=emitido_em,
        portaria_referencia=portaria_referencia,
    )
    return pdf.finalizar()
