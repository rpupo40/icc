# -*- coding: utf-8 -*-
"""Transcricao com timestamps por palavra (faster-whisper) + energia do audio."""
from __future__ import annotations

import math
import os
from pathlib import Path

from .util import executar, ffmpeg_bin, log

MODELOS = ["tiny", "base", "small", "medium", "large-v3", "distil-large-v3"]


def extrair_audio(video: Path, destino_wav: Path, taxa: int = 16000) -> Path:
    """Extrai WAV mono 16 kHz (formato ideal para o Whisper)."""
    destino_wav = Path(destino_wav)
    if destino_wav.exists() and destino_wav.stat().st_size > 1000:
        return destino_wav
    proc = executar(
        [
            ffmpeg_bin(), "-y", "-hide_banner", "-loglevel", "error",
            "-i", str(video), "-vn", "-ac", "1", "-ar", str(taxa),
            "-c:a", "pcm_s16le", str(destino_wav),
        ],
        timeout=1800,
    )
    if proc.returncode != 0 or not destino_wav.exists():
        raise RuntimeError(f"Falha ao extrair audio:\n{proc.stdout[-1500:]}")
    return destino_wav


def _preparar_dlls_cuda() -> list:
    """No Windows, deixa as DLLs do CUDA (pacotes nvidia-*) visiveis ao ctranslate2.

    Sem isso o faster-whisper falha com 'cublas64_12.dll is not found'.
    Devolve a lista de pastas adicionadas.
    """
    import os
    import sys
    import sysconfig

    if not sys.platform.startswith("win"):
        return []
    raiz = Path(sysconfig.get_paths()["purelib"]) / "nvidia"
    if not raiz.exists():
        return []
    pastas = []
    for sub in sorted(raiz.glob("*/bin")):
        try:
            os.add_dll_directory(str(sub))
            os.environ["PATH"] = str(sub) + os.pathsep + os.environ.get("PATH", "")
            pastas.append(str(sub))
        except Exception:  # noqa: BLE001
            pass
    return pastas


def _cuda_funciona() -> bool:
    """Testa se da para rodar na GPU: DLLs do CUDA presentes + placa visivel.

    Os nomes das DLLs mudam entre versoes (cuDNN 8: cudnn_ops_infer64_8.dll,
    cuDNN 9: cudnn_ops64_9.dll), por isso a busca e por padrao de arquivo e nao
    por nome fixo. A validacao final acontece numa inferencia de teste em
    carregar_modelo().
    """
    import glob

    pastas = _preparar_dlls_cuda()
    padroes = ("cublas64_*.dll", "cudnn*64_*.dll")
    achou = {p: False for p in padroes}

    def _procurar(pasta):
        for padrao in padroes:
            if glob.glob(os.path.join(pasta, padrao)):
                achou[padrao] = True

    for pasta in pastas:
        _procurar(pasta)
    for pasta in (os.environ.get("PATH", "")).split(os.pathsep):
        if pasta and os.path.isdir(pasta):
            _procurar(pasta)
    if not all(achou.values()):
        faltando = [p for p, ok in achou.items() if not ok]
        log(f"  GPU nao utilizavel (nao encontrei {', '.join(faltando)}). Rodando na CPU.")
        log("  Para acelerar com a placa de video: "
            "python -m pip install nvidia-cublas-cu12 nvidia-cudnn-cu12")
        return False
    return _cuda_tem_dispositivo()


def _cuda_tem_dispositivo() -> bool:
    try:
        import ctranslate2

        return ctranslate2.get_cuda_device_count() > 0
    except Exception:  # noqa: BLE001
        return False


def _escolher_dispositivo(desejado: str = "auto"):
    """Devolve (device, compute_type) conforme o pedido e o que estiver disponivel."""
    desejado = (desejado or "auto").lower()
    _preparar_dlls_cuda()
    if desejado == "cpu":
        return "cpu", "int8"
    if desejado == "cuda":
        return "cuda", "float16"
    if _cuda_funciona():
        return "cuda", "float16"
    return "cpu", "int8"


