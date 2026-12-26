# -*- coding: utf-8 -*-
"""Gera legendas .ass com destaque colorido palavra por palavra (estilo cortes/TikTok)."""
from __future__ import annotations

import re
from pathlib import Path

# --------------------------------------------------------------- paletas ----

ESTILOS = {
    # Estilo do video de referencia (@cortesdevar): legenda branca em caixa alta,
    # a palavra que esta sendo falada fica verde-limao, sublinhada, e maior.
    "referencia": {
        "descricao": "Igual ao video de referencia: branco, palavra falada em VERDE com sublinhado",
        "fonte": "Archivo Black",
        "tamanho_pct": 0.055,
        "contorno_pct": 0.0060,
        "sombra_pct": 0.0028,
        "cor_base": ["&H00FFFFFF"],
        "cor_ativa": "&H0027F503",
        "sublinhar_ativa": True,
        "maiusculas": True,
        "espacamento": 0.5,
        "caixa_alta_fundo": None,
        "margem_pct": 0.21,
        "pop": True,
    },
    "arcoiris": {
        "descricao": "Palavras em cores alternadas (amarelo/verde/ciano/rosa), palavra falada em branco",
        "fonte": "Anton",
        "tamanho_pct": 0.052,          # fracao da altura do video
        "contorno_pct": 0.0075,
        "sombra_pct": 0.0035,
        "cor_base": ["&H0032E6FF", "&H004BE600", "&H00F0D040", "&H00B469FF", "&H0000C8FF"],
        "cor_ativa": "&H00FFFFFF",
        "sublinhar_ativa": False,
        "maiusculas": True,
        "espacamento": 1.0,
        "caixa_alta_fundo": None,
        "margem_pct": 0.30,
        "pop": True,
    },
    "tiktok": {
        "descricao": "Branco com a palavra falada em amarelo (o classico do TikTok)",
        "fonte": "Anton",
        "tamanho_pct": 0.055,
        "contorno_pct": 0.008,
        "sombra_pct": 0.004,
        "cor_base": ["&H00FFFFFF"],
        "cor_ativa": "&H0000E6FF",
        "sublinhar_ativa": False,
        "maiusculas": True,
        "espacamento": 0.5,
        "caixa_alta_fundo": None,
        "margem_pct": 0.30,
        "pop": True,
    },
    "neon": {
        "descricao": "Verde-limao com palavra falada em magenta e fundo escuro",
        "fonte": "Anton",
        "tamanho_pct": 0.052,
        "contorno_pct": 0.008,
        "sombra_pct": 0.003,
        "cor_base": ["&H0070FF70"],
        "cor_ativa": "&H00FF3CF0",
        "sublinhar_ativa": False,
        "maiusculas": True,
        "espacamento": 1.0,
        "caixa_alta_fundo": "&H99000000",
        "margem_pct": 0.30,
        "pop": True,
    },
    "karaoke": {
        "descricao": "Branco com contorno preto, palavra falada em amarelo e sem caixa alta",
        "fonte": "Archivo Black",
        "tamanho_pct": 0.048,
        "contorno_pct": 0.006,
        "sombra_pct": 0.003,
        "cor_base": ["&H00FFFFFF"],
        "cor_ativa": "&H0000D7FF",
        "sublinhar_ativa": False,
        "maiusculas": False,
        "espacamento": 0.0,
        "caixa_alta_fundo": None,
        "margem_pct": 0.24,
        "pop": False,
    },
    "limpo": {
        "descricao": "Legenda branca discreta, sem cores (para quem quer sobriedade)",
        "fonte": "Montserrat",
        "tamanho_pct": 0.042,
        "contorno_pct": 0.005,
        "sombra_pct": 0.002,
        "cor_base": ["&H00FFFFFF"],
        "cor_ativa": "&H00FFFFFF",
        "sublinhar_ativa": False,
        "maiusculas": False,
        "espacamento": 0.0,
        "caixa_alta_fundo": None,
        "margem_pct": 0.24,
        "pop": False,
    },
}
ESTILO_PADRAO = "referencia"


def margem_do_estilo(estilo: str) -> float:
    """Margem vertical (fracao da altura) sugerida por cada estilo."""
    return (ESTILOS.get(estilo) or ESTILOS[ESTILO_PADRAO]).get("margem_pct", 0.30)


# ------------------------------------------------------------------ tempo ---


