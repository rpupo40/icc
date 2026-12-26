# -*- coding: utf-8 -*-
"""Renderizacao dos cortes com FFmpeg: recorte, enquadramento vertical e legenda queimada."""
from __future__ import annotations

import os
import shutil
from pathlib import Path

from .util import RAIZ, executar, ffmpeg_bin, humano_tamanho, log

FORMATOS = {
    "vertical": "9:16 com fundo desfocado (recomendado p/ TikTok, Reels, Shorts)",
    "vertical-crop": "9:16 preenchendo a tela (corta as laterais - bom p/ quem fala olhando a camera)",
    "quadrado": "1:1 com fundo desfocado (feed do Facebook/Instagram)",
    "original": "mantem o formato original do video (16:9)",
}

_CACHE_ENCODER = {}


def detectar_encoder(preferido: str = "auto") -> str:
    """Devolve o nome do encoder de video do ffmpeg a usar."""
    pref = (preferido or "auto").lower()
    if pref in _CACHE_ENCODER:
        return _CACHE_ENCODER[pref]
    if pref == "libx264":
        _CACHE_ENCODER[pref] = "libx264"
        return "libx264"
    disponivel = False
    try:
        proc = executar([ffmpeg_bin(), "-hide_banner", "-encoders"], timeout=60)
        if "h264_nvenc" in (proc.stdout or ""):
            teste = executar(
                [ffmpeg_bin(), "-hide_banner", "-loglevel", "error", "-f", "lavfi",
                 "-i", "color=c=black:s=256x256:d=0.2", "-c:v", "h264_nvenc", "-f", "null", "-"],
                timeout=120,
            )
            disponivel = teste.returncode == 0
    except Exception:  # noqa: BLE001
        disponivel = False
    escolhido = "h264_nvenc" if (disponivel and pref in ("auto", "nvenc")) else "libx264"
    if pref == "nvenc" and not disponivel:
        log("  Aviso: NVENC indisponivel nesta maquina; usando libx264 (CPU).")
    _CACHE_ENCODER[pref] = escolhido
    return escolhido


def dimensoes_saida(formato: str, largura: int, altura: int, base_vertical: int = 1080):
    """Resolucao final do corte (a legenda e gerada nessa resolucao)."""
    formato = (formato or "vertical").lower()
    if formato in ("vertical", "vertical-blur", "vertical-crop"):
        return base_vertical, int(round(base_vertical * 16 / 9 / 2)) * 2
    if formato in ("quadrado", "square"):
        return base_vertical, base_vertical
    # original: mantem proporcao, limitando a largura a 1920
    largura = largura or 1920
    altura = altura or 1080
    if largura <= 1920:
        return largura - (largura % 2), altura - (altura % 2)
    nova_altura = int(round(altura * 1920 / largura))
    return 1920, nova_altura - (nova_altura % 2)


def _caminho_filtro(p: Path, base: Path) -> str:
    """Caminho relativo em barras normais (seguro dentro do filtergraph do ffmpeg)."""
    rel = os.path.relpath(str(p), str(base)).replace("\\", "/")
    return rel.replace(":", r"\:")


def _grafo(formato: str, dims, ass_nome: str | None, fontsdir: str | None, tem_audio: bool, normalizar_audio: bool):
    W, H = dims
    partes = []
    if formato in ("vertical", "vertical-blur", "quadrado"):
        partes.append(
            f"[0:v]scale={W}:{H}:force_original_aspect_ratio=increase,"
            f"crop={W}:{H},gblur=sigma=26[bg]"
        )
        partes.append(f"[0:v]scale={W}:-2[fg]")
        partes.append(f"[bg][fg]overlay=(W-w)/2:(H-h)/2[v0]")
    elif formato == "vertical-crop":
        partes.append(f"[0:v]scale=-2:{H},crop={W}:{H}[v0]")
    else:  # original
        partes.append(f"[0:v]scale={W}:{H}[v0]")

    if ass_nome:
        fdir = f":fontsdir={fontsdir}" if fontsdir else ""
        partes.append(f"[v0]subtitles=filename={ass_nome}{fdir}[v]")
        origem_v = "[v]"
    else:
        origem_v = "[v0]"

    if tem_audio:
        if normalizar_audio:
            partes.append("[0:a]loudnorm=I=-14:TP=-1.5:LRA=11[a]")
        else:
            partes.append("[0:a]anull[a]")
    return ";".join(partes), origem_v


