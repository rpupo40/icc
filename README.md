# Cortes Virais 🎬

Programa que pega **um trecho de um vídeo do YouTube** e devolve **de 1 a N cortes verticais
legendados**, prontos para postar no TikTok, Reels, Shorts e Facebook.

### O que ele faz

| # | Etapa | Detalhe |
|---|---|---|
| 1 | **Baixa só o trecho pedido** | `--inicio 5:00 --fim 25:00` — não baixa o vídeo inteiro |
| 2 | **Transcreve a fala** | Whisper com marcação de tempo **palavra por palavra** (usa a placa de vídeo) |
| 3 | **Escolhe as melhores partes** | nota por fala acelerada, picos de reação/risada, palavras de gancho, perguntas, silêncio |
| 4 | **Corta em ~1min15s cada** | padrão: **6 cortes**, sempre começando/terminando em frases inteiras |
| 5 | **Legenda colorida** | estilo do vídeo de referência: caixa alta, contorno preto, **palavra falada em verde com sublinhado** |
| 6 | **Enquadra 9:16** | fundo desfocado + vídeo centralizado, volume normalizado (-14 LUFS) |
| 7 | **Relatório** | explica, corte por corte, **por que** aquele trecho foi escolhido |

---

## Rodar no GitHub (sem instalar nada no PC)

O repositório `rpupo40/icc` traz um workflow que executa o programa nos servidores do GitHub:

1. Abra <https://github.com/rpupo40/icc/actions> e clique em **Gerar cortes virais** → **Run workflow**.
2. Preencha o link do vídeo, início/fim do trecho, quantidade de cortes, duração, estilo…
3. Aguarde a execução terminar (o progresso aparece na própria página) e baixe o arquivo
   **cortes-<n>.zip** na seção **Artifacts** da execução.
4. O relatório (`RELATORIO-cortes.txt`) também vai dentro do zip.

Limites dessa modalidade (testados de verdade em 27/09/2026):

| | |
|---|---|
| **Bloqueio do YouTube** | o YouTube **recusa o IP dos servidores do GitHub** com *"Sign in to confirm you're not a bot"* — o job para aí. Só passa com **cookies** (secret `YT_COOKIES`, abaixo). Trocar o cliente (`player_client`) não resolveu |
| Placa de vídeo | **não há** (o GitHub roda na CPU) — transcrição 4x mais lenta; use `modelo small`/`base` e `altura_max 720` para ser mais rápido |
| Retenção dos arquivos | 14 dias (o GitHub apaga depois) |
| Cota | 2.000 minutos de Actions por mês no plano gratuito (uma execução típica usa 5–15 min) |

### Como dar cookies ao robô (para o YouTube aceitar)

1. No Chrome/Edge, instale a extensão **Get cookies.txt LOCALLY**.
2. Abra <https://www.youtube.com> logado, clique na extensão → **Export** → salve o `cookies.txt`.
3. No GitHub, em **Settings → Secrets and variables → Actions → New repository secret**:
   nome **`YT_COOKIES`**, valor = o conteúdo inteiro do `cookies.txt`.
4. Rode o workflow de novo. Os cookies são credenciais: ficam só nos secrets do seu
   repositório, mas expiram de tempo em tempo (renove exportando de novo).

Enquanto isso, a forma mais prática de usar continua sendo **no seu PC** (tem GPU e o
YouTube aceita o IP): `Cortes Virais.bat`. O código é o mesmo.

**O que este programa NÃO faz:** envio ou agendamento em redes sociais — ele apenas baixa o
trecho, gera os cortes com legenda e salva numa pasta. A publicação é manual, depois.

---

## Como usar (jeito fácil: janela)

1. Dois cliques em **`Cortes Virais.bat`** (na primeira vez ele se prepara sozinho).
2. Cole o link, informe início/fim, escolha a quantidade de cortes e clique em **GERAR CORTES**.
3. Os vídeos aparecem na pasta de saída, com `RELATORIO-cortes.txt`.

