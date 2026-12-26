# -*- coding: utf-8 -*-
"""Download de um trecho de video do YouTube (ou outro site aceito pelo yt-dlp)."""
from __future__ import annotations

import os
import re
from pathlib import Path

from .util import executar, hhmmss, info_video, log, parse_tempo


class ErroDownload(RuntimeError):
    pass


def _opcoes_base(cookies=None, cookies_navegador=None, silencioso=True, pasta_cache=None):
    op = {
        "quiet": silencioso,
        "no_warnings": silencioso,
        "noprogress": silencioso,
        "retries": 5,
        "fragment_retries": 5,
        "socket_timeout": 30,
        "nocheckcertificate": True,
        "ignoreerrors": False,
        "no_color": True,
    }
    # NOTA (testado nesta maquina, ffmpeg 9.0.1): passar
    # external_downloader_args={'ffmpeg_i1': ['-extension_picky', '0']} (a sugestao
    # que circula nos issues do yt-dlp) faz o ffmpeg falhar com "ffmpeg exited with
    # code 2880417800". Sem esses argumentos o download funciona. Nao reintroduzir.
    # Cliente do player do YouTube (ex.: "tv", "android", "ios"): em servidores na
    # nuvem o IP e bloqueado como "bot" e trocar o cliente as vezes contorna.
    cliente_player = os.environ.get("YT_PLAYER_CLIENT", "").strip()
    if cliente_player:
        op["extractor_args"] = {
            "youtube": {"player_client": [c.strip() for c in cliente_player.split(",") if c.strip()]}
        }
    if cookies:
        op["cookiefile"] = str(cookies)
    if cookies_navegador:
        op["cookiesfrombrowser"] = (str(cookies_navegador),)
    if pasta_cache:
        op["cachedir"] = str(pasta_cache)
    return op


def normalizar_url(url: str) -> str:
    url = (url or "").strip().strip('"').strip("'")
    if not url:
        raise ErroDownload("Informe o link do video.")
    if not re.match(r"^[a-zA-Z]+://", url):
        # aceita apenas o ID do video
        if re.fullmatch(r"[A-Za-z0-9_-]{11}", url):
            return f"https://www.youtube.com/watch?v={url}"
        raise ErroDownload(f"Link invalido: {url!r}")
    return url


def obter_info(url: str, cookies=None, cookies_navegador=None, silencioso=True):
    """Metadados do video, sem baixar a midia."""
    import yt_dlp

    url = normalizar_url(url)
    op = _opcoes_base(cookies, cookies_navegador, silencioso)
    op.update({"skip_download": True, "format": None})
    try:
        with yt_dlp.YoutubeDL(op) as ydl:
            info = ydl.extract_info(url, download=False)
    except Exception as exc:  # noqa: BLE001
        raise ErroDownload(_mensagem_amigavel(exc)) from exc
    if info is None:
        raise ErroDownload("Nao foi possivel ler os dados do video (link privado ou removido?).")
    if info.get("_type") == "playlist":
        entradas = [e for e in (info.get("entries") or []) if e]
        if not entradas:
            raise ErroDownload("A playlist informada esta vazia.")
        info = entradas[0]
    return {
        "id": info.get("id"),
        "titulo": info.get("title") or "video",
        "canal": info.get("uploader") or info.get("channel") or "",
        "duracao": info.get("duration"),
        "url": info.get("webpage_url") or url,
    }


def _mensagem_amigavel(exc: Exception) -> str:
    txt = str(exc)
    if "Sign in to confirm" in txt or "bot" in txt.lower():
        return (
            "O YouTube pediu confirmacao de login (protecao anti-bot).\n"
            "   Solucao: rode com --cookies-navegador chrome (ou edge/firefox), "
            "logado no navegador, ou exporte os cookies com a extensao "
            "'Get cookies.txt' e use --cookies arquivo.txt"
        )
    if "Private video" in txt or "members-only" in txt:
        return "O video e privado / so para membros do canal."
    if "Video unavailable" in txt:
        return "Video indisponivel (removido, bloqueado por regiao ou por direitos autorais)."
    if "ffmpeg exited with code" in txt or "ffmpeg" in txt.lower():
        return (
            "O FFmpeg falhou ao cortar/juntar o trecho baixado.\n"
            "   Causas comuns: trecho muito longo, video em resolucao alta ou muitos "
            "fragmentos. O programa ja tenta de novo de formas alternativas; se todas "
            "falharem, tente um trecho menor (--fim mais perto do --inicio), "
            "uma altura menor (--altura-max 720) ou atualize o yt-dlp:\n"
            "   .venv\\Scripts\\python.exe -m pip install -U yt-dlp"
        )
    return txt


