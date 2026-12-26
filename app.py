# -*- coding: utf-8 -*-
"""Interface grafica (Windows/Linux/macOS) do Cortes Virais.

Abrir com:  python app.py     (ou pelo atalho "Cortes Virais.bat")
"""
from __future__ import annotations

import queue
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

RAIZ = Path(__file__).resolve().parent
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

LOG = RAIZ / "log-app.txt"


def _abrir_log():
    """Em modo 'pythonw' (atalho .bat) nao existe console: sem isso, qualquer erro
    some e a janela simplesmente fecha sem explicacao. Aqui tudo vai para um arquivo.
    """
    try:
        arquivo = open(LOG, "a", encoding="utf-8", buffering=1)
    except Exception:  # noqa: BLE001
        return None

    if sys.stdout is None:
        sys.stdout = arquivo
    if sys.stderr is None:
        sys.stderr = arquivo
    try:
        import traceback as _tb

        sys.excepthook = lambda tipo, valor, tb: _tb.print_exception(tipo, valor, tb, file=arquivo)
    except Exception:  # noqa: BLE001
        pass
    return arquivo


def _registrar(mensagem: str) -> None:
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(mensagem.rstrip() + "\n")
    except Exception:  # noqa: BLE001
        pass


_abrir_log()
_registrar("=" * 60)
_registrar(f"abrindo a janela em {__import__('datetime').datetime.now():%d/%m/%Y %H:%M:%S}")
_registrar(f"python: {sys.executable}")
_registrar(f"stdout={sys.stdout!r}")

from cortes import cli, render, subtitles  # noqa: E402
from cortes.transcribe import MODELOS  # noqa: E402
from cortes.util import parse_tempo  # noqa: E402