## Como usar (linha de comando)

```bat
:: 6 cortes de ~1min15s do trecho de 5min a 25min (o caso padrao)
python cortes.py "https://youtu.be/XXXXXXXXXXX" --inicio 5:00 --fim 25:00

:: 6 cortes de 75s de um trecho maior
python cortes.py "https://youtu.be/XXXXXXXXXXX" --inicio 1:00 --fim 8:40 --cortes 6 --duracao 75

:: video inteiro, 8 cortes curtos, legenda branca/amarela
python cortes.py "https://youtu.be/XXXXXXXXXXX" --cortes 8 --duracao 45 --estilo tiktok

:: so listar os melhores trechos, sem renderizar
python cortes.py "https://youtu.be/XXXXXXXXXXX" --inicio 10:00 --fim 40:00 --so-analisar

:: video que pede login (protecao anti-bot do YouTube)
python cortes.py "https://youtu.be/XXXXXXXXXXX" --cookies-navegador chrome
```

No Windows, o atalho **`cortes-cli.bat`** já usa o ambiente correto.

### Opções principais

| Opção | Para que serve | Padrão |
|---|---|---|
| `--inicio`, `--fim` | trecho a analisar (`5:00`, `00:05:00`, `90`) | `0` até o fim |
| `--cortes`, `-n` | quantos cortes gerar | `6` |
| `--duracao`, `-d` | duração alvo de cada corte (segundos) | `75` (1min15) |
| `--duracao-min` / `--duracao-max` | limites de duração | 60% / 127% do alvo |
| `--formato` | `vertical`, `vertical-crop`, `quadrado`, `original` | `vertical` |
| `--estilo` | `referencia`, `arcoiris`, `tiktok`, `neon`, `karaoke`, `limpo` | `referencia` |
| `--sem-legenda` | gerar sem legenda | — |
| `--margem-legenda` | altura da legenda (fração da tela) | margem do estilo (`referencia`: 0.21) |
| `--palavras-bloco` | palavras na tela por vez | `3` |
| `--modelo` | `tiny`…`large-v3` (qualidade da transcrição) | `small` |
| `--idioma` | `pt`, `en`, `es` ou `auto` | `pt` |
| `--dispositivo` | `auto`, `cuda`, `cpu` | `auto` |
| `--saida`, `-o` | pasta dos cortes | `./saida` |
| `--nomes` | `fala` = nome pelo assunto do trecho, `numero` = pela sequência | `fala` |
| `--so-analisar` | só listar os melhores trechos | — |
| `--reprocessar` | ignorar caches e refazer tudo | — |
| `--cookies-navegador` | `chrome`, `edge`, `firefox`… | — |
| `--abrir` | abrir a pasta ao terminar | — |

Veja tudo com `python cortes.py --ajuda` e os estilos com `python cortes.py estilos`.

### Estilos de legenda

| Estilo | Como fica |
|---|---|
| **`referencia`** (padrão) | Caixa alta, branco, **palavra falada em verde-limão sublinhada** — igual ao vídeo enviado |
| `arcoiris` | Palavras em cores alternadas (amarelo/verde/ciano/rosa) e a falada em branco |
| `tiktok` | Branco com a palavra falada em amarelo |
| `neon` | Verde-limão com a palavra falada em magenta, sobre caixa escura |
| `karaoke` | Branco/amarelo, sem caixa alta |
| `limpo` | Legenda branca discreta, sem cores |

A cor do verde do estilo `referencia` foi **medida do próprio vídeo de referência** (RGB 3,245,39).

---

## O que sai na pasta de saída

```
saida/
  01_substantivo-palavra-seres-tudo.mp4     <- corte pronto para postar (legenda queimada)
  02_alto-pode-baixo-grande-acabou.mp4            nome = numero + assunto da fala do trecho
  ...
  01_substantivo-palavra-seres-tudo.ass      <- só a legenda de cada corte (para reeditar)
  RELATORIO-cortes.txt                       <- por que cada trecho foi escolhido + a fala de cada um
  relatorio-cortes.json                      <- os mesmos dados em formato de planilha/programa
```