def _ass_tempo(t: float) -> str:
    t = max(0.0, float(t))
    h = int(t // 3600)
    m = int((t % 3600) // 60)
    s = t % 60
    cs = int(round((s - int(s)) * 100))
    s = int(s)
    if cs == 100:
        cs = 0
        s += 1
    if s == 60:
        s = 0
        m += 1
    return f"{h:d}:{m:02d}:{s:02d}.{cs:02d}"


def _limpar(texto: str) -> str:
    texto = texto.replace("\\", "/").replace("{", "(").replace("}", ")")
    return re.sub(r"\s+", " ", texto).strip()


# --------------------------------------------------------------- blocos -----


def montar_blocos(palavras, ini=0.0, fim=None, max_palavras=3, max_chars=16, pausa=0.65):
    """Agrupa palavras em blocos curtos (estilo TikTok: 1-3 palavras na tela).

    Os tempos voltam RELATIVOS ao inicio do corte, porque o video renderizado
    comeca em zero (o trecho e recortado do original).
    """
    fim = float("inf") if fim is None else fim
    selecionadas = [
        {"ini": p["ini"] - ini, "fim": p["fim"] - ini, "texto": p["texto"]}
        for p in palavras
        if p["fim"] > ini and p["ini"] < fim
    ]
    blocos, atual = [], []
    for p in selecionadas:
        if atual:
            anterior = atual[-1]
            quebra = (
                p["ini"] - anterior["fim"] > pausa
                or bool(re.search(r"[.!?;:]$", anterior["texto"]))
                or len(atual) >= max_palavras
                or sum(len(x["texto"]) + 1 for x in atual) + len(p["texto"]) > max_chars
            )
            if quebra:
                blocos.append(atual)
                atual = []
        atual.append(p)
    if atual:
        blocos.append(atual)

    # cada palavra fica na tela ate a proxima ser falada (efeito "pop" na fala)
    for i, bloco in enumerate(blocos):
        proximo = blocos[i + 1][0]["ini"] if i + 1 < len(blocos) else None
        for j, p in enumerate(bloco):
            t_ini = max(0.0, p["ini"])
            if j + 1 < len(bloco):
                t_fim = bloco[j + 1]["ini"]
            elif proximo is not None:
                t_fim = min(proximo, p["fim"] + 0.4)
            else:
                t_fim = p["fim"] + 0.5
            p["_ev_ini"] = t_ini
            p["_ev_fim"] = max(t_fim, t_ini + 0.08)
    return blocos


# -------------------------------------------------------------------- ASS ---


def _cor_do_indice(paleta, i):
    return paleta[i % len(paleta)]


def gerar_ass(
    palavras,
    caminho: Path,
    largura: int,
    altura: int,
    estilo: str = ESTILO_PADRAO,
    ini: float = 0.0,
    fim: float | None = None,
    margem_vertical_pct: float | None = 0.30,
    max_palavras: int = 3,
    max_chars: int = 16,
    maiusculas: bool | None = None,
) -> Path:
    """Escreve o .ass colorido e devolve o caminho."""
    cfg = ESTILOS.get(estilo) or ESTILOS[ESTILO_PADRAO]
    usar_maiuscula = cfg["maiusculas"] if maiusculas is None else bool(maiusculas)
    if margem_vertical_pct is None:
        margem_vertical_pct = cfg.get("margem_pct", 0.30)

    tam_fonte = max(18, int(round(cfg["tamanho_pct"] * altura)))
    contorno = max(1, int(round(cfg["contorno_pct"] * altura)))
    sombra = max(0, int(round(cfg["sombra_pct"] * altura)))
    margem_v = int(round(margem_vertical_pct * altura))
    margem_l = int(round(0.06 * largura))

    cabecalho = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {largura}
PlayResY: {altura}
WrapStyle: 2
ScaledBorderAndShadow: yes
YCbCr Matrix: TV.709
Collisions: Normal
Title: Cortes Virais - {estilo}

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Legenda,{cfg['fonte']},{tam_fonte},{cfg['cor_base'][0]},{cfg['cor_base'][0]},&H00000000,&H64000000,-1,0,0,0,100,100,{cfg['espacamento']},0,1,{contorno},{sombra},2,{margem_l},{margem_l},{margem_v},1
Style: LegendaCX,{cfg['fonte']},{tam_fonte},{cfg['cor_base'][0]},{cfg['cor_base'][0]},&H00000000,{cfg['caixa_alta_fundo'] or '&H64000000'},-1,0,0,0,100,100,{cfg['espacamento']},0,3,{max(1, contorno//2)},{sombra},2,{margem_l},{margem_l},{margem_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

    blocos = montar_blocos(palavras, ini=ini, fim=fim, max_palavras=max_palavras, max_chars=max_chars)
    linhas, contador = [], 0
    for bloco in blocos:
        for pos, ativo in enumerate(bloco):
            t_ini, t_fim = ativo["_ev_ini"], ativo["_ev_fim"]
            if t_fim - t_ini < 0.06:
                t_fim = t_ini + 0.12
            pedacos = []
            sublinhar = bool(cfg.get("sublinhar_ativa"))
            for j, p in enumerate(bloco):
                txt = _limpar(p["texto"])
                txt = txt.upper() if usar_maiuscula else txt
                cor = _cor_do_indice(cfg["cor_base"], contador + j)
                if j == pos:
                    cor = cfg["cor_ativa"]
                    pop = r"{\fscx108\fscy108\t(0,110,\fscx100\fscy100)}" if cfg["pop"] else ""
                    sub = r"\u1" if sublinhar else r"\u0"
                    pedacos.append(f"{pop}{{\\c{cor}\\b1{sub}}}{txt}{{\\r\\u0\\c{cor}}}")
                else:
                    pedacos.append(f"{{\\b1\\u0\\c{cor}}}{txt}")
            texto = " ".join(pedacos)
            linhas.append(
                f"Dialogue: 0,{_ass_tempo(t_ini)},{_ass_tempo(t_fim)},"
                f"{'LegendaCX' if cfg['caixa_alta_fundo'] else 'Legenda'},,0,0,0,,{texto}"
            )
        contador += len(bloco)

    caminho = Path(caminho)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_text(cabecalho + "\n".join(linhas) + "\n", encoding="utf-8-sig")
    return caminho


def listar_estilos():
    return [(nome, cfg["descricao"]) for nome, cfg in ESTILOS.items()]
