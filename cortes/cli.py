# -*- coding: utf-8 -*-
"""Fluxo completo: baixar trecho -> transcrever -> escolher melhores partes -> legendar -> renderizar."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

from . import analysis, download, render, subtitles, transcribe, util
from .subtitles import ESTILOS, ESTILO_PADRAO
from .util import Cronometro, etapa, hhmmss, hhmmss_curto, humano_tamanho, log, nome_seguro

TOTAL_ETAPAS = 7


@dataclass
class Config:
    url: str
    inicio: float | None = None
    fim: float | None = None
    n_cortes: int = 6
    dur_alvo: float = 75.0
    dur_min: float | None = None
    dur_max: float | None = None
    formato: str = "vertical"
    estilo: str = ESTILO_PADRAO
    pasta_saida: Path = field(default_factory=lambda: Path.cwd() / "saida")
    pasta_trabalho: Path = field(default_factory=lambda: util.RAIZ / "trabalho")
    modelo: str = "small"
    idioma: str = "pt"
    dispositivo: str = "auto"
    cookies: Path | None = None
    cookies_navegador: str | None = None
    altura_max: int = 1080
    base_vertical: int = 1080
    encoder: str = "auto"
    crf: int = 20
    normalizar_audio: bool = True
    legenda: bool = True
    margem_legenda: float | None = None
    palavras_bloco: int = 3
    chars_bloco: int = 16
    maiusculas: bool | None = None
    so_analisar: bool = False
    abrir_pasta: bool = False
    nomear_por: str = "fala"          # "fala" = nome pelo assunto | "numero" = sequencia
    debug: bool = False
    prompt: str | None = None
    passo_busca: float = 5.0
    reprocessar: bool = False

    def __post_init__(self):
        self.pasta_saida = Path(self.pasta_saida)
        self.pasta_trabalho = Path(self.pasta_trabalho)
        if self.dur_min is None:
            self.dur_min = max(20.0, self.dur_alvo * 0.60)
        if self.dur_max is None:
            self.dur_max = self.dur_alvo * 1.27


class Cancelado(Exception):
    """Levantado quando o usuario pede para parar (usado pela interface grafica)."""


def _nome_base_corte(c, indice: int, cfg: Config, slug_video: str, usados: set) -> str:
    """Nome do arquivo do corte, sem extensao.

    Padrao: o assunto da fala -> "03_como-aprender-classes-gramaticais".
    Alternativa (--nomes numero): "titulodovideo_03".
    """
    if getattr(cfg, "nomear_por", "fala") == "numero":
        base = f"{slug_video}_{indice:02d}"
    else:
        tema = nome_seguro(util.slug_de_fala(getattr(c, "texto", "")), 58)
        base = f"{indice:02d}_{tema}"
    if base.lower() in usados:          # dois cortes com o mesmo assunto
        j = 2
        while f"{base}_{j}".lower() in usados:
            j += 1
        base = f"{base}_{j}"
    return base


# ------------------------------------------------------------------ cache ---


def _chave_cache(video: Path, modelo: str, idioma: str) -> dict:
    st = video.stat()
    return {"arquivo": video.name, "bytes": st.st_size, "mtime": int(st.st_mtime),
            "modelo": modelo, "idioma": idioma}


def _ler_cache(caminho: Path, chave: dict):
    if not caminho.exists():
        return None
    try:
        dados = json.loads(caminho.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return None
    return dados if dados.get("_chave") == chave else None


def _salvar_cache(caminho: Path, chave: dict, dados: dict) -> None:
    caminho.write_text(json.dumps({"_chave": chave, **dados}, ensure_ascii=False), encoding="utf-8")


# ------------------------------------------------------------------ fluxo ---


def _pid_vivo(pid: int) -> bool:
    """True se o processo ainda existe (nao mata nada, so consulta)."""
    try:
        import ctypes

        SYNCHRONIZE = 0x00100000
        h = ctypes.windll.kernel32.OpenProcess(SYNCHRONIZE, False, int(pid))
        if h:
            ctypes.windll.kernel32.CloseHandle(h)
            return True
        return False
    except Exception:  # noqa: BLE001
        return False


def _travar_execucao(pasta_trabalho: Path) -> Path:
    """Impede duas geracoes ao mesmo tempo na mesma pasta de trabalho.

    Duas execucoes escrevem o mesmo `corte_01/legenda.ass` e o mesmo mp4 final;
    o ffmpeg que perde a corrida termina com erro - e, com `-loglevel error`,
    as vezes sem escrever mensagem nenhuma, que foi o "FFmpeg falhou" vazio.
    """
    trava = Path(pasta_trabalho) / ".executando.json"
    if trava.exists():
        try:
            dados = json.loads(trava.read_text(encoding="utf-8"))
            pid = int(dados.get("pid", 0))
        except Exception:  # noqa: BLE001
            pid = 0
        if pid and pid != os.getpid() and _pid_vivo(pid):
            raise SystemExit(
                "Ja existe uma geracao de cortes em andamento (processo "
                f"{pid}). Espere ela terminar ou feche a outra janela do programa."
            )
    trava.write_text(json.dumps({"pid": os.getpid()}), encoding="utf-8")
    return trava


def executar_pipeline(cfg: Config, ao_log=None, ao_progresso=None, cancelado=None) -> dict:
    """Envolve a execucao com a trava de instancia unica (veja _travar_execucao)."""
    Path(cfg.pasta_trabalho).mkdir(parents=True, exist_ok=True)
    trava = _travar_execucao(cfg.pasta_trabalho)
    try:
        return _executar_pipeline(cfg, ao_log=ao_log, ao_progresso=ao_progresso, cancelado=cancelado)
    finally:
        try:
            trava.unlink()
        except OSError:
            pass


def _executar_pipeline(cfg: Config, ao_log=None, ao_progresso=None, cancelado=None) -> dict:
    """Roda tudo e devolve um dicionario com os resultados. ao_log(texto) recebe cada linha."""
    cron = Cronometro()
    linhas = []

    def escrever(msg=""):
        linhas.append(str(msg))
        if ao_log:
            ao_log(str(msg))
        else:
            log(msg)

    def conferir_cancelamento():
        if cancelado and cancelado():
            raise Cancelado("Operacao cancelada pelo usuario.")

    def progresso(pct, texto):
        if ao_progresso:
            ao_progresso(pct, texto)

    cfg.pasta_saida.mkdir(parents=True, exist_ok=True)
    cfg.pasta_trabalho.mkdir(parents=True, exist_ok=True)

    # ---------------------------------------------------------- etapa 1 ----
    etapa(1, TOTAL_ETAPAS, "Lendo os dados do video")
    progresso(2, "Lendo dados do video...")
    info = download.obter_info(cfg.url, cfg.cookies, cfg.cookies_navegador)
    escrever(f"  Video : {info['titulo']}")
    if info.get("canal"):
        escrever(f"  Canal : {info['canal']}")
    dur_video = info.get("duracao")
    if dur_video:
        escrever(f"  Duracao do video: {hhmmss_curto(dur_video)}")
    ini = cfg.inicio or 0.0
    fim = cfg.fim
    if fim is None and dur_video:
        fim = float(dur_video)
    if fim is not None and fim <= ini:
        raise SystemExit(f"Trecho invalido: inicio ({hhmmss(ini)}) depois do fim ({hhmmss(fim)}).")
    escrever(f"  Trecho escolhido: {hhmmss(ini)} -> {'fim' if fim is None else hhmmss(fim)}")
    conferir_cancelamento()

    # ---------------------------------------------------------- etapa 2 ----
    etapa(2, TOTAL_ETAPAS, "Baixando o trecho do video")
    progresso(8, "Baixando o trecho...")
    slug = nome_seguro(info["titulo"], 40)
    video = download.baixar_trecho(
        cfg.url,
        cfg.pasta_trabalho / f"video_{slug}",
        inicio=ini,
        fim=fim,
        altura_max=cfg.altura_max,
        cookies=cfg.cookies,
        cookies_navegador=cfg.cookies_navegador,
        pasta_cache=cfg.pasta_trabalho / ".cache",
    )
    meta = util.info_video(video)
    dur_real = meta["duracao"] or 0.0
    escrever(f"  Arquivo: {video.name} ({meta['largura']}x{meta['altura']}, "
             f"{hhmmss_curto(dur_real)}, {humano_tamanho(video.stat().st_size)})")
    conferir_cancelamento()

    # ---------------------------------------------------------- etapa 3 ----
    etapa(3, TOTAL_ETAPAS, "Extraindo audio e transcrevendo a fala")
    progresso(18, "Extraindo audio...")
    wav = transcribe.extrair_audio(video, cfg.pasta_trabalho / f"{video.stem}.wav")
    chave = _chave_cache(video, cfg.modelo, cfg.idioma)
    cache_tra = cfg.pasta_trabalho / f"{video.stem}.transcricao.json"
    dados = None if cfg.reprocessar else _ler_cache(cache_tra, chave)
    if dados:
        escrever("  Transcricao reaproveitada do cache (use --reprocessar para refazer).")
        tra = dados["transcricao"]
        energia = dados["energia"]
    else:
        progresso(22, f"Transcrevendo com o modelo '{cfg.modelo}' (pode demorar)...")
        tra = transcribe.transcrever(
            wav, modelo=cfg.modelo, idioma=cfg.idioma, dispositivo=cfg.dispositivo, prompt=cfg.prompt
        )
        escrever("  Medindo a energia do audio (risadas, enfases, picos)...")
        energia = transcribe.energia_do_audio(wav)
        _salvar_cache(cache_tra, chave, {"transcricao": tra, "energia": energia})
    n_palavras = len(tra["palavras"])
    if cfg.idioma and str(cfg.idioma).lower() not in ("auto", "detectar"):
        escrever(f"  Idioma: {cfg.idioma} (fixado por --idioma; use --idioma auto para detectar sozinho)")
        escrever(f"  Certeza do idioma: {tra.get('prob_idioma', 0) * 100:.0f}%")
    else:
        escrever(f"  Idioma detectado: {tra['idioma']} ({tra.get('prob_idioma', 0) * 100:.0f}% de certeza)")
    escrever(f"  {n_palavras} palavras com marcação de tempo")
    # confianca media: e o melhor sinal de "vale usar um modelo maior"
    probs = [p.get("prob", 1.0) for p in tra["palavras"]]
    if probs:
        confianca = sum(probs) / len(probs)
        if confianca < 0.80:
            escrever(f"  Confianca da transcricao: {confianca * 100:.0f}% (baixa)")
            escrever("  Dica: repita com --modelo medium (ou large-v3) para legenda mais fiel.")
        else:
            escrever(f"  Confianca da transcricao: {confianca * 100:.0f}%")
    if n_palavras < 5:
        raise RuntimeError(
            "Quase nenhuma fala foi reconhecida nesse trecho. Verifique se ha voz no video, "
            "se o idioma esta correto (--idioma) ou tente um modelo maior (--modelo medium)."
        )
    conferir_cancelamento()

    # ---------------------------------------------------------- etapa 4 ----
    etapa(4, TOTAL_ETAPAS, "Analisando quais partes tem mais potencial")
    progresso(40, "Procurando os melhores trechos...")
    cortes, todos = analysis.analisar(
        tra["palavras"], tra["segmentos"], energia, dur_real,
        n_cortes=cfg.n_cortes, dur_alvo=cfg.dur_alvo, dur_min=cfg.dur_min, dur_max=cfg.dur_max,
        passo=cfg.passo_busca,
    )
    if not cortes:
        raise RuntimeError("Nao foi possivel encontrar trechos validos (video curto demais?).")
    escrever("")
    escrever("  NOTA  INICIO      FIM         DUR   PRINCIPAIS SINAIS")
    escrever("  " + "-" * 74)
    for i, c in enumerate(cortes, 1):
        sinais = "; ".join(c.motivos[:2])
        escrever(f"  {c.score:5.1f} {hhmmss(c.inicio)}  {hhmmss(c.fim)}  {c.duracao:4.0f}s  {sinais}")
    if len(cortes) < cfg.n_cortes:
        escrever("")
        escrever(f"  Obs.: foram pedidos {cfg.n_cortes} cortes, mas o trecho permite {len(cortes)} sem repetir")
        escrever("  conteudo (a sobreposicao maxima entre dois cortes e de 15%). Para ter mais:")
        escrever("  aumente o trecho com --inicio/--fim, reduza --duracao ou use --cortes menor.")
    conferir_cancelamento()

    resultado = {
        "video": info,
        "trecho": {"inicio": ini, "fim": fim},
        "arquivo_baixado": str(video),
        "duracao_arquivo": dur_real,
        "transcricao_resumo": {"idioma": tra["idioma"], "palavras": n_palavras},
        "cortes": [],
        "pasta_saida": str(cfg.pasta_saida),
    }

    if cfg.so_analisar:
        escrever("")
        escrever("  Modo --so-analisar: nenhum video foi renderizado.")
        resultado["somente_analise"] = True
        _salvar_relatorio(cfg, resultado, info, tra, linhas, tempo=cron.passou())
        return resultado

    # ---------------------------------------------------------- etapa 5 ----
    etapa(5, TOTAL_ETAPAS, "Preparando legendas coloridas")
    progresso(45, "Montando as legendas...")
    largura_out, altura_out = render.dimensoes_saida(cfg.formato, meta["largura"], meta["altura"], cfg.base_vertical)
    escrever(f"  Formato de saida: {cfg.formato} -> {largura_out}x{altura_out}")
    if cfg.legenda:
        escrever(f"  Estilo da legenda: {cfg.estilo} ({ESTILOS.get(cfg.estilo, ESTILOS[ESTILO_PADRAO])['descricao']})")
    else:
        escrever("  Legendas desativadas.")

    enc = render.detectar_encoder(cfg.encoder)
    escrever(f"  Codificador de video: {enc}" + (" (GPU)" if enc == "h264_nvenc" else " (CPU)"))

    # ---------------------------------------------------------- etapa 6 ----
    etapa(6, TOTAL_ETAPAS, "Renderizando os cortes")
    renderizados = []
    usados = set()
    for i, c in enumerate(cortes, 1):
        conferir_cancelamento()
        base = _nome_base_corte(c, i, cfg, slug, usados)
        usados.add(base.lower())
        nome = f"{base}.mp4"
        destino = cfg.pasta_saida / nome
        pasta_corte = cfg.pasta_trabalho / f"corte_{i:02d}"
        progresso(45 + int(45 * (i - 1) / max(1, len(cortes))), f"Renderizando corte {i}/{len(cortes)}...")
        escrever("")
        escrever(f"  [{i}/{len(cortes)}] {hhmmss(c.inicio)} -> {hhmmss(c.fim)} "
                 f"({c.duracao:.0f}s, nota {c.score:.1f}) -> {nome}")
        ass_final = None
        ass = None
        if cfg.legenda:
            ass = subtitles.gerar_ass(
                tra["palavras"],
                cfg.pasta_trabalho / f"corte_{i:02d}.ass",
                largura=largura_out,
                altura=altura_out,
                estilo=cfg.estilo,
                ini=c.inicio,
                fim=c.fim,
                margem_vertical_pct=cfg.margem_legenda,
                max_palavras=cfg.palavras_bloco,
                max_chars=cfg.chars_bloco,
                maiusculas=cfg.maiusculas,
            )
            ass_final = cfg.pasta_saida / f"{base}.ass"
            shutil.copyfile(ass, ass_final)
        t0 = time.time()
        render.renderizar_corte(
            video, c.inicio, c.duracao, destino, pasta_corte,
            ass=ass, formato=cfg.formato, dims=(largura_out, altura_out),
            encoder=cfg.encoder, crf=cfg.crf, normalizar_audio=cfg.normalizar_audio,
            mostrar_comando=cfg.debug,
        )
        tam = destino.stat().st_size
        escrever(f"        Pronto em {time.time() - t0:.0f}s | {humano_tamanho(tam)}")
        item = {
            "numero": i,
            "arquivo": str(destino),
            "arquivo_legenda": str(ass_final) if ass_final else None,
            "inicio": round(c.inicio, 2),
            "fim": round(c.fim, 2),
            "duracao": round(c.duracao, 2),
            "nota": c.score,
            "motivos": c.motivos,
            "metricas": c.metricas,
            "texto": c.texto,
            "bytes": tam,
        }
        resultado["cortes"].append(item)
        renderizados.append(item)

    # ---------------------------------------------------------- etapa 7 ----
    etapa(7, TOTAL_ETAPAS, "Salvando o relatorio")
    progresso(95, "Salvando relatorio...")
    resultado["tempo_total"] = cron.passou()
    caminho_rel = _salvar_relatorio(cfg, resultado, info, tra, linhas, tempo=cron.passou())
    progresso(100, "Concluido!")
    escrever("")
    escrever("=" * 68)
    escrever(f"  CONCLUIDO em {cron.passou()}: {len(renderizados)} cortes em")
    escrever(f"  {cfg.pasta_saida}")
    escrever(f"  Relatorio: {relatorio_txt(cfg)}")
    escrever("=" * 68)

    if cfg.abrir_pasta:
        abrir_no_explorer(cfg.pasta_saida)

    resultado["relatorio_txt"] = str(relatorio_txt(cfg))
    resultado["relatorio_json"] = str(relatorio_json(cfg))
    resultado["log"] = linhas
    return resultado


# ------------------------------------------------------------- relatorios --


def relatorio_txt(cfg: Config) -> Path:
    return cfg.pasta_saida / "RELATORIO-cortes.txt"


def relatorio_json(cfg: Config) -> Path:
    return cfg.pasta_saida / "relatorio-cortes.json"


def _salvar_relatorio(cfg: Config, resultado, info, tra, linhas, tempo="") -> Path:
    relatorio_json(cfg).write_text(
        json.dumps({**resultado, "config": _cfg_para_dict(cfg), "log": linhas}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    L = []
    L.append("=" * 74)
    L.append("  RELATORIO DE CORTES PARA REDES SOCIAIS")
    L.append("=" * 74)
    L.append(f"Video      : {info['titulo']}")
    if info.get("canal"):
        L.append(f"Canal      : {info['canal']}")
    L.append(f"Link       : {info['url']}")
    ini = resultado["trecho"]["inicio"] or 0
    fim = resultado["trecho"]["fim"]
    L.append(f"Trecho     : {hhmmss(ini)} -> {'fim do video' if fim is None else hhmmss(fim)}"
             f"  ({hhmmss_curto((fim or ini) - ini)} analisados)")
    L.append(f"Transcricao: {resultado['transcricao_resumo']['palavras']} palavras | "
             f"idioma {resultado['transcricao_resumo']['idioma']}")
    L.append(f"Ajustes    : formato {cfg.formato} | legenda '{cfg.estilo}' | alvo {cfg.dur_alvo:.0f}s por corte")
    L.append(f"Cortes     : {len(resultado['cortes'])}")
    L.append(f"Tempo total: {tempo or resultado.get('tempo_total', '')}")
    L.append("")

    for item in resultado["cortes"]:
        ini_abs = (ini or 0) + item["inicio"]
        fim_abs = (ini or 0) + item["fim"]
        L.append("-" * 74)
        L.append(f"CORTE {item['numero']:02d}   (nota {item['nota']}/100)   {item['duracao']:.0f} segundos")
        L.append(f"  Arquivo        : {Path(item['arquivo']).name}")
        L.append(f"  No video       : {hhmmss_abs(ini_abs)} ate {hhmmss_abs(fim_abs)}")
        L.append(f"  Tamanho        : {humano_tamanho(item['bytes'])}")
        L.append("  Por que foi escolhido:")
        for m in item["motivos"]:
            L.append(f"    - {m}")
        m = item["metricas"]
        L.append(f"  Numeros        : fala {m.get('fala_pct')}% do tempo, "
                 f"{m.get('palavras_por_seg')} palavras/s, picos de audio em {m.get('picos_pct')}% do trecho")
        L.append("  Fala do trecho :")
        texto = item.get("texto") or ""
        for pedaco in _quebrar(texto, 92):
            L.append(f"    {pedaco}")
        L.append("")

    L.append("=" * 74)
    L.append("  DICAS DE USO")
    L.append("=" * 74)
    L.append("  * Os arquivos .mp4 ja estao no formato pronto para postar (legenda queimada no video).")
    L.append("  * Os .ass ao lado de cada corte guardam so a legenda, caso queira reeditar.")
    L.append("  * Gostou de um corte? Aumente a quantidade com:  --cortes 8")
    L.append("  * Faltaram cortes? O trecho e curto para tantos cortes sem repetir conteudo:")
    L.append("    aumente o trecho (--inicio/--fim) ou reduza --duracao.")
    L.append("  * Quer outro visual de legenda?  --estilo referencia | tiktok | neon | karaoke | limpo | arcoiris")
    L.append("  * Quer cortes mais longos/curtos?  --duracao 45   (ou 90)")
    L.append("=" * 74)
    relatorio_txt(cfg).write_text("\n".join(L) + "\n", encoding="utf-8-sig")
    return relatorio_txt(cfg)


def hhmmss_abs(t: float) -> str:
    return hhmmss(max(0.0, float(t)))


def _quebrar(texto: str, largura: int):
    palavras = (texto or "").split()
    linha = ""
    for p in palavras:
        if len(linha) + len(p) + 1 > largura:
            yield linha
            linha = p
        else:
            linha = f"{linha} {p}".strip()
    if linha:
        yield linha
    if not palavras:
        yield "(sem fala reconhecida nesse trecho)"


def _cfg_para_dict(cfg: Config) -> dict:
    d = {}
    for campo, valor in vars(cfg).items():
        d[campo] = str(valor) if isinstance(valor, Path) else valor
    return d


# ------------------------------------------------------------------- util ---


def abrir_no_explorer(pasta: Path) -> None:
    pasta = Path(pasta)
    try:
        if sys.platform.startswith("win"):
            os.startfile(str(pasta))  # noqa: S606
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(pasta)])
        else:
            subprocess.Popen(["xdg-open", str(pasta)])
    except Exception as exc:  # noqa: BLE001
        log(f"  (nao consegui abrir a pasta automaticamente: {exc})")