O nome de cada arquivo vem da **fala do próprio trecho** (o começo do corte, que é o que o
espectador ouve primeiro): as muletas de fala ("ah", "olha", "então", "né") e as palavras de
ligação saem, e ficam as palavras que dizem o assunto. Assim você sabe o que tem dentro de
cada arquivo só de olhar a pasta. Para usar a sequência simples, use `--nomes numero`
(`meuvideo_01.mp4`).

---

## Requisitos

* **Windows** (roda também em Linux/macOS trocando os `.bat` pelos comandos equivalentes)
* **Python 3.10+** (python.org, com "Add python.exe to PATH" marcado)
* **FFmpeg** versão *full* (precisa do libass para as legendas): `winget install Gyan.FFmpeg`
  ou baixe em <https://www.gyan.dev/ffmpeg/builds/> e ponha `ffmpeg.exe`/`ffprobe.exe`
  numa pasta `bin/` ao lado do programa.
* Bibliotecas: `yt-dlp`, `faster-whisper`, `numpy` — instaladas por `instalar.bat`.

**Para usar a placa de vídeo na transcrição** (bem mais rápido):

```bat
.venv\Scripts\python.exe -m pip install nvidia-cublas-cu12 nvidia-cudnn-cu12
```

O `instalar.bat` já faz isso sozinho quando detecta uma placa NVIDIA (são ~1,5 GB, por isso
não entram no `requirements.txt`). Sem elas, roda na CPU: funciona igual, só demora mais —
medido nesta máquina com **28 minutos de áudio**: **67 s na GPU** (RTX 2060) contra **268 s
na CPU** (4x mais lento). O programa testa a GPU de verdade (faz uma inferência de validação)
e cai para a CPU sozinho se algo faltar, avisando no painel.

---

## Desempenho medido (nesta máquina: RTX 2060)

| Cenário | Tempo |
|---|---|
| Trecho de 5 min, 4 cortes de 60s (tudo do zero) | **3m08s** |
| Repetir com outra legenda/formato (cache de transcrição) | **57s** |
| Render de um corte de 60-75s (NVENC) | 14-19s |
| Transcrição de 5 min de fala (GPU) | ~20s (CPU: ~1min) |

Primeira execução: soma o download do modelo do Whisper (~460 MB no `small`).

---

## Perguntas frequentes

**Quero cortes mais longos/curtos.**
`--duracao 45` (curtos e dinâmicos) ou `--duracao 95` (mais contexto). O programa
respeita frases inteiras, então a duração final varia um pouco em volta do valor pedido.

**Ele repetiu conteúdo entre dois cortes?**
A sobreposição máxima permitida é de 15% entre cortes diferentes. Se quiser mais cortes
do que o material permite sem repetir, aumente o trecho (`--inicio`/`--fim`) ou diminua
`--duracao`.

**Deu erro "Sign in to confirm you're not a bot".**
O YouTube exige login em alguns vídeos: use `--cookies-navegador chrome` (com o navegador
logado) ou exporte `cookies.txt` e use `--cookies arquivo.txt`.

**A legenda saiu com erros de português.**
O programa mostra a confiança da transcrição; abaixo de 80% ele mesmo avisa. Use um modelo
maior: `--modelo medium` ou `--modelo large-v3`. Comparação medida nesta máquina (GPU,
áudio de 7m40s de fala):

| Modelo | Tempo | Resultado |
|---|---|---|
| `small` | 16s | "Vamos lá, Vapa 1, olá, artigo, ou as, um, uma" |
| `medium` | 28s | "Vamos lá. Vapa 1, olha lá, artigo. Os, as, uma, uns, umas" |

