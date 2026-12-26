# -*- coding: utf-8 -*-
"""
Cortes Virais - corta um trecho de um video do YouTube em varios cortes
verticais legendados, prontos para TikTok, Reels, Shorts e Facebook.

Uso rapido:
    python cortes.py "https://youtu.be/XXXX" --inicio 5:00 --fim 25:00

Ajuda completa:
    python cortes.py --ajuda
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from cortes import cli, render, subtitles  # noqa: E402
from cortes.transcribe import MODELOS  # noqa: E402
from cortes.util import parse_tempo  # noqa: E402


def construir_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="cortes.py",
        description="Gera cortes verticais legendados a partir de um video do YouTube.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "EXEMPLOS\n"
            "  # trecho de 5min a 25min, 6 cortes de ~75s, legenda colorida, formato vertical\n"
            '  python cortes.py "https://youtu.be/XXXX" --inicio 5:00 --fim 25:00\n\n'
            "  # video inteiro, 8 cortes de ~45s, estilo branco/amarelo do TikTok\n"
            '  python cortes.py "https://youtu.be/XXXX" --cortes 8 --duracao 45 --estilo tiktok\n\n'
            "  # apenas mostrar os melhores trechos (nao renderiza nada)\n"
            '  python cortes.py "https://youtu.be/XXXX" --inicio 10:00 --fim 40:00 --so-analisar\n\n'
            "  # video que pede login no YouTube\n"
            '  python cortes.py "https://youtu.be/XXXX" --cookies-navegador chrome\n\n'
            "  # reprocessar tudo do zero (ignora o cache de transcricao)\n"
            '  python cortes.py "https://youtu.be/XXXX" --reprocessar\n'
        ),
    )
    p.add_argument("url", nargs="?", help="Link do video no YouTube (ou apenas o ID do video).")
    p.add_argument("--inicio", "-i", default=None, help="Tempo de inicio do trecho. Ex: 5:00, 90, 00:05:00 (padrao: 0)")
    p.add_argument("--fim", "-f", default=None, help="Tempo final do trecho. Ex: 25:00 (padrao: fim do video)")

    g = p.add_argument_group("cortes")
    g.add_argument("--cortes", "-n", type=int, default=6, help="Quantos cortes gerar (padrao: 6)")
    g.add_argument("--duracao", "-d", default="75", help="Duracao desejada de cada corte (padrao: 75s = 1min15)")
    g.add_argument("--duracao-min", default=None, help="Duracao minima de um corte (padrao: 60%% de --duracao)")
    g.add_argument("--duracao-max", default=None, help="Duracao maxima de um corte (padrao: 127%% de --duracao)")

    v = p.add_argument_group("video e legenda")
    v.add_argument("--formato", choices=list(render.FORMATOS), default="vertical",
                   help="Enquadramento de saida (padrao: vertical)")
    v.add_argument("--estilo", choices=list(subtitles.ESTILOS), default=subtitles.ESTILO_PADRAO,
                   help=f"Estilo da legenda colorida (padrao: {subtitles.ESTILO_PADRAO})")
    v.add_argument("--sem-legenda", action="store_true", help="Nao gerar legenda")
    v.add_argument("--margem-legenda", type=float, default=None,
                   help="Distancia da legenda ao rodape, em fracao da altura "
                        "(padrao: a margem propria do estilo, ex. 0.17 no 'referencia')")
    v.add_argument("--palavras-bloco", type=int, default=3,
                   help="Maximo de palavras na tela por vez (padrao: 3)")
    v.add_argument("--base-vertical", type=int, default=1080,
                   help="Largura do video vertical de saida (padrao: 1080; use 720 p/ arquivo menor)")
    v.add_argument("--min", dest="maiusculas", action="store_true", default=None,
                   help="Forcar legendas em MAIUSCULAS")
    v.add_argument("--sem-maiusculas", dest="maiusculas", action="store_false",
                   help="Manter minusculas como no audio")
    v.add_argument("--encoder", choices=["auto", "nvenc", "libx264"], default="auto",
                   help="Codificador de video (padrao: auto, usa a placa de video se puder)")
    v.add_argument("--crf", type=int, default=20, help="Qualidade: menor=melhor e maior arquivo (padrao: 20)")
    v.add_argument("--sem-normalizar-audio", dest="normalizar_audio", action="store_false",
                   default=True, help="Nao ajustar o volume para o padrao das redes sociais (-14 LUFS)")
    v.add_argument("--altura-max", type=int, default=1080, help="Altura maxima baixada do YouTube (padrao: 1080)")

    t = p.add_argument_group("transcricao")
    t.add_argument("--modelo", choices=MODELOS, default="small",
                   help="Modelo do Whisper: tiny/base/small/medium/large-v3 (padrao: small)")
    t.add_argument("--idioma", default="pt", help="Idioma da fala: pt, en, es, ou 'auto' (padrao: pt)")
    t.add_argument("--dispositivo", choices=["auto", "cuda", "cpu"], default="auto",
                   help="Onde rodar a transcricao (padrao: auto: usa a GPU se existir)")

    s = p.add_argument_group("saida e rede")
    s.add_argument("--saida", "-o", default=None, help="Pasta de saida (padrao: ./saida)")
    s.add_argument("--nomes", choices=["fala", "numero"], default="fala",
                   help="Nome dos arquivos: 'fala' usa o assunto da fala do trecho "
                        "(ex.: 03_como-aprender-classes-gramaticais.mp4) ou 'numero' "
                        "usa a sequencia (ex.: meuvideo_03.mp4). Padrao: fala")
    s.add_argument("--trabalho", default=None, help="Pasta de arquivos temporarios (padrao: ./trabalho)")
    s.add_argument("--cookies", default=None, help="Arquivo cookies.txt (para videos que exigem login)")
    s.add_argument("--cookies-navegador", default=None,
                   help="Pegar cookies do navegador: chrome, edge, firefox, brave...")
    s.add_argument("--so-analisar", action="store_true", help="So listar os melhores trechos, sem renderizar")
    s.add_argument("--reprocessar", action="store_true", help="Ignorar caches e refazer transcricao/analise")
    s.add_argument("--abrir", action="store_true", help="Abrir a pasta de saida ao terminar")
    s.add_argument("--debug", action="store_true", help="Mostrar os comandos executados (ffmpeg/yt-dlp)")
    p.add_argument("--ajuda", action="help", help="Mostrar esta ajuda (o -h padrao tambem funciona)")
    return p


def mostrar_estilos() -> None:
    print("\nEstilos de legenda disponiveis:\n")
    for nome, descricao in subtitles.listar_estilos():
        print(f"  {nome:<10} {descricao}")
    print("\nFormatos de video:\n")
    for nome, descricao in render.FORMATOS.items():
        print(f"  {nome:<14} {descricao}")
    print()


def principal(argv=None) -> int:
    parser = construir_parser()
    args = parser.parse_args(argv)

    if not args.url:
        parser.print_help()
        return 2

    if args.url.lower() in ("estilos", "ajuda-estilos"):
        mostrar_estilos()
        return 0

    if args.cortes < 1:
        print("O numero de cortes precisa ser pelo menos 1.", file=sys.stderr)
        return 2

    saude = render.verificar_ffmpeg()
    if not saude.get("ffmpeg"):
        print("ERRO: FFmpeg nao encontrado.\n" + str(saude.get("erro", "")), file=sys.stderr)
        print("\nInstale o FFmpeg e deixe o comando 'ffmpeg' disponivel no PATH, ou copie "
              "ffmpeg.exe e ffprobe.exe para a pasta 'bin' deste programa.", file=sys.stderr)
        return 3
    if not saude.get("subtitles"):
        print("AVISO: este FFmpeg foi compilado sem o filtro de legendas (libass). "
              "Use a versao 'full' de https://www.gyan.dev/ffmpeg/builds/.", file=sys.stderr)

    try:
        cfg = cli.Config(
            url=args.url,
            inicio=parse_tempo(args.inicio),
            fim=parse_tempo(args.fim),
            n_cortes=args.cortes,
            dur_alvo=parse_tempo(args.duracao) or 75.0,
            dur_min=parse_tempo(args.duracao_min),
            dur_max=parse_tempo(args.duracao_max),
            formato=args.formato,
            estilo=args.estilo,
            pasta_saida=Path(args.saida) if args.saida else RAIZ / "saida",
            pasta_trabalho=Path(args.trabalho) if args.trabalho else RAIZ / "trabalho",
            modelo=args.modelo,
            idioma=args.idioma,
            dispositivo=args.dispositivo,
            cookies=args.cookies,
            cookies_navegador=args.cookies_navegador,
            altura_max=args.altura_max,
            base_vertical=args.base_vertical,
            encoder=args.encoder,
            crf=args.crf,
            normalizar_audio=args.normalizar_audio,
            legenda=not args.sem_legenda,
            margem_legenda=args.margem_legenda,
            palavras_bloco=args.palavras_bloco,
            maiusculas=args.maiusculas,
            so_analisar=args.so_analisar,
            abrir_pasta=args.abrir,
            nomear_por=args.nomes,
            debug=args.debug,
            reprocessar=args.reprocessar,
        )
    except ValueError as exc:
        print(f"ERRO: {exc}", file=sys.stderr)
        return 2

    try:
        cli.executar_pipeline(cfg)
    except KeyboardInterrupt:
        print("\nInterrompido pelo usuario.", file=sys.stderr)
        return 130
    except (cli.Cancelado, SystemExit):
        raise
    except Exception as exc:  # noqa: BLE001
        print(f"\nERRO: {exc}", file=sys.stderr)
        if args.debug:
            import traceback

            traceback.print_exc()
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(principal())
