# -*- coding: utf-8 -*-
"""Analise dos trechos: escolhe as partes com maior potencial de viralizar.

Sinais usados (todos normalizados e combinados por pesos configuraveis):
  * densidade de fala      -> trecho com muita fala prende atencao
  * energia/picos de audio -> risadas, gritos, enfase, reacoes
  * palavras-gatilho       -> "segredo", "erro", "nunca", numeros, etc.
  * perguntas              -> gancho classico de corte
  * pausas/silencio        -> penaliza trecho arrastado
  * variedade de tom       -> alternancia entre fala calma e exaltada
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

GATILHOS = {
    # portugues
    "segredo", "erro", "erros", "nunca", "jamais", "cuidado", "atencao", "atenção",
    "importante", "melhor", "pior", "incrivel", "incrível", "absurdo", "surpreendente",
    "gratis", "grátis", "dinheiro", "rico", "pobre", "resultado", "prova", "verdade",
    "mentira", "ninguem", "ninguém", "todo mundo", "sempre", "jamais", "descobri",
    "descobriu", "exclusivo", "proibido", "proibida", "polemica", "polêmica", "dica",
    "passo", "metodo", "método", "estrategia", "estratégia", "objetivo", "meta",
    "perdi", "ganhei", "falhei", "consegui", "desisti", "mudei", "virei", "cresci",
    "porque", "por isso", "entenda", "olha", "veja", "escuta", "presta",
    # ingles (videos gringos legandados)
    "secret", "mistake", "never", "warning", "important", "best", "worst",
    "crazy", "insane", "free", "money", "truth", "listen", "look", "stop",
}
PESOS_PADRAO = {
    "densidade": 1.0,
    "energia": 1.0,
    "picos": 1.4,
    "gatilhos": 1.1,
    "perguntas": 0.8,
    "silencio": -1.2,
    "variedade": 0.6,
}


@dataclass
class Corte:
    inicio: float
    fim: float
    score: float = 0.0
    motivos: list = field(default_factory=list)
    metricas: dict = field(default_factory=dict)
    texto: str = ""
    titulo: str = ""

    @property
    def duracao(self) -> float:
        return max(0.0, self.fim - self.inicio)


# ------------------------------------------------------------ utilitarios ---


def _min_max(valores):
    if not valores:
        return []
    lo, hi = min(valores), max(valores)
    if hi - lo < 1e-9:
        return [0.5 for _ in valores]
    return [(v - lo) / (hi - lo) for v in valores]


def _palavras_na_janela(palavras, a, b):
    return [p for p in palavras if p["fim"] > a and p["ini"] < b]


def _fala_coberta(palavras, a, b) -> float:
    """Segundos da janela cobertos por fala (uniao dos intervalos de palavra)."""
    if not palavras:
        return 0.0
    intervalos = sorted((max(p["ini"], a), min(p["fim"], b)) for p in palavras)
    total, cur_i, cur_f = 0.0, None, None
    for i, f in intervalos:
        if f <= i:
            continue
        if cur_i is None:
            cur_i, cur_f = i, f
        elif i <= cur_f + 0.15:
            cur_f = max(cur_f, f)
        else:
            total += cur_f - cur_i
            cur_i, cur_f = i, f
    if cur_i is not None:
        total += cur_f - cur_i
    return total


def _stats_energia(energia, a, b, ruido_db: float, base_db: float):
    """(energia media, fracao de picos, variacao) dentro da janela.

    'Picos' sao medidos em relacao ao nivel tipico de fala do video inteiro
    (nao a um valor absoluto), senao um audio bem comprimido daria picos em
    todo lugar e um audio baixo nunca daria.
    """
    if not energia:
        return 0.0, 0.0, 0.0
    import numpy as np

    passo = energia["passo"]
    db = np.asarray(energia["db"], dtype="float32")
    i0 = max(0, int(a / passo))
    i1 = min(len(db), int(math.ceil(b / passo)))
    if i1 <= i0:
        return 0.0, 0.0, 0.0
    faixa = db[i0:i1]
    media = float(np.mean(faixa))
    limiar = base_db + 7.0
    picos = float(np.mean(faixa > limiar))
    variedade = float(np.percentile(faixa, 90) - np.percentile(faixa, 15))
    return media, picos, max(0.0, variedade)


def _conta_gatilhos(palavras):
    total = 0
    for p in palavras:
        t = re.sub(r"[^\wáàâãéêíóôõúüç]", "", p["texto"].lower())
        if t in GATILHOS:
            total += 1
    return total


def _conta_perguntas(palavras):
    return sum(1 for p in palavras if "?" in p["texto"])


# --------------------------------------------------- ajuste das bordas ------


def _snap_inicio(t: float, palavras, segmentos, dur, alvo_max: float) -> float:
    """Comeca o corte no inicio de uma palavra/frase, nunca no meio dela."""
    if not palavras:
        return t
    antes = [p for p in palavras if p["ini"] <= t + 0.35]
    if antes:
        t = antes[-1]["ini"]
    for s in segmentos:
        if s["ini"] <= t + 0.6 and abs(s["ini"] - t) <= 2.5 and s["ini"] > t - 0.5:
            t = s["ini"]
            break
    return max(0.0, t)


def _snap_fim(t: float, palavras, segmentos) -> float:
    if not palavras:
        return t
    depois = [p for p in palavras if p["fim"] >= t - 0.35]
    if depois:
        t = depois[0]["fim"]
    for s in segmentos:
        if s["fim"] >= t - 0.8 and abs(s["fim"] - t) <= 2.5:
            t = s["fim"]
            break
    return t


def ajustar_duracao(c: Corte, palavras, segmentos, dur_min, dur_max, duracao_total=None):
    """Garante que o corte caia dentro de [dur_min, dur_max] mexendo nas bordas."""
    limite = float(duracao_total) if duracao_total else None
    if limite:
        c.fim = min(c.fim, limite)
        c.inicio = max(0.0, min(c.inicio, max(0.0, limite - 1.0)))
    if c.duracao < dur_min and palavras:
        alvo = c.inicio + dur_min if not limite else min(c.inicio + dur_min, limite)
        cand = [p["fim"] for p in palavras
                if c.inicio + dur_min * 0.75 <= p["fim"] <= (c.inicio + dur_max)]
        c.fim = min(cand, key=lambda x: abs(x - alvo)) if cand else max(c.fim, alvo)
    if c.duracao > dur_max and palavras:
        alvo = c.inicio + dur_max
        cand = [p["fim"] for p in palavras if c.inicio + dur_min <= p["fim"] <= c.inicio + dur_max]
        c.fim = min(cand, key=lambda x: abs(x - alvo)) if cand else c.inicio + dur_max
    if limite:
        c.fim = min(c.fim, limite)
    return c


# ------------------------------------------------------------- principal ----


def gerar_candidatos(palavras, segmentos, energia, duracao_total, dur_alvo=75.0, dur_min=45.0, dur_max=95.0, passo=5.0):
    if duracao_total is None or duracao_total <= 0:
        duracao_total = max([p["fim"] for p in palavras] or [0.0])
    candidatos = []
    if duracao_total < dur_min:
        if duracao_total > 5:
            candidatos.append(Corte(0.0, duracao_total))
        return candidatos

    passo = max(1.0, float(passo))
    t = 0.0
    while t + dur_min <= duracao_total:
        # variacoes proximas do alvo (janelas muito curtas/longas mudam o ritmo do corte)
        for dur in {dur_alvo, dur_alvo - 8, dur_alvo + 8}:
            dur = max(dur_min, min(dur_max, float(dur)))
            b = min(duracao_total, t + dur)
            if b - t >= dur_min:
                candidatos.append(Corte(t, b))
        t += passo

    # evita duplicatas exatas
    vistos, unicos = set(), []
    for c in candidatos:
        chave = (round(c.inicio, 1), round(c.fim, 1))
        if chave not in vistos:
            vistos.add(chave)
            unicos.append(c)
    return unicos


def pontuar(candidatos, palavras, segmentos, energia, pesos=None):
    pesos = {**PESOS_PADRAO, **(pesos or {})}
    base_db, ruido = -60.0, -60.0
    if energia:
        import numpy as np

        arr = np.asarray(energia["db"], dtype="float32")
        ruido = float(np.percentile(arr, 20))
        com_fala = arr[arr > ruido + 3]
        base_db = float(np.median(com_fala)) if com_fala.size else float(np.median(arr))

    brutos = []
    for c in candidatos:
        dur = c.duracao
        ps = _palavras_na_janela(palavras, c.inicio, c.fim)
        fala = _fala_coberta(ps, c.inicio, c.fim)
        densidade_fala = fala / dur if dur else 0.0
        wps = (len(ps) / dur) if dur else 0.0
        media_db, picos, variedade = _stats_energia(energia, c.inicio, c.fim, ruido, base_db)
        gatilhos = _conta_gatilhos(ps)
        perguntas = _conta_perguntas(ps)
        c.metricas = {
            "palavras": len(ps),
            "palavras_por_seg": round(wps, 2),
            "fala_pct": round(densidade_fala * 100, 1),
            "silencio_pct": round((1 - densidade_fala) * 100, 1),
            "energia_db": round(media_db, 1),
            "base_db": round(base_db, 1),
            "picos_pct": round(picos * 100, 1),
            "variedade_db": round(variedade, 1),
            "gatilhos": gatilhos,
            "perguntas": perguntas,
        }
        brutos.append(
            {
                "densidade": min(wps, 3.6) / 3.6,
                "energia": media_db,
                "picos": picos,
                # por minuto: senao o programa sempre preferiria as janelas maiores
                "gatilhos": (gatilhos / dur) * 60 if dur else 0.0,
                "perguntas": (perguntas / dur) * 60 if dur else 0.0,
                "silencio": 1 - densidade_fala,
                "variedade": variedade,
            }
        )

    # a normalizacao precisa ser feita com TODOS os candidatos juntos,
    # senao um unico candidato sempre tira nota 0,5 e as notas se empatam
    normalizados = {k: _min_max([b[k] for b in brutos]) for k in brutos[0].keys()} if brutos else {}
    for i, c in enumerate(candidatos):
        c.score = sum(peso * normalizados.get(chave, [0.0] * len(candidatos))[i]
                      for chave, peso in pesos.items())
    return candidatos


def escolher(candidatos, n=6, sobreposicao_max=0.15):
    """Non-max suppression temporal: escolhe os melhores sem trechos repetidos.

    sobreposicao_max=0.15 evita que dois cortes entregues repitam o mesmo trecho
    (com 0.15 apenas 15% do menor corte pode coincidir com outro ja escolhido).
    """
    ordenados = sorted(candidatos, key=lambda c: c.score, reverse=True)
    escolhidos = []
    for c in ordenados:
        if len(escolhidos) >= n:
            break
        conflito = False
        for e in escolhidos:
            inter = max(0.0, min(c.fim, e.fim) - max(c.inicio, e.inicio))
            menor = min(c.duracao, e.duracao)
            if menor > 0 and inter / menor > sobreposicao_max:
                conflito = True
                break
        if not conflito:
            escolhidos.append(c)
    escolhidos.sort(key=lambda c: c.inicio)
    return escolhidos


def _motivos(c: Corte) -> list:
    m = c.metricas
    out = []
    if m.get("palavras_por_seg", 0) >= 2.4:
        out.append(f"fala acelerada ({m['palavras_por_seg']} palavras/s)")
    elif m.get("fala_pct", 0) >= 70:
        out.append(f"quase sem pausas ({m['fala_pct']}% do tempo com fala)")
    if m.get("picos_pct", 0) >= 12:
        out.append(f"picos de reacao/risada ({m['picos_pct']}% do trecho)")
    if m.get("energia_db", -99) > -20:
        out.append("audio forte e constante (voz exaltada)")
    if m.get("gatilhos", 0) >= 3:
        out.append(f"{m['gatilhos']} palavras de gancho")
    if m.get("perguntas", 0) >= 1:
        out.append("contem pergunta direta (gancho)")
    if m.get("silencio_pct", 100) >= 45:
        out.append("atencao: muitas pausas neste trecho")
    if not out:
        out.append("conversa continua e bem distribuida")
    return out


def _titulo(c: Corte, palavras) -> str:
    ps = _palavras_na_janela(palavras, c.inicio, c.fim)
    txt = " ".join(p["texto"] for p in ps)[:110].strip()
    return txt[:70] + ("..." if len(txt) > 70 else "")


def analisar(palavras, segmentos, energia, duracao_total, n_cortes=6, dur_alvo=75.0,
             dur_min=45.0, dur_max=95.0, passo=5.0, pesos=None):
    """Devolve (cortes_escolhidos, todos_candidatos) ja ajustados e explicados."""
    cands = gerar_candidatos(palavras, segmentos, energia, duracao_total, dur_alvo, dur_min, dur_max, passo)
    if not cands:
        return [], []
    # 1) nota de todos os candidatos juntos (permite comparar um com o outro)
    cands = pontuar(cands, palavras, segmentos, energia, pesos)
    # 2) escolhe os melhores sem repetir trecho
    escolhidos = escolher(cands, n=n_cortes)
    # 3) so agora acerta as bordas, para comecar/terminar em frases inteiras
    for c in escolhidos:
        c.inicio = _snap_inicio(c.inicio, palavras, segmentos, c.duracao, dur_max)
        c.fim = _snap_fim(c.fim, palavras, segmentos)
        ajustar_duracao(c, palavras, segmentos, dur_min, dur_max, duracao_total)
        _atualizar_metricas(c, palavras, energia)
        c.motivos = _motivos(c)
        c.titulo = _titulo(c, palavras)
        ps = _palavras_na_janela(palavras, c.inicio, c.fim)
        c.texto = " ".join(p["texto"] for p in ps)
    # 4) nota final de 0 a 100 (relativa aos cortes que serao entregues)
    if escolhidos:
        lo = min(c.score for c in escolhidos)
        hi = max(c.score for c in escolhidos)
        for c in escolhidos:
            c.score = 85.0 if hi - lo < 1e-9 else round(60 + 40 * (c.score - lo) / (hi - lo), 1)
    escolhidos.sort(key=lambda c: c.inicio)
    return escolhidos, cands


def _atualizar_metricas(c: Corte, palavras, energia) -> None:
    """Recalcula as metricas depois de ajustar as bordas (sem renormalizar o score)."""
    base_db, ruido = -60.0, -60.0
    if energia:
        import numpy as np

        arr = np.asarray(energia["db"], dtype="float32")
        ruido = float(np.percentile(arr, 20))
        com_fala = arr[arr > ruido + 3]
        base_db = float(np.median(com_fala)) if com_fala.size else float(np.median(arr))
    dur = c.duracao or 1e-6
    ps = _palavras_na_janela(palavras, c.inicio, c.fim)
    fala = _fala_coberta(ps, c.inicio, c.fim)
    media_db, picos, variedade = _stats_energia(energia, c.inicio, c.fim, ruido, base_db)
    c.metricas = {
        "palavras": len(ps),
        "palavras_por_seg": round(len(ps) / dur, 2),
        "fala_pct": round(fala / dur * 100, 1),
        "silencio_pct": round((1 - fala / dur) * 100, 1),
        "energia_db": round(media_db, 1),
        "base_db": round(base_db, 1),
        "picos_pct": round(picos * 100, 1),
        "variedade_db": round(variedade, 1),
        "gatilhos": _conta_gatilhos(ps),
        "perguntas": _conta_perguntas(ps),
    }