TITULO = "Cortes Virais - cortes para TikTok / Reels / Shorts / Facebook"


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(TITULO)
        self.geometry("1000x780")
        self.minsize(860, 640)
        self.fila = queue.Queue()
        self.parar = threading.Event()
        self.rodando = False

        self._montar_widgets()
        self._verificar_ambiente()
        self.after(120, self._drenar_fila)

    # ------------------------------------------------------------- layout --
    def _montar_widgets(self):
        pad = {"padx": 8, "pady": 4}

        topo = ttk.LabelFrame(self, text=" 1. Video de origem ")
        topo.pack(fill="x", **pad)

        ttk.Label(topo, text="Link do video (YouTube):").grid(row=0, column=0, sticky="w", padx=6, pady=4)
        self.var_url = tk.StringVar()
        self.ent_url = ttk.Entry(topo, textvariable=self.var_url)
        self.ent_url.grid(row=0, column=1, columnspan=5, sticky="we", padx=6, pady=4)

        ttk.Label(topo, text="Inicio:").grid(row=1, column=0, sticky="w", padx=6)
        self.var_ini = tk.StringVar(value="")
        ttk.Entry(topo, textvariable=self.var_ini, width=12).grid(row=1, column=1, sticky="w")
        ttk.Label(topo, text="Fim:").grid(row=1, column=2, sticky="e")
        self.var_fim = tk.StringVar(value="")
        ttk.Entry(topo, textvariable=self.var_fim, width=12).grid(row=1, column=3, sticky="w")
        ttk.Label(topo, text="(ex.: 5:00 / 00:05:00 / 90 = segundos. Em branco = video inteiro)",
                  foreground="#666").grid(row=1, column=4, columnspan=2, sticky="w", padx=6)

        meio = ttk.LabelFrame(self, text=" 2. Como cortar ")
        meio.pack(fill="x", **pad)

        ttk.Label(meio, text="Quantidade de cortes:").grid(row=0, column=0, sticky="w", padx=6, pady=4)
        self.var_n = tk.IntVar(value=6)
        ttk.Spinbox(meio, from_=1, to=20, textvariable=self.var_n, width=5).grid(row=0, column=1, sticky="w")

        ttk.Label(meio, text="Duracao de cada corte (s):").grid(row=0, column=2, sticky="e", padx=6)
        self.var_dur = tk.IntVar(value=75)
        ttk.Spinbox(meio, from_=15, to=300, increment=5, textvariable=self.var_dur, width=6).grid(row=0, column=3, sticky="w")

        ttk.Label(meio, text="Formato:").grid(row=1, column=0, sticky="w", padx=6, pady=4)
        self.var_formato = tk.StringVar(value="vertical")
        combo_f = ttk.Combobox(meio, textvariable=self.var_formato, values=list(render.FORMATOS),
                               state="readonly", width=16)
        combo_f.grid(row=1, column=1, sticky="w")
        combo_f.bind("<<ComboboxSelected>>", lambda e: self._dica_formato())

        ttk.Label(meio, text="Estilo da legenda:").grid(row=1, column=2, sticky="e", padx=6)
        self.var_estilo = tk.StringVar(value=subtitles.ESTILO_PADRAO)
        combo_e = ttk.Combobox(meio, textvariable=self.var_estilo, values=list(subtitles.ESTILOS),
                               state="readonly", width=16)
        combo_e.grid(row=1, column=3, sticky="w")
        combo_e.bind("<<ComboboxSelected>>", lambda e: self._dica_estilo())

        self.lbl_dica = ttk.Label(meio, text="", foreground="#555", wraplength=880, justify="left")
        self.lbl_dica.grid(row=3, column=0, columnspan=6, sticky="w", padx=8, pady=(2, 6))

        ttk.Label(meio, text="Nome dos arquivos:").grid(row=2, column=0, sticky="w", padx=6, pady=4)
        self.var_nomes = tk.StringVar(value="fala")
        combo_n = ttk.Combobox(meio, textvariable=self.var_nomes, values=["fala", "numero"],
                               state="readonly", width=16)
        combo_n.grid(row=2, column=1, sticky="w")
        ttk.Label(meio, foreground="#666",
                  text="fala = pelo assunto do trecho (03_como-aprender-classes.mp4)   |   "
                       "numero = pela sequencia (meuvideo_03.mp4)").grid(
            row=2, column=2, columnspan=4, sticky="w", padx=6)
        self._dica_formato()

        opc = ttk.LabelFrame(self, text=" 3. Opcoes de qualidade / desempenho ")
        opc.pack(fill="x", **pad)

        ttk.Label(opc, text="Modelo de transcricao:").grid(row=0, column=0, sticky="w", padx=6, pady=4)
        self.var_modelo = tk.StringVar(value="small")
        ttk.Combobox(opc, textvariable=self.var_modelo, values=MODELOS, state="readonly", width=14).grid(row=0, column=1, sticky="w")

        ttk.Label(opc, text="Idioma da fala:").grid(row=0, column=2, sticky="e", padx=6)
        self.var_idioma = tk.StringVar(value="pt")
        ttk.Combobox(opc, textvariable=self.var_idioma, values=["pt", "en", "es", "auto"], width=8).grid(row=0, column=3, sticky="w")

        ttk.Label(opc, text="Legenda em MAIUSCULAS:").grid(row=0, column=4, sticky="e", padx=6)
        self.var_maiuscula = tk.BooleanVar(value=True)
        ttk.Checkbutton(opc, variable=self.var_maiuscula).grid(row=0, column=5, sticky="w")

        self.var_so_analisar = tk.BooleanVar(value=False)
        ttk.Checkbutton(opc, text="Apenas listar os melhores trechos (nao gerar os videos)",
                        variable=self.var_so_analisar).grid(row=1, column=0, columnspan=3, sticky="w", padx=6)

        self.var_normalizar = tk.BooleanVar(value=True)
        ttk.Checkbutton(opc, text="Ajustar o volume ao padrao das redes sociais (-14 LUFS)",
                        variable=self.var_normalizar).grid(row=1, column=3, columnspan=3, sticky="w", padx=6)

        ttk.Label(opc, text="Pasta de saida:").grid(row=2, column=0, sticky="w", padx=6, pady=4)
        self.var_saida = tk.StringVar(value=str(RAIZ / "saida"))
        ttk.Entry(opc, textvariable=self.var_saida).grid(row=2, column=1, columnspan=4, sticky="we", padx=6)
        ttk.Button(opc, text="Escolher...", command=self._escolher_saida).grid(row=2, column=5, sticky="e", padx=6)

        acao = ttk.Frame(self)
        acao.pack(fill="x", **pad)
        self.btn_gerar = ttk.Button(acao, text="  GERAR CORTES  ", command=self._iniciar)
        self.btn_gerar.pack(side="left", padx=4)
        self.btn_parar = ttk.Button(acao, text="Cancelar", command=self._cancelar, state="disabled")
        self.btn_parar.pack(side="left", padx=4)
        ttk.Button(acao, text="Abrir pasta de saida", command=self._abrir_saida).pack(side="left", padx=4)
        ttk.Button(acao, text="Ver estilos", command=self._mostrar_estilos).pack(side="left", padx=4)

        self.prog = ttk.Progressbar(self, mode="determinate", maximum=100)
        self.prog.pack(fill="x", padx=8, pady=(6, 0))
        self.var_status = tk.StringVar(value="Pronto.")
        ttk.Label(self, textvariable=self.var_status, foreground="#333").pack(anchor="w", padx=10)

        painel = ttk.LabelFrame(self, text=" Acompanhamento ")
        painel.pack(fill="both", expand=True, **pad)
        self.txt = tk.Text(painel, height=18, wrap="word", background="#111", foreground="#ddd",
                           insertbackground="#ddd", font=("Consolas", 9))
        barra = ttk.Scrollbar(painel, command=self.txt.yview)
        self.txt.configure(yscrollcommand=barra.set)
        self.txt.pack(side="left", fill="both", expand=True)
        barra.pack(side="right", fill="y")

        for col in (4, 5):
            topo.columnconfigure(col, weight=1)
        meio.columnconfigure(4, weight=1)
        opc.columnconfigure(4, weight=1)

    # -------------------------------------------------------------- dicas --
    def _dica_formato(self):
        self.lbl_dica.configure(text=render.FORMATOS.get(self.var_formato.get(), ""))

    def _dica_estilo(self):
        cfg = subtitles.ESTILOS.get(self.var_estilo.get(), {})
        self.lbl_dica.configure(text=cfg.get("descricao", ""))

    def _escolher_saida(self):
        pasta = filedialog.askdirectory(title="Escolha a pasta onde salvar os cortes")
        if pasta:
            self.var_saida.set(pasta)

    def _abrir_saida(self):
        pasta = Path(self.var_saida.get())
        pasta.mkdir(parents=True, exist_ok=True)
        cli.abrir_no_explorer(pasta)

    def _mostrar_estilos(self):
        texto = "Estilos de legenda:\n\n" + "\n".join(
            f"  {n} - {d}" for n, d in subtitles.listar_estilos()
        )
        texto += "\n\nFormatos de video:\n\n" + "\n".join(f"  {n} - {d}" for n, d in render.FORMATOS.items())
        messagebox.showinfo("Estilos e formatos", texto)

    def _verificar_ambiente(self):
        saude = render.verificar_ffmpeg()
        if saude.get("ffmpeg"):
            self._log(f"FFmpeg encontrado: {saude['ffmpeg']}")
            self._log(f"  versao: {saude.get('versao')} | suporte a legendas: "
                      f"{'sim' if saude.get('subtitles') else 'NAO (instale a versao full)'}")
            self._log(f"  aceleracao: {saude.get('encoder')}")
        else:
            self._log("ATENCAO: FFmpeg nao encontrado! Instale o FFmpeg e adicione ao PATH.")
            self._log(str(saude.get("erro", "")))
        self._log("")

    # ---------------------------------------------------------------- log --
    def _log(self, texto):
        self.fila.put(("log", texto))
        # grava tambem no arquivo: o painel da janela nao fica salvo e, sem isso,
        # um erro no meio do processamento nao deixa rastro para diagnostico
        try:
            with open(LOG, "a", encoding="utf-8") as f:
                f.write(str(texto).rstrip() + "\n")
        except Exception:  # noqa: BLE001
            pass

    def _drenar_fila(self):
        try:
            while True:
                tipo, valor = self.fila.get_nowait()
                if tipo == "log":
                    self.txt.insert("end", str(valor) + "\n")
                    self.txt.see("end")
                elif tipo == "status":
                    self.var_status.set(valor)
                elif tipo == "progresso":
                    self.prog["value"] = valor
                elif tipo == "fim":
                    self._finalizar(valor)
        except queue.Empty:
            pass
        self.after(120, self._drenar_fila)

    # ------------------------------------------------------------- execucao -
    def _iniciar(self):
        url = self.var_url.get().strip()
        if not url:
            messagebox.showwarning("Falta o link", "Cole o link do video do YouTube no campo indicado.")
            return
        try:
            cfg = cli.Config(
                url=url,
                inicio=parse_tempo(self.var_ini.get()),
                fim=parse_tempo(self.var_fim.get()),
                n_cortes=int(self.var_n.get()),
                dur_alvo=float(self.var_dur.get()),
                formato=self.var_formato.get(),
                estilo=self.var_estilo.get(),
                pasta_saida=Path(self.var_saida.get()),
                pasta_trabalho=RAIZ / "trabalho",
                modelo=self.var_modelo.get(),
                idioma=self.var_idioma.get(),
                maiusculas=bool(self.var_maiuscula.get()),
                normalizar_audio=bool(self.var_normalizar.get()),
                so_analisar=bool(self.var_so_analisar.get()),
                nomear_por=self.var_nomes.get(),
            )
        except ValueError as exc:
            messagebox.showerror("Valor invalido", str(exc))
            return

        self.rodando = True
        self.parar.clear()
        self.btn_gerar.configure(state="disabled")
        self.btn_parar.configure(state="normal")
        self.txt.delete("1.0", "end")
        self.prog["value"] = 0
        self._log(f"Iniciando: {url}")
        self._log(f"  cortes={cfg.n_cortes} duracao alvo={cfg.dur_alvo:.0f}s formato={cfg.formato} "
                  f"legenda={cfg.estilo if cfg.legenda else 'desligada'} modelo={cfg.modelo}")

        threading.Thread(target=self._trabalhar, args=(cfg,), daemon=True).start()

    def _trabalhar(self, cfg: cli.Config):
        try:
            resultado = cli.executar_pipeline(
                cfg,
                ao_log=self._log,
                ao_progresso=lambda pct, txt: (self.fila.put(("progresso", pct)), self.fila.put(("status", txt))),
                cancelado=self.parar.is_set,
            )
            self.fila.put(("fim", ("ok", resultado)))
        except cli.Cancelado:
            self.fila.put(("fim", ("cancelado", None)))
        except SystemExit as exc:
            self.fila.put(("fim", ("erro", str(exc))))
        except Exception as exc:  # noqa: BLE001
            import traceback

            self.fila.put(("log", "\nERRO: " + str(exc)))
            self.fila.put(("log", traceback.format_exc()))
            self.fila.put(("fim", ("erro", str(exc))))

    def _finalizar(self, resultado):
        estado, dados = resultado
        self.rodando = False
        self.btn_gerar.configure(state="normal")
        self.btn_parar.configure(state="disabled")
        if estado == "ok":
            self.prog["value"] = 100
            self.var_status.set("Concluido!")
            n = len(dados.get("cortes", []))
            if n:
                messagebox.showinfo(
                    "Pronto!",
                    f"{n} cortes gerados em:\n{self.var_saida.get()}\n\n"
                    f"Relatorio: RELATORIO-cortes.txt",
                )
                self._abrir_saida()
            elif dados.get("somente_analise"):
                messagebox.showinfo("Analise concluida", "Os melhores trechos estao listados no painel e no relatorio.")
        elif estado == "cancelado":
            self.var_status.set("Cancelado pelo usuario.")
        else:
            self.var_status.set("Falhou. Veja a mensagem no painel abaixo.")
            messagebox.showerror("Nao foi possivel concluir", dados or "Erro desconhecido. Veja o painel.")

    def _cancelar(self):
        if self.rodando:
            self.parar.set()
            self.var_status.set("Cancelando... (termina o passo atual)")


def main():
    _registrar("construindo a interface...")
    try:
        app = App()
    except BaseException as exc:  # noqa: BLE001
        import traceback

        detalhe = traceback.format_exc()
        _registrar("ERRO ao construir a janela:")
        _registrar(detalhe)
        # sem console, o usuario precisa de uma mensagem visivel
        try:
            raiz = tk.Tk()
            raiz.withdraw()
            messagebox.showerror(
                "Cortes Virais - erro ao abrir",
                f"Nao consegui abrir a janela do programa.\n\n{exc}\n\n"
                f"Detalhes tecnicos em:\n{LOG}",
            )
            raiz.destroy()
        except Exception:  # noqa: BLE001
            pass
        return 1

    _registrar("janela criada; entrando no loop principal")
    try:
        app.mainloop()
    finally:
        _registrar("janela fechada pelo usuario")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
