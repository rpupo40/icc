# -*- coding: utf-8 -*-
"""Utilidades gerais do Cortes Virais."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent

# ---------------------------------------------------------------- console ---


def log(msg: str = "") -> None:
    print(msg, flush=True)


def etapa(n: int, total: int, titulo: str) -> None:
    log("")
    log("=" * 68)
    log(f"  ETAPA {n}/{total}  |  {titulo}")
    log("=" * 68)


# ------------------------------------------------------------------ tempo ---


def parse_tempo(txt):
    """Converte '90', '1:30', '01:02:03', '1h2m3s' em segundos. None se vazio."""
    if txt is None:
        return None
    if isinstance(txt, (int, float)):
        return float(txt) if txt >= 0 else None
    s = str(txt).strip().lower().replace(",", ".")
    if not s:
        return None
    if re.fullmatch(r"\d+(\.\d+)?", s):
        return float(s)
    if re.fullmatch(r"(?:\d+h)?(?:\d+m)?(?:\d+(?:\.\d+)?s)?", s) and ("h" in s or "m" in s or "s" in s):
        h = int(re.search(r"(\d+)h", s).group(1)) if "h" in s else 0
        m = int(re.search(r"(\d+)m", s).group(1)) if "m" in s else 0
        sg = float(re.search(r"(\d+(?:\.\d+)?)s", s).group(1)) if "s" in s else 0.0
        return h * 3600 + m * 60 + sg
    m = re.fullmatch(r"(\d+):([0-5]?\d):(\d{1,2}(?:\.\d+)?)", s)
    if m:
        return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
    m = re.fullmatch(r"(\d+):([0-5]?\d(?:\.\d+)?)", s)
    if m:
        return int(m.group(1)) * 60 + float(m.group(2))
    raise ValueError(
        f"Tempo invalido: {txt!r}. Use segundos (90), MM:SS (1:30) ou HH:MM:SS (00:01:30)."
    )


def hhmmss(t: float, dec: bool = False) -> str:
    t = max(0.0, float(t))
    h = int(t // 3600)
    m = int((t % 3600) // 60)
    s = t % 60
    if dec:
        return f"{h:02d}:{m:02d}:{s:06.3f}"
    return f"{h:02d}:{m:02d}:{int(round(s)):02d}"


def hhmmss_curto(t: float) -> str:
    """MM:SS (ou H:MM:SS) para exibicao amigavel."""
    t = max(0.0, float(t))
    h = int(t // 3600)
    m = int((t % 3600) // 60)
    s = int(round(t % 60))
    if s == 60:
        s = 0
        m += 1
    if h:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


# ------------------------------------------------------------- processos ----


def executar(cmd, cwd=None, timeout=None, silencioso=True):
    """Roda um comando (lista) e devolve CompletedProcess com saida capturada."""
    if not silencioso:
        log("  $ " + " ".join(str(c) for c in cmd))
    proc = subprocess.run(
        [str(c) for c in cmd],
        cwd=str(cwd) if cwd else None,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        timeout=timeout,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return proc


def precisa_ferramenta(nome: str) -> bool:
    return shutil.which(nome) is not None


def ffmpeg_bin() -> str:
    p = shutil.which("ffmpeg")
    if p:
        return p
    local = RAIZ / "bin" / "ffmpeg.exe"
    if local.exists():
        return str(local)
    raise RuntimeError(
        "ffmpeg nao encontrado no PATH. Instale o FFmpeg (https://www.gyan.dev/ffmpeg/builds/) "
        "ou coloque ffmpeg.exe em 'bin/' dentro da pasta do programa."
    )


def ffprobe_bin() -> str:
    p = shutil.which("ffprobe")
    if p:
        return p
    local = RAIZ / "bin" / "ffprobe.exe"
    if local.exists():
        return str(local)
    raise RuntimeError("ffprobe nao encontrado no PATH (faz parte do FFmpeg).")


def ffprobe_json(arquivo, timeout=120) -> dict:
    proc = executar(
        [ffprobe_bin(), "-v", "error", "-print_format", "json", "-show_format", "-show_streams", arquivo],
        timeout=timeout,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"ffprobe falhou em {arquivo}:\n{proc.stdout[-2000:]}")
    return json.loads(proc.stdout or "{}")


def info_video(arquivo) -> dict:
    """Resolucao, duracao, fps e presenca de audio de um arquivo de video."""
    dados = ffprobe_json(arquivo)
    v = next((s for s in dados.get("streams", []) if s.get("codec_type") == "video"), None)
    a = next((s for s in dados.get("streams", []) if s.get("codec_type") == "audio"), None)
    if v is None:
        raise RuntimeError(f"Nenhuma faixa de video em {arquivo}")
    dur = None
    try:
        dur = float(dados.get("format", {}).get("duration"))
    except (TypeError, ValueError):
        try:
            dur = float(v.get("duration"))
        except (TypeError, ValueError):
            dur = None
    fps = None
    for chave in ("avg_frame_rate", "r_frame_rate"):
        val = v.get(chave)
        if val and val not in ("0/0",):
            try:
                num, den = val.split("/")
                if float(den):
                    fps = float(num) / float(den)
                    break
            except Exception:
                pass
    return {
        "largura": int(v.get("width") or 0),
        "altura": int(v.get("height") or 0),
        "duracao": dur,
        "fps": fps,
        "tem_audio": a is not None,
    }


# ------------------------------------------- nomes de arquivo e limpeza -----

_RESERVADOS = r'<>:"/\|?*'

# interjeicoes e marcadores de fala que nao dizem nada sobre o assunto do corte
_STOP_INICIO = {
    "ah", "eh", "e", "a", "o", "as", "os", "um", "uma", "uns", "umas", "mas", "pois",
    "entao", "olha", "bom", "ne", "ta", "beleza", "certo", "ok", "agora", "ai", "bem",
    "gente", "galera", "cara", "rapaziada", "vamos", "va", "veja", "escuta", "presta",
    "sim", "nao", "isso", "aqui", "la", "meu", "minha", "tipo", "sabe", "entendeu",
    "viu", "tudo", "hoje", "depois", "primeiro",
}

# palavras de ligacao: saem do nome para caber mais assunto
_STOP_MEIO = {
    "de", "da", "do", "das", "dos", "em", "no", "na", "nos", "nas", "que", "e", "o", "a",
    "os", "as", "um", "uma", "uns", "umas", "para", "pra", "por", "com", "se", "ao", "aos",
    "ou", "seu", "sua", "seus", "suas", "ele", "ela", "muito", "mais", "tambem", "so", "ja",
    "vai", "vou", "foi", "ser", "sao", "esta", "estao", "tem", "ter", "la", "ai", "nem",
    "pelo", "pela", "esse", "essa", "este", "esta", "aquele", "aquela", "quando", "como",
    "porque", "entao", "assim", "aqui", "agora", "ainda", "bem", "todo", "toda", "todos",
    "todas", "cada", "sobre", "entre", "depois", "antes", "durante", "sem", "num", "numa",
    # interjeicoes e verbos de apoio que nao dizem nada sobre o assunto
    "opa", "ola", "oi", "uai", "poxa", "nossa", "credo", "vixe", "epa", "hein", "pode",
    "posso", "podia", "deve", "devo", "quero", "queria", "vou", "vai", "estou", "estava",
    "fica", "ficar", "acho", "olhem", "galerinha", "pessoal", "mocada", "gente", "beleza",
}


def _tokens(texto: str) -> list:
    limpo = re.sub(r"[^a-z0-9\s]", " ", sem_acento(texto).lower())
    return [p for p in limpo.split() if p]


def sem_acento(texto: str) -> str:
    """Translitera para ASCII (á->a, ç->c) — nome de arquivo mais seguro."""
    import unicodedata

    normalizado = unicodedata.normalize("NFKD", str(texto or ""))
    return "".join(c for c in normalizado if not unicodedata.combining(c))


def _eh_muleta(p: str) -> bool:
    """Palavra que nao ajuda a identificar o assunto (muleta, ligacao ou curtinha)."""
    if p in _STOP_INICIO or p in _STOP_MEIO:
        return True
    return len(p) <= 2 and not p.isdigit()


def slug_de_fala(texto: str, max_palavras: int = 6, max_chars: int = 55) -> str:
    """Cria um nome curto a partir da fala do trecho: 'substantivo-palavra-seres-tudo'.

    O nome do arquivo do corte passa a dizer o assunto dele em vez de ser um numero solto.
    Usa o comeco da fala (o gancho que o espectador ouve primeiro), tirando muletas e
    palavras repetidas.
    """
    palavras = _tokens(texto)
    if not palavras:
        return "corte"

    # 1) descarta as muletas do comeco (quando a fala inteira e muleta, mantem o original)
    inicio = 0
    while inicio < len(palavras) and _eh_muleta(palavras[inicio]):
        inicio += 1
    resto = palavras[inicio:] or palavras

    # 2) tira muletas do meio e palavras repetidas, mantendo a ordem da fala
    escolhidas = []
    for p in resto:
        if _eh_muleta(p) or p in escolhidas:
            continue
        escolhidas.append(p)
    if not escolhidas:
        escolhidas = [p for p in resto if p not in escolhidas] or resto[:2]

    # 3) respeita o tamanho, sempre cortando em palavra inteira
    finais = []
    for p in escolhidas[:max_palavras]:
        if len("-".join(finais + [p])) > max_chars:
            break
        finais.append(p)
    slug = "-".join(finais or escolhidas[:1]).strip("-")
    return (slug[:max_chars].strip("-")) or "corte"



def nome_seguro(texto: str, maximo: int = 60) -> str:
    texto = re.sub(r"\s+", " ", str(texto or "")).strip()
    limpo = "".join("_" if c in _RESERVADOS or ord(c) < 32 else c for c in texto)
    limpo = re.sub(r"_+", "_", limpo).strip(" ._")
    return (limpo[:maximo].strip(" ._")) or "video"


def humano_tamanho(bytes_: float) -> str:
    for unidade in ("B", "KB", "MB", "GB"):
        if bytes_ < 1024 or unidade == "GB":
            return f"{bytes_:.1f} {unidade}"
        bytes_ /= 1024
    return f"{bytes_:.1f} GB"


class Cronometro:
    def __init__(self):
        self.t0 = time.time()

    def passou(self) -> str:
        d = time.time() - self.t0
        m, s = divmod(int(d), 60)
        return f"{m}m {s}s" if m else f"{s}s"