def renderizar_corte(
    video: Path,
    inicio: float,
    duracao: float,
    saida: Path,
    pasta_trabalho: Path,
    ass: Path | None = None,
    formato: str = "vertical",
    dims=(1080, 1920),
    encoder: str = "auto",
    crf: int = 20,
    normalizar_audio: bool = True,
    fps_max: float | None = 60.0,
    mostrar_comando: bool = False,
) -> Path:
    """Corta + enquadra + queima a legenda. Devolve o caminho do mp4 final."""
    pasta_trabalho = Path(pasta_trabalho).resolve()
    pasta_trabalho.mkdir(parents=True, exist_ok=True)
    video = Path(video).resolve()          # o cwd do ffmpeg e a pasta de trabalho
    destino = Path(saida)
    if not destino.is_absolute():
        destino = destino.resolve()
    destino.parent.mkdir(parents=True, exist_ok=True)

    from .util import info_video

    meta = info_video(video)
    tem_audio = bool(meta.get("tem_audio"))
    fps = meta.get("fps") or 30.0
    fps = min(fps, fps_max) if fps_max else fps

    ass_nome, fontsdir = None, None
    if ass is not None:
        ass = Path(ass)
        alvo = pasta_trabalho / "legenda.ass"
        if ass.resolve() != alvo.resolve():
            shutil.copyfile(ass, alvo)
        ass_nome = "legenda.ass"
        pasta_fontes = RAIZ / "fontes"
        if pasta_fontes.exists():
            fontsdir = _caminho_filtro(pasta_fontes, pasta_trabalho)

    grafo, origem_v = _grafo(formato, dims, ass_nome, fontsdir, tem_audio, normalizar_audio)

    enc = detectar_encoder(encoder)

    def _montar(enc_t: str):
        cmd = [
            ffmpeg_bin(), "-y", "-hide_banner", "-nostdin", "-loglevel", "error",
            "-ss", f"{max(0.0, float(inicio)):.3f}",
            "-t", f"{max(0.2, float(duracao)):.3f}",
            "-i", str(video),
            "-filter_complex", grafo,
            "-map", origem_v,
        ]
        if tem_audio:
            cmd += ["-map", "[a]", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2"]
        else:
            cmd += ["-an"]

        if enc_t == "h264_nvenc":
            cmd += ["-c:v", "h264_nvenc", "-preset", "p5", "-rc", "vbr", "-cq", str(crf),
                    "-b:v", "0", "-maxrate", "12M", "-bufsize", "24M", "-profile:v", "high"]
        else:
            cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf), "-profile:v", "high"]

        cmd += [
            "-pix_fmt", "yuv420p",
            "-r", f"{fps:.3f}",
            "-movflags", "+faststart",
            "-video_track_timescale", "90000",
            str(destino),
        ]
        return cmd

    # GPU primeiro; se o NVENC falhar (VRAM disputada, driver, sessao ocupada),
    # refaz na CPU em vez de abortar a geracao inteira.
    ordem = ["h264_nvenc", "libx264"] if enc == "h264_nvenc" else ["libx264"]
    falhas = []
    for tentativa, enc_tent in enumerate(ordem, 1):
        if destino.exists():
            try:
                destino.unlink()
            except OSError:
                pass
        proc = executar(_montar(enc_tent), cwd=pasta_trabalho, timeout=3600,
                        silencioso=not mostrar_comando)
        texto = (proc.stdout or "").strip()
        if proc.returncode == 0 and destino.exists() and destino.stat().st_size > 0:
            if tentativa > 1:
                log(f"        (o codificador {ordem[0]} falhou; corte refeito com {enc_tent})")
            return destino
        if proc.returncode == 0:
            falhas.append((enc_tent, 0, "o ffmpeg terminou sem erro, mas o arquivo de saida nao foi criado"))
        else:
            falhas.append((enc_tent, proc.returncode, texto or "(o ffmpeg nao escreveu nenhuma mensagem)"))

    # Ultima tentativa: repete com log detalhado e grava tudo ao lado do corte,
    # para que uma falha nunca mais apareca sem explicacao.
    detalhe = pasta_trabalho / "erro-ffmpeg.txt"
    try:
        cmd_diag = _montar(ordem[-1])
        i_log = cmd_diag.index("-loglevel")
        cmd_diag[i_log + 1] = "warning"
        proc_diag = executar(cmd_diag, cwd=pasta_trabalho, timeout=3600, silencioso=True)
        detalhe.write_text(
            "comando:\n" + " ".join(str(c) for c in cmd_diag) +
            "\n\ncodigo de saida: " + str(proc_diag.returncode) +
            "\n\n" + (proc_diag.stdout or "(sem saida)"),
            encoding="utf-8",
        )
        if proc_diag.returncode == 0 and destino.exists() and destino.stat().st_size > 0:
            log(f"        (corte concluido na verificacao final; detalhes em {detalhe.name})")
            return destino
    except Exception:  # noqa: BLE001
        detalhe = None

    resumo = "; ".join(
        f"{enc_} -> " + (f"codigo {rc}: {msg[:400]}" if rc else msg)
        for enc_, rc, msg in falhas
    )
    raise RuntimeError(
        f"FFmpeg falhou no corte de {inicio:.1f}s ({duracao:.1f}s).\n"
        f"  {resumo}"
        + (f"\n  Log completo: {detalhe}" if detalhe else "")
    )


def verificar_ffmpeg() -> dict:
    """Confere se o FFmpeg existe e tem o filtro de legendas (libass)."""
    resultado = {"ffmpeg": None, "subtitles": False, "encoder": None, "versao": None}
    try:
        binario = ffmpeg_bin()
        resultado["ffmpeg"] = binario
        proc = executar([binario, "-hide_banner", "-version"], timeout=60)
        primeira = (proc.stdout or "").splitlines()[0] if proc.stdout else ""
        resultado["versao"] = primeira.replace("ffmpeg version", "").strip()[:40]
        filtros = executar([binario, "-hide_banner", "-filters"], timeout=60)
        resultado["subtitles"] = " subtitles " in (filtros.stdout or "")
        resultado["encoder"] = detectar_encoder("auto")
    except Exception as exc:  # noqa: BLE001
        resultado["erro"] = str(exc)
    return resultado


__all__ = [
    "FORMATOS",
    "dimensoes_saida",
    "renderizar_corte",
    "detectar_encoder",
    "verificar_ffmpeg",
    "humano_tamanho",
]