def carregar_modelo(modelo: str = "small", dispositivo: str = "auto"):
    """Carrega o modelo do Whisper; cai para CPU/int8 se a GPU falhar."""
    # o aviso de symlink do HuggingFace assusta sem motivo (o cache funciona degradado no Windows)
    os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

    from faster_whisper import WhisperModel

    import numpy as np

    device, compute = _escolher_dispositivo(dispositivo)
    tentativas = [(device, compute)]
    if device == "cuda":
        tentativas.append(("cpu", "int8"))
    erros = []
    for dev, comp in tentativas:
        try:
            log(f"  Carregando modelo '{modelo}' ({dev}/{comp})...")
            wm = WhisperModel(modelo, device=dev, compute_type=comp, download_root=None)
            if dev == "cuda":
                # valida a inferencia (as DLLs do CUDA so falham na hora de rodar)
                list(wm.transcribe(np.zeros(8000, dtype=np.float32), language="pt", beam_size=1)[0])
            return wm
        except Exception as exc:  # noqa: BLE001
            erros.append(f"{dev}/{comp}: {exc}")
            log(f"  Aviso: falhou em {dev}/{comp} ({type(exc).__name__}). Tentando alternativa...")
    raise RuntimeError("Nao foi possivel carregar o modelo do Whisper:\n  - " + "\n  - ".join(erros))


def transcrever(
    audio: Path,
    modelo: str = "small",
    idioma: str | None = None,
    dispositivo: str = "auto",
    prompt: str | None = None,
    modelo_carregado=None,
):
    """Transcreve com timestamps por palavra.

    Devolve dict: {'idioma', 'segmentos': [...], 'palavras': [{'ini','fim','texto','prob'}]}
    """
    audio = Path(audio)
    wm = modelo_carregado or carregar_modelo(modelo, dispositivo)
    opcoes = dict(
        word_timestamps=True,
        vad_filter=True,
        vad_parameters={"min_silence_duration_ms": 350, "speech_pad_ms": 120},
        beam_size=5,
        condition_on_previous_text=False,
        temperature=[0.0, 0.2, 0.4],
    )
    if idioma and idioma.lower() not in ("auto", "detectar"):
        opcoes["language"] = idioma
    if prompt:
        opcoes["initial_prompt"] = prompt

    segmentos_iter, info = wm.transcribe(str(audio), **opcoes)

    segmentos, palavras = [], []
    for seg in segmentos_iter:
        seg_palavras = []
        for w in (seg.words or []):
            texto = (w.word or "").strip()
            if not texto:
                continue
            palavras.append(
                {"ini": float(w.start), "fim": float(w.end), "texto": texto, "prob": float(getattr(w, "probability", 1.0) or 1.0)}
            )
            seg_palavras.append(texto)
        segmentos.append(
            {
                "ini": float(seg.start),
                "fim": float(seg.end),
                "texto": (seg.text or "").strip(),
                "palavras": seg_palavras,
            }
        )
    return {
        "idioma": getattr(info, "language", idioma or "?"),
        "prob_idioma": float(getattr(info, "language_probability", 0.0) or 0.0),
        "segmentos": segmentos,
        "palavras": palavras,
    }


# --------------------------------------------------------------- energia -----


def energia_do_audio(audio_wav: Path, passo: float = 0.1):
    """Nivel RMS do audio em janelas de `passo` segundos (para achar risadas/picos)."""
    import subprocess

    import numpy as np

    p = subprocess.run(
        [ffmpeg_bin(), "-hide_banner", "-loglevel", "error", "-i", str(audio_wav),
         "-f", "s16le", "-ac", "1", "-ar", "16000", "-"],
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
    )
    dados = np.frombuffer(p.stdout, dtype=np.int16).astype(np.float32)
    if dados.size == 0:
        return None
    dados /= 32768.0
    taxa = 16000
    tam = max(1, int(round(passo * taxa)))
    n = dados.size // tam
    if n == 0:
        return None
    blocos = dados[: n * tam].reshape(n, tam)
    rms = np.sqrt(np.mean(blocos ** 2, axis=1) + 1e-12)
    rms_db = 20.0 * np.log10(rms + 1e-9)
    return {"passo": passo, "db": rms_db.tolist(), "pico": float(np.max(np.abs(dados)))}


def percentil_ruido(energia) -> float:
    """Nivel de silencio estimado (percentil 20 do RMS)."""
    if not energia:
        return -60.0
    import numpy as np

    return float(np.percentile(np.array(energia["db"]), 20))