Áudio com música alta ou várias pessoas falando ao mesmo tempo é naturalmente mais difícil.
Confira o texto no `RELATORIO-cortes.txt` antes de postar.

**A legenda ficou fora de lugar / muito alta ou baixa.**
`--margem-legenda 0.30` (mais para cima) ou `0.15` (mais para baixo).

**Cliquei no atalho e a janela não abriu (ou abriu e fechou rápido).**
O atalho grava cada passo em `log-atalho.txt` e, se a janela não subir, mostra o motivo
**na tela e espera você ler** (em vez de piscar e fechar). Os detalhes técnicos ficam em
`log-app.txt`. Se preferir uma janela que sempre mostra mensagens, use `cortes-cli.bat`.
Causa comum: pasta `.venv` criada por `uv venv` (bloqueada pelo Smart App Control) —
apague a pasta `.venv` e clique no atalho de novo, que ele reinstala sozinho.

**Deu erro "ffmpeg exited with code 3199971767" (ou outro código) ao baixar.**
O FFmpeg falhou ao baixar/cortar o trecho no YouTube. O programa **tenta sozinho** cinco
formas diferentes, na ordem: corte preciso → corte por keyframe (sem re-encode) → baixar com
o próprio ffmpeg → arquivo único (sem juntar faixas) → qualidade mais baixa. Se alguma
funcionar, o corte sai normalmente e o painel mostra qual tentativa deu certo.

Em **trechos longos (acima de 15 minutos)** ele já começa pela opção rápida (corte por
keyframe, sem re-encode), porque re-encodar 20–30 minutos de vídeo demora muito e é
justamente onde o ffmpeg costuma falhar. Nesse caso o corte pode começar alguns segundos
antes do ponto marcado — o programa ajusta as bordas depois, na edição das falas.

O programa também **confere a duração do arquivo baixado**: se vier truncado (já aconteceu de
pedir 28 minutos e vir um arquivo de 5 segundos, com o yt-dlp dizendo que deu tudo certo),
aquela tentativa é descartada e a próxima estratégia entra em ação — em vez de seguir adiante
e falhar na transcrição sem explicação.

Se **todas** falharem, tente:

```bat
:: trecho menor (menos dados para o youtube cuspir de uma vez)
python cortes.py "URL" --inicio 31:24 --fim 45:00
:: qualidade menor (baixa mais rápido e corta mais fácil)
python cortes.py "URL" --inicio 31:24 --fim 1:00:10 --altura-max 720
:: atualizar o yt-dlp (o YouTube muda com frequência)
.venv\Scripts\python.exe -m pip install -U yt-dlp
```

Detalhe técnico: nos fóruns recomenda-se passar `-extension_picky 0` para o ffmpeg resolver
esse erro, mas o **FFmpeg 9 não aceita mais essa opção** ("Option extension_picky not found")
e o download passa a falhar de outra forma — por isso o programa não usa essa opção.

**Posso usar comercialmente o vídeo baixado?**
O programa só automatiza o recorte; os direitos do vídeo original continuam do autor.
Use conteúdo próprio, de domínio público, com licença livre ou com autorização do dono.

---

## Estrutura do projeto

```
cortes.py              comando principal (linha de comando)
app.py                 janela do programa
cortes/
  util.py              tempos, execução de comandos, informações de vídeo
  download.py          yt-dlp: metadados e download só do trecho
  transcribe.py        Whisper (transcrição) + energia do áudio + CUDA
  analysis.py          nota de interesse e escolha dos trechos
  subtitles.py         legendas .ass coloridas (estilos)
  render.py            FFmpeg: corte, enquadramento, legenda queimada
fontes/                fontes das legendas (Archivo Black, Anton, Montserrat)
trabalho/              temporários: vídeo baixado, áudio, cache de transcrição
teste/                 testes de ponta a ponta (vídeo local, sem YouTube)
```

Pode apagar a pasta `trabalho/` a qualquer momento para liberar espaço — ela só guarda
cache (o próximo processamento baixa de novo).