def _marca_trecho(inicio, fim) -> str:
    """Sufixo que identifica o trecho dentro do nome do arquivo.

    Sem isso, dois trechos diferentes do mesmo video caem no mesmo arquivo e o
    segundo pedido acaba reaproveitando o download do primeiro.
    """
    if inicio is None and fim is None:
        return "completo"

    def marca(t):
        t = max(0, int(round(t)))
        h, r = divmod(t, 3600)
        m, s = divmod(r, 60)
        return f"{h:02d}h{m:02d}m{s:02d}"

    ini = marca(inicio or 0)
    f = "fim" if fim is None else marca(fim)
    return f"{ini}-{f}"


def _variacoes_formato(altura_max: int, duracao_trecho: float | None = None, fragmentos: int = 4) -> list:
    """Formas de baixar o trecho, da mais precisa para a mais resistente.

    Quando o ffmpeg falha ao cortar/juntar ("ffmpeg exited with code ..."), trocar de
    estrategia costuma resolver. Em trechos longos, o corte preciso obriga o ffmpeg a
    re-encodar tudo (minutos de CPU) e costuma ser justamente a que falha — por isso,
    acima de LIMITE_REENCODE segundos, a ordem comeca pelo corte por keyframe
    (praticamente instantaneo; o trecho pode comecar alguns segundos antes).
    """
    LIMITE_REENCODE = 15 * 60
    f_separado = (f"bv*[height<={altura_max}][ext=mp4]+ba[ext=m4a]/"
                  f"bv*[height<={altura_max}]+ba")
    f_unico = f"b[height<={altura_max}][ext=mp4]/b[height<={altura_max}]/b"
    preciso = {
        "rotulo": "video+audio separados, corte preciso",
        "op": {"format": f_separado, "force_keyframes_at_cuts": True,
               "concurrent_fragment_downloads": fragmentos},
    }
    keyframe = {
        "rotulo": "corte por keyframe (sem re-encode, mais resistente)",
        "op": {"format": f_separado, "force_keyframes_at_cuts": False,
               "concurrent_fragment_downloads": fragmentos},
    }
    ordem = [preciso, keyframe]
    if duracao_trecho and duracao_trecho > LIMITE_REENCODE:
        ordem = [keyframe, preciso]
        log(f"  Trecho longo ({duracao_trecho / 60:.0f} min): comecando pelo corte rapido, "
            "sem re-encode (pode comecar alguns segundos antes do ponto pedido).")
    ordem += [
        {
            "rotulo": "baixando com o proprio ffmpeg",
            "op": {"format": f_separado, "force_keyframes_at_cuts": False,
                   "downloader": "ffmpeg", "concurrent_fragment_downloads": 1},
        },
        {
            "rotulo": "arquivo unico (sem juntar faixas)",
            "op": {"format": f_unico, "force_keyframes_at_cuts": False,
                   "concurrent_fragment_downloads": 1},
        },
        {
            "rotulo": "qualidade mais baixa",
            "op": {"format": "b[ext=mp4]/b/w", "force_keyframes_at_cuts": False,
                   "concurrent_fragment_downloads": 1},
        },
    ]
    return ordem


def _conferir_duracao(mp4: Path, esperada: float | None) -> tuple:
    """Confere se o arquivo baixado tem o tamanho pedido.

    O yt-dlp pode dar o download como bem-sucedido e entregar um arquivo
    truncado (aconteceu: pedido de 28 min virou um mp4 de 5 s). Sem esta checagem
    o programa seguiria adiante e a transcricao falharia com "nenhuma fala
    reconhecida", escondendo a causa real.

    Devolve (aceitavel, duracao, motivo).
    """
    if not esperada or esperada <= 0:
        return True, 0.0, ""
    try:
        duracao = float(info_video(mp4).get("duracao") or 0.0)
    except Exception:  # noqa: BLE001
        return True, 0.0, ""
    if duracao <= 0.5:
        return False, duracao, "arquivo sem video legivel"
    if duracao < esperada - 5.0:
        return False, duracao, (f"veio truncado: {hhmmss(duracao)} em vez de "
                                f"{hhmmss(esperada)} pedidos")
    return True, duracao, ""


def baixar_trecho(
    url: str,
    destino_sem_ext: Path,
    inicio=None,
    fim=None,
    altura_max: int = 1080,
    cookies=None,
    cookies_navegador=None,
    silencioso=True,
    pasta_cache=None,
) -> Path:
    """Baixa apenas o intervalo [inicio, fim] do video.

    Devolve o caminho do .mp4 resultante. Se o MESMO trecho ja tiver sido
    baixado antes, reaproveita o arquivo. Se uma forma de baixar falhar, tenta
    as alternativas antes de desistir.
    """
    import yt_dlp

    destino_sem_ext = Path(destino_sem_ext)
    marca = _marca_trecho(inicio, fim)
    if not destino_sem_ext.name.endswith(marca):
        destino_sem_ext = destino_sem_ext.with_name(f"{destino_sem_ext.name}_{marca}")
    destino_sem_ext.parent.mkdir(parents=True, exist_ok=True)
    mp4 = destino_sem_ext.with_suffix(".mp4")
    if mp4.exists() and mp4.stat().st_size > 100_000:
        log(f"  Reaproveitando download existente: {mp4.name}")
        return mp4

    url = normalizar_url(url)
    ini = max(0.0, float(inicio or 0.0))
    f = float(fim) if fim is not None else None
    if f is not None and f <= ini:
        raise ErroDownload(f"Tempo final ({hhmmss(f)}) menor ou igual ao inicial ({hhmmss(ini)}).")

    def limpar_parciais():
        for parcial in destino_sem_ext.parent.glob(destino_sem_ext.name + ".*"):
            if parcial != mp4:
                try:
                    parcial.unlink()
                except OSError:
                    pass

    tentativas = _variacoes_formato(altura_max, duracao_trecho=(f - ini) if f is not None else None,
                                    fragmentos=4)
    esperada = (f - ini) if f is not None else None
    erros = []
    for numero, tentativa in enumerate(tentativas, 1):
        op = _opcoes_base(cookies, cookies_navegador, silencioso, pasta_cache)
        op.update(tentativa["op"])
        op.update(
            {
                "outtmpl": str(destino_sem_ext) + ".%(ext)s",
                "merge_output_format": "mp4",
                "overwrites": True,
            }
        )
        if f is not None or inicio is not None:
            op["download_ranges"] = yt_dlp.utils.download_range_func(None, [(ini, f)])

        if numero == 1:
            log(f"  Baixando trecho {hhmmss(ini)} -> {'fim do video' if f is None else hhmmss(f)}")
        else:
            log(f"  Tentando de outra forma ({numero}/{len(tentativas)}): {tentativa['rotulo']}")

        try:
            with yt_dlp.YoutubeDL(op) as ydl:
                ydl.extract_info(url, download=True)
        except Exception as exc:  # noqa: BLE001
            limpar_parciais()
            erros.append(f"{tentativa['rotulo']}: {exc}")
            continue

        if not mp4.exists():
            candidatos = sorted(
                (p for p in destino_sem_ext.parent.glob(destino_sem_ext.name + ".*")
                 if p.suffix.lower() in (".mp4", ".mkv", ".webm", ".mov")),
                key=lambda p: p.stat().st_size,
                reverse=True,
            )
            if not candidatos:
                erros.append(f"{tentativa['rotulo']}: nenhum arquivo de video foi gerado")
                limpar_parciais()
                continue
            mp4 = candidatos[0]

        if mp4.stat().st_size > 50_000:
            aceitavel, duracao, motivo = _conferir_duracao(mp4, esperada)
            if aceitavel:
                if numero > 1:
                    log(f"  Deu certo na tentativa {numero} ({tentativa['rotulo']}).")
                log(f"  Arquivo baixado: {mp4.name}"
                    + (f" ({hhmmss(duracao)})" if duracao else ""))
                return mp4
            log(f"  Esta tentativa veio incompleta ({motivo}); tentando a proxima.")
            erros.append(f"{tentativa['rotulo']}: {motivo}")
        else:
            erros.append(f"{tentativa['rotulo']}: arquivo muito pequeno ({mp4.stat().st_size} bytes)")
        try:
            mp4.unlink()
        except OSError:
            pass

    raise ErroDownload(
        "Nao consegui baixar esse trecho depois de tentar de "
        f"{len(tentativas)} formas diferentes.\n   " + "\n   ".join(erros[-2:])
    )
