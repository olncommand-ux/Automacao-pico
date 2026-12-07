# AUTOMACAO_PICO

Automação para o jogo Lineage 2 (servidor LU4): um programa Python no Windows lê a tela (reconhecimento de imagem com OpenCV) e envia comandos por USB serial a uma Raspberry Pi Pico RP2040, que gera teclado e mouse reais (USB HID).

> Versão publicada: **2026.12.06.6** (`PC/versao.py`). O código está publicado **no estado atual, sem correções**.

## 1. Requisitos
- **Windows 10/11** (usa `ctypes.windll`, `winsound`, foco de janelas pela API do Windows e DWM). Partes de leitura de imagem rodam em Linux, mas o programa é feito para Windows.
- **Python 3** (o `gerar_executavel.bat` usa o `python` do PATH; testado em simulação com Python 3.12 e 3.13). Precisa do **Tkinter** (vem com o instalador oficial do Python).
- Tela **1920x1080, escala 100%**.
- Placa **Raspberry Pi Pico (RP2040)** com **CircuitPython**.

## 2. Dependências
`PC/requirements.txt`:
```
pyserial>=3.5
opencv-python
mss
numpy
```
Bibliotecas padrão usadas: `tkinter`, `ctypes`, `winsound`, `threading`, `queue`, `json`, `logging`, `zipfile`, `unicodedata`, `subprocess`.
Para gerar o exe: `pyinstaller` (instalado pelo `gerar_executavel.bat`).
Na placa (CircuitPython): `usb_hid`, `usb_cdc` e a biblioteca `adafruit_hid` (cópia em `PICO/lib/adafruit_hid`).

`pip freeze` do ambiente de simulação onde os testes rodaram (Linux, não é o PC do jogo):
```
numpy==2.5.3
opencv-python==5.0.0.93
pillow==12.3.0      (só para gerar o ícone; o programa não usa)
pyserial==3.5
```
`mss` não estava instalado nesse ambiente (os testes simulam a captura de tela).

## 3. Como executar
Pelo código (na pasta raiz do projeto):
```
pip install -r PC/requirements.txt
python PC/main.py
```
Pelo executável: `gerar_executavel.bat` gera `AutomacaoPico.exe` na raiz (PyInstaller, `--onefile`, ícone `PC/icone.ico`); depois `AutomacaoPico.exe`. Autoteste do exe: `AutomacaoPico.exe --teste`.
Placa: copiar o conteúdo de `PICO/` para a unidade `CIRCUITPY` (passo a passo em `TUTORIAL_PLACA_NOVA.pdf`).

## 4. Estrutura (um módulo por linha)
**PC/** (programa no Windows)
- `main.py` – ponto de entrada; painel Tk (botão ON/OFF por função, START/PAUSE, cartões de grupo, vigia, estatísticas, mensagens), teclas globais (END, HOME, Scroll Lock), fila de eventos para a thread do Tk.
- `config.py` – caminhos (BASE, IMAGENS, SEQUENCES, LOGS), constantes (timeouts, captura compartilhada, cache do alvo), log com rotação, criação de pastas e do `funcoes.json` na 1ª vez.
- `controller.py` – API de alto nível do Pico em pixels (tecla, clique, mouse absoluto), trava, `rodando`, prioridades entre funções, heartbeat.
- `serial_manager.py` – detecção da porta do Pico (VID), handshake, envio JSON com confirmação, timeout e reconexão (thread `serial`).
- `vision.py` – captura de tela (mss, com captura compartilhada/cache), template matching, barras de HP/MP, OCR, nicks do grupo (com posição guardada e desempate), `localizar` de imagens.
- `barras.py` – leitura de barras pela cor, máscara de letras, localização de nicks.
- `numeros.py` / `ocr_modelos.py` – OCR do texto "atual / máximo" das barras (modelos dos dígitos do jogo).
- `calibrar.py` – âncoras das janelas do jogo, Auto-calibrar e cálculo das regiões a partir das âncoras.
- `vigia.py` – thread que vigia foco do jogo, morte, desconexão, janelas arrastadas, status sumido, HP do grupo.
- `alarme.py` – alarme sonoro que repete até OK.
- `estatisticas.py` – contadores da sessão.
- `perfis.py` – regiões por computador (`SEQUENCES/perfis.json`).
- `personagens.py` – perfil de configuração por personagem (nick em cima do HP/MP).
- `configpack.py` – exportar/importar configuração (zip).
- `galeria.py` – inventário das imagens (em uso, sem uso, faltando), mover e padronizar nomes.
- `miniaturas.py` – miniaturas das imagens nos Ajustar, ampliar, escolher imagem.
- `tema.py` – tema marrom/bronze de todas as janelas, ícone, barra de título (DWM).
- `ferramentas.py` – janelas de ferramenta: mostrar regiões, auto-calibrar, checagem geral, perfil, diagnóstico, medir confiança, galeria, personagem, exportar/importar.
- `editor.py` – janela "Ajustar" de cada função; `editor_cura.py`, `editor_songs.py`, `editor_spoil.py`, `editor_vigia.py` – partes específicas.
- `teclas_vk.py` – nomes de tecla → códigos virtuais do Windows (teclas globais).
- `atualizar.py` – aplica o `PC_atualizacao*.zip` com backup (chamado pelo `atualizar.bat`).
- `versao.py` – versão e aviso de exe desatualizado.
- `diagnostico.py`, `liberar_gravacao.py`, `testar_buffs.py` – utilitários avulsos (porta do Pico, unidade CIRCUITPY, teste de buffs em capturas).
- `functions.py`, `funcoes/recharge.py`, `funcoes/simples.py` – compatibilidade com versões antigas.

**PC/funcoes/** (uma função de automação por arquivo)
- `__init__.py` – cria as funções a partir do `funcoes.json` (numeração pela ordem).
- `base.py` – classe `Funcao`: thread própria, ON/OFF, prioridades.
- `alvo.py` – `EstadoAlvo`: estado compartilhado do alvo (procurando/atacando, morte, troca de mob, aliados, não atacar).
- `next_target.py`, `assist.py`, `aoe.py`, `atacar.py`, `spoil.py`, `debuff.py`, `autoloot.py` – funções de alvo e ataque.
- `regras.py` – motor de regras por imagem; `bufar.py` (buffs) e `bloco.py` (blocos SONG / Buffs OL).
- `cura.py` – Heal/Recharge do grupo.
- `teclas.py` – Pressionar teclas em loop; `alternar.py` – alternar janelas do jogo.
- `definicoes.py` – leitura, validação, migrações (versão 21) e gravação do `funcoes.json`.

**PICO/** (firmware CircuitPython)
- `boot.py` – habilita `usb_cdc` (console + dados) e HID: teclado + mouse absoluto (report id 11, X/Y 0–32767).
- `code.py` – laço principal não bloqueante: lê JSON pela serial de dados e executa.
- `command_parser.py` – valida e interpreta os comandos JSON.
- `hid_controller.py` – teclado e mouse HID.
- `lib/adafruit_hid/` – biblioteca Adafruit HID (código-fonte).

**Outros**
- `SEQUENCES/funcoes.json` – configuração padrão das funções; `exemplo_funcoes.json`; `perfis.json` (regiões por PC).
- `IMAGENS/` – imagens de reconhecimento (âncoras, songs, buffs, grupo, alvo, spoil, debuff, dc).
- `atualizar.bat`, `voltar_backup.bat`, `gerar_executavel.bat` – scripts do Windows.

## 5. Hardware
- Placa: **Raspberry Pi Pico (RP2040)** com CircuitPython; detectada pelo VID USB `0x239A` (Adafruit/CircuitPython) ou `0x2E8A` (Raspberry Pi) – `config.PICO_VIDS`.
- Porta serial: **detectada automaticamente** (a porta de dados `usb_cdc` do Pico, COMx no Windows); não há porta fixa.
- Baudrate: **115200** (`serial_manager.py`: `serial.Serial(port, 115200, timeout=0.2, write_timeout=1)`); confirmação de comando em até `ACK_TIMEOUT_S = 2.0` s.
- Mouse: absoluto (0–32767), convertido dos pixels da tela no `controller.py`.
- Tela esperada: **1920x1080, escala 100%** (as âncoras, regiões e modelos de OCR foram feitos nessa resolução).

## 6. Arquitetura
- **Ponto de entrada:** `PC/main.py` → `main()` (com `--teste` roda só o `autoteste()`) → prioridade baixa do processo, `config.garantir_estrutura()`, `config.setup_logging()`, `usar_pixels_reais()` (DPI), `tk.Tk()` e `Painel(root)` → `root.mainloop()`. O `Painel.__init__` aplica o tema e cria `Controller`, `Visao`, `Vigia` e as funções (`criar_funcoes`).
- **Threads:**
  - Tk (principal) – painel e janelas; recebe eventos pela fila `Painel.fila` (`queue.Queue`), processada com `after`.
  - `serial` (`serial_manager.py`) – conexão com o Pico, envio e respostas.
  - `heartbeat` (`controller.py`) – mantém a conexão viva.
  - `fn-<id>` (`funcoes/base.py`) – uma thread por função de automação (Next Target, Assist, AOE, Atacar, SPOIL, DEBUFF, Auto Loot, Bufar, Heal/Recharge, Pressionar teclas, Alternar telas).
  - `vigia` (`vigia.py`) – foco, morte, desconexão, janelas, HP do grupo.
  - `teclas-start` e `atalho` (`main.py`) – teclas globais (END = START/PAUSE, HOME = painel, Scroll Lock = diagnóstico); o PARAR TUDO é o Pause/Break.
  - `alarme` (`alarme.py`) – repetição do som.
- **Estado compartilhado:**
  - `Controller` – `rodando`, `trava` (lock), `prioridades`, `assist_funcoes`, `tela_atual`.
  - `EstadoAlvo` (`funcoes/alvo.py`) – um objeto único para Next Target / Assist / AOE / Atacar / SPOIL / DEBUFF / Auto Loot, com lock e cache de leitura (0,1 s).
  - `Visao` – cache de capturas por região (80 ms) e quadro completo; posições guardadas dos nicks do grupo.
  - `Painel.dados` – o `funcoes.json` carregado; as funções recebem pedaços dele.
- **Comunicação:** funções → `Controller.executar()` → `SerialManager` (fila + confirmação) → Pico (JSON por linha) → HID. Vigia e teclas globais → callback → `Painel.fila` → thread do Tk. Funções coordenam-se por prioridade (`pedir_prioridade`/`soltar_prioridade`: 0 rotina, 1 Bufar/Assist, 2 Heal) e pelo `EstadoAlvo`.
- **Disco:**
  - Lê/grava `SEQUENCES/funcoes.json` (com migrações e backup `.bak`), `SEQUENCES/perfis.json`, `SEQUENCES/personagens/*.json`.
  - Lê `IMAGENS/**` (imagens de reconhecimento); grava capturas novas, nicks de personagens e `IMAGENS/_sem_uso` (Galeria).
  - Grava `LOGS/automation.log` (rotação 5 × 2 MB), `LOGS/diagnostico/<data_hora>/`, `LOGS/teste_executavel.txt`.
  - `BACKUPS/` (atualizador e importação).

## 7. Problema atual
A PREENCHER

## 8. Segredos removidos
- `README.md` (seção "Manual de uso", linha original 281 do README do projeto): nome de usuário do Windows num caminho absoluto (`C:\Users\<REDACTED>\Downloads\crystal\IMAGENS`).
- Nenhum token, senha, chave de API, e-mail ou IP privado foi encontrado nos arquivos de texto.
- Observação (não mascarado, não são caminhos): `PC/perfis.py` (linhas 1 e 8) e `PC/ferramentas.py` (linha 318) usam nomes de computador como exemplo em comentário/texto de ajuda; `TUTORIAL_PLACA_NOVA.pdf` tem o autor nos metadados.

---

# Manual de uso (README original do projeto, sem alterações além do item mascarado)

# AUTOMACAO_PICO

Automação de teclado e mouse por USB HID: o **PC (Windows + Python)** decide o que fazer e o **Raspberry Pi Pico (CircuitPython)** executa. Todas as teclas e o mouse saem pelo Pico; o Windows os recebe como um teclado e um mouse USB.

## Arquitetura

```
PC (Python)                                   PICO (CircuitPython)
main.py        painel ON/OFF por função       code.py            laço principal, protocolo, watchdog
functions.py   motor das funções              command_parser.py  valida e traduz comandos
vision.py      reconhecimento de imagem       hid_controller.py  teclado + mouse absoluto
controller.py  pixels -> coordenadas HID      boot.py            configura USB (HID + serial de dados)
serial_manager.py  conexão, timeout, reconexão
        |                                              ^
        +------- USB Serial CDC, JSON por linha -------+
```

- Cada função manda sua sequência **inteira** para o Pico, que cumpre os tempos localmente. A latência da serial não afeta os intervalos dentro da sequência.
- As funções são definidas em `SEQUENCES/funcoes.json`. Mudar teclas, tempos, posições ou imagens **não exige regravar o firmware**.
- O mouse é um dispositivo HID de **posição absoluta** (0–32767 por eixo). O PC converte os pixels que você informa. Ele não faz movimento relativo; se um dia for preciso (ex.: girar câmera), é um acréscimo no `boot.py`.

## Estrutura de pastas

```
AUTOMACAO_PICO/
  PC/
    main.py             painel (ON/OFF e botão Ajustar por função)
    editor.py           tela Ajustar
    controller.py       comandos ao Pico em pixels
    serial_manager.py   conexão, timeout, reconexão
    vision.py           reconhecimento e captura de imagem
    config.py           configurações gerais
    funcoes/            UMA FUNÇÃO POR ARQUIVO
      next_target.py    1. procura o alvo e decide tudo sobre ele
      atacar.py         2. tecla de ataque enquanto há alvo válido
      debuff.py         3. DEBUFF: aplica debuffs em cada alvo novo, antes do ataque
      autoloot.py       Auto Loot: tecla de loot quando o alvo morre, antes do próximo alvo
      bufar.py          4. regras: cada buff ausente -> sua tecla
      recharge.py       5. regras: imagem presente -> tecla
      regras.py         lista de regras imagem/região/semelhança/tecla
      teclas.py         6. teclas repetidas em loop (F7)
      alternar.py       7. alterna entre as janelas do jogo (clique + assist)
      alvo.py           estado do alvo, compartilhado por Next Target e Atacar
      simples.py        função genérica "imagem -> passos"
      base.py           o que toda função tem em comum
      definicoes.py     leitura, validação e gravação do funcoes.json
  PICO/       boot.py, code.py, hid_controller.py, command_parser.py
  SEQUENCES/  funcoes.json (configuração de cada computador)
  IMAGENS/    recortes usados no reconhecimento
  LOGS/       automation.log
```

### Regras do Next Target (todas editáveis no Ajustar)
**Como o alvo é reconhecido:** com "Atacar qualquer alvo, menos os da lista de NÃO atacar" marcado (padrão), há alvo vivo quando a barra de HP vermelha aparece na região da barra (obrigatória; marque com um monstro de HP cheio selecionado). Desmarcado, ataca só os alvos da lista de ATACAR (imagens), como antes.

1. Sem alvo válido, aperta a tecla de próximo alvo (F2) no intervalo configurado.
2. Alvo da lista de **não atacar**: aperta a tecla de cancelar e procura outro.
3. Qualquer outro alvo vivo (ou, no modo da lista, alvo da lista de **atacar**): entrega para a função Atacar.
4. **HP parado**: X s depois de achar o alvo, mede o HP do alvo pela cor da barra (até onde vai o vermelho), uma vez. Se ainda estiver acima do percentual de "cheio" (98%, editável), procura outro alvo (só F2). Não usa imagem: basta marcar a região da barra com um monstro de HP cheio selecionado; a região se ajusta sozinha. O painel mostra o HP do alvo em %.
5. N tentativas seguidas sem alvo válido: aperta a tecla alternativa (F5), espera e avalia o alvo que ela selecionou.
6. Opcional: desistir do alvo após X s de ataque.

O Atacar aperta as teclas de ataque enquanto houver alvo válido (lista editável: adicionar, remover, marcar como ativa; cada tecla com o seu intervalo) e para na imagem de morto. Ligado sozinho, ataca apenas alvos da lista de atacar e aperta a tecla de cancelar diante de um alvo de não atacar.

Não existe mais a regra "alvo sumiu": se o mob desaparecer sem a imagem de morto depois da checagem do HP, o Atacar continua apertando a tecla até você intervir ou até o limite da regra 6, se estiver ligado.

### Auto-calibrar, Mostrar regiões, Checagem geral e Perfil (botões no topo do painel)
- **Auto-calibrar:** com o jogo na frente (de preferência com um alvo selecionado), acha sozinho o seu status, a janela do alvo, o grupo, a barra de buffs e o chat (pelas âncoras em `IMAGENS\ancoras`) e preenche todas as regiões. Mostra uma prévia antes de gravar.
- **Auto-correção:** a cada 5 s o vigia confere se as janelas continuam no lugar. Se uma foi arrastada, as regiões dela andam junto sozinhas (aviso nas mensagens). Se o seu status sumir de vez, pausa.
- **Mostrar regiões:** desenha por cima do jogo todas as regiões configuradas (clique/ESC fecha).
- **Checagem geral:** lista verde/amarela/vermelha de placa, jogo, janelas, seu HP/MP, alvo, grupo, funções, imagens e sons.
- **Perfil:** cada computador tem o seu (regiões e posições; funções/teclas são iguais). Criado e aplicado sozinho pelo nome do PC; atualizado ao salvar no Ajustar, no auto-calibrar e na auto-correção. Arquivo: `SEQUENCES\perfis.json`.

### Captura compartilhada
- A mesma região pedida por várias funções no mesmo instante (ex.: o alvo, lido por Next Target, Atacar, Spoil, DEBUFF e Auto Loot; o seu HP, lido pelo Heal e pelo vigia) é fotografada **uma vez** e reaproveitada por até 80 ms. Com uma foto recente da tela inteira, qualquer região sai recortada dela. Nos testes: ~80% menos capturas.
- Ajuste em `config.py`: `CAPTURA_COMPARTILHADA_MS = 80` (0 desliga).
- A leitura do **alvo** (imagens + número de HP) também é compartilhada por 0,1 s entre Next Target/Assist, Atacar, SPOIL, DEBUFF e Auto Loot (`CACHE_ALVO_S`).
- Com tudo parado, o vigia lê o HP 1x/s (2x/s com funções ON). O programa roda com prioridade "abaixo do normal" no Windows, para o jogo nunca perder desempenho.

### HP/MP exatos e mob morto
- O texto "atual / máximo" das barras é lido (seu HP/MP e HP do alvo): o painel mostra `10101 / 10117` e as regras de % usam o valor exato. Se o número não for lido, vale a cor.
- **Mob morto:** a caveira no retrato do alvo (`IMAGENS\alvo\caveira.png`, semelhança mínima 0,8) conta, a menos que o número diga que o HP é maior que 0; ou o número "0 / ..." confirmado pela barra vazia (ou pela caveira).

### Teclas
- **END** traz a janela do jogo para a frente e liga (e pausa, na mesma tecla). **HOME** traz o painel para a frente (de verdade, mesmo minimizado). Editáveis no botão Teclas.

### Vigia e alertas (botão no topo do painel)
- **Jogo em foco:** clique em **Capturar janela do jogo** e depois no jogo (3 s). Com o jogo fora da frente (navegador, Discord, o próprio painel) tudo pausa na hora e a placa solta as teclas; ao clicar no jogo, continua sozinho. Se a pausa foi sua (F11), continua pausado.
- **Morte do seu personagem:** usa as barras de HP marcadas no Heal/Recharge (mesmo com o Heal desligado). HP 0% em 4 leituras seguidas (2 s) = **PARAR TUDO** (todas as funções em OFF). Alerta sonoro opcional.
- **Desconexão:** lista de imagens (o `dc.png`, com a frase "You have been disconnected from the server.", já vem na pasta IMAGENS) procurada numa região editável. Ao achar: PARAR TUDO + alerta.
- **Morte no grupo:** alerta opcional (não para nada).
- **Alarme:** repete a cada X s até apertar **OK** na faixa vermelha do painel. Som diferente para cada caso (som do Windows ou um .wav seu), com botão Testar.
- Morte e desconexão só disparam com alguma função em ON.
- **Seu status sumiu** (HP/MP fora da tela por 15 s): pausa e **volta sozinho** quando o status aparecer de novo (confere a cada 1 s enquanto pausado).
- **Janela do alvo:** sem alvo ela some; a busca dela na tela toda acontece no máximo a cada 30 s e em meia resolução (era a cada 5 s, ~250 ms cada).
- **Janelas arrastadas:** a janela só muda de lugar sozinha se a âncora for achada com nota alta (status/grupo 0,80, alvo 0,85, buffs/chat 0,90) **duas conferências seguidas no mesmo ponto** e, para status e alvo, se o número "atual / máximo" do HP aparecer embaixo; para o grupo, se algum nick cadastrado aparecer. Assim o "X" de outra janela (inventário, mapa) ou o chat aberto não levam as regiões para o lugar errado.

### Tema e ícone
- Todas as janelas (painel, Ajustar, Vigia e alertas, Galeria, Medir confiança, Escolher...) em **marrom-escuro com moldura bronze**, no estilo das janelas do jogo. As cores ficam em `PC\tema.py` (fácil de mudar).
- A barra de título do Windows continua; no **Windows 11** ela fica marrom-escura, no Windows 10 o Windows só permite escurecer para cinza. As caixas de mensagem (avisos e perguntas) são do próprio Windows e continuam claras.
- Ícone próprio (`PC\icone.ico`) no `AutomacaoPico.exe`, no título das janelas e na barra de tarefas. Ele entra no exe quando o `gerar_executavel.bat` roda.

### Painel
- Tema escuro; em janela larga fica em 2 colunas (funções | grupo, vigia e estatísticas), em janela estreita em 1 coluna com rolagem. Layout e o que mostrar: em Vigia e alertas.
- **Grupo:** barras de HP/MP suas e dos membros (cinza = morto, "?" = nick não achado).
- **Estatísticas da sessão:** tempo ligado, mobs mortos e por hora, Spoil (% de sucesso), Sweeps, heals, recharges, blocos de song, buffs, loot, mortes, desconexões. Botão Zerar. Não é gravado em arquivo.

### Atualizar
1. Salve o `PC_atualizacao.zip` na pasta do projeto (AUTOMACAO_PICO).
2. Feche o painel e dê dois cliques em **atualizar.bat**: backup automático em `BACKUPS`, aplica sem tocar em `SEQUENCES`, `LOGS` e nas suas imagens. **Se existir o `AutomacaoPico.exe`, ele é gerado de novo sozinho** (o exe não lê a pasta PC: sem isso ele continuaria na versão antiga).
3. Algo deu errado? **voltar_backup.bat**.

### Executável e versão
`gerar_executavel.bat` gera o `AutomacaoPico.exe` e **testa** o resultado (`AutomacaoPico.exe --teste`, relatório em `LOGS\teste_executavel.txt`). Se falhar, envie esse relatório.
A versão aparece no título do painel (`v2026.12.06.6`, com "(exe)" quando aberto pelo executável). Se o exe for de uma versão diferente da pasta PC, o painel avisa em vermelho: rode o `gerar_executavel.bat`.

### Assist
- Sem alvo: aperta a tecla de assist (**F12**) a cada **0,5 s**. Pegou o alvo do líder: Atacar/SPOIL/DEBUFF agem até o mob morrer; depois espera Sweep/Auto Loot e volta a dar assist. Durante a luta não aperta o assist.
- Lista de NÃO atacar: cancela e dá assist de novo. **Alvo do grupo** (nick cadastrado no Heal/Recharge aparecendo na janela do alvo): não ataca, só dá assist de novo (vale também com o Next Target).
- Ligar o Assist desliga o Next Target e vice-versa. O Bufar não pausa o Assist (só o Heal pausa).
- **Confirmação:** 0,8 s depois de pegar o alvo, aperta o assist mais 1 vez (se o líder trocou rápido, pega o novo).
- **Sem alvo por 3 s:** clique com o botão direito no nick do **YourBro** na janela do grupo (devolve o foco ao jogo se você trocou de tela ou ficou no chat) e assist de novo; repete a cada 3 s. O nick vem do cadastro do Heal/Recharge. No Ajustar do Assist o membro é escolhido numa lista com os membros do Heal/Recharge (mostra o nick dele; "(nenhum)" = não clica) e o botão **Testar clique** confere se o nick está aparecendo na janela do grupo e onde o clique vai cair (sem clicar). Tempo e botão também editáveis.
- **HP parado:** se o HP do alvo não cair por **3 s** depois que o ataque foi liberado, cancela e dá assist de novo (alvo bugado). Limite por alvo opcional.
- **Troca de mob no meio da luta** é percebida pelo HP máximo do alvo (número depois da "/"): conta como mob novo (SPOIL/DEBUFF entram de novo).
- **Alvo sumiu** (ESC, alvo perdido, mob sumiu sem caveira): **0,8 s** sem barra, sem número e sem caveira na janela do alvo → volta a dar assist na hora (vale também para o Next Target; só com a barra de HP do alvo marcada).
- Antes de atacar um alvo novo, a lista de NÃO atacar é conferida de novo numa captura nova (o nome e a barra vêm de duas capturas).

### Bufar: um buff por vez
- Solta **1 buff**, aperta o **assist** (função Assist ON) e deixa a rotina seguir por **2 s** ("Intervalo entre um buff e outro") antes do próximo. Opções no Ajustar do Bufar.
- **Songs / Buffs OL:** veja "Blocos" abaixo; no fim, assist.

### DEBUFF
- Por regra: **Alvos** (mobs que recebem; vazio = todos), **Mensagem** de sucesso no chat (confere e tenta de novo até **Tentativas**; só vale mensagem nova), **Reaplicar (s)** com o mesmo mob vivo (25 s; 0 = não). Região do chat no topo do Ajustar (o auto-calibrar preenche).

### Blocos SONG e Buffs OL (dentro do Bufar)
- **SONG** (padrão): VITA F6, EARTH F7, FURY F8, FIRE F9, WARRIOR F10, VAMPIRE F11, nesta ordem. Imagens em `IMAGENS\songs` (vita, earth, fury, fire, warrior, vampire).
- **Buffs OL**: os 11 ícones de `IMAGENS\buffs_ol`, desligados e sem tecla: preencha a tecla de cada um e marque "Usar o bloco Buffs OL" no Ajustar do Bufar.
- Como funciona:
  1. **Conferência do bloco**: todos os itens ativos na barra de buffs, na mesma linha, em qualquer ordem. Se estiver ok, nada a fazer.
  2. Faltou **1 ou mais** (2 leituras seguidas): lança **todos**, em ordem, com **1,6 s** entre eles. Desmarque "Lançar TODOS" para lançar só os que faltam.
  3. Depois confere **1 por 1** e relança só o que não apareceu (stun, debuff, silêncio...): até **3 tentativas**, **2 s** entre elas. Se ainda faltar, avisa e tenta de novo depois de 30 s ("Mín. entre blocos").
- Um ícone só conta como presente se: nota ≥ **Semelhança mínima**, ele se parece mais consigo do que com outro item do bloco **e** a **diferença de cor** média for ≤ **40** (0 a 255). Ícones de desenho parecido e cor diferente (FIRE × WARRIOR) dão diferença acima de 50; o mesmo ícone com o contador em cima fica perto de 25.
- Duração **300 s** (OL: 1200 s); nos últimos **60 s** o contador em cima do ícone atrapalha, então o sumiço é ignorado. "Testar" no Ajustar mostra nota, diferença de cor e a conferência do bloco.
- Tudo editável no Ajustar do Bufar. A migração mantém o SONG ligado/desligado como estava: confira a marca "Usar o bloco SONG".

### AOE (segue o líder e solta skills de área)
- **Líder sem mob:** aperta a tecla de assist (F12) a cada X s — o personagem fica com o líder selecionado e o segue.
- **Líder pegou um mob** (aparece a barra de HP): espera **0,5 s** (o líder junta os mobs) e usa as **skills da lista em ordem de prioridade** — a 1ª que estiver pronta, cada uma com a sua **recarga** — por até **5 s** ou até o mob morrer.
- **Passou dos 5 s:** aperta o assist de novo. Se o líder continua no **mesmo mob**, bate até matar; se ele **trocou de mob**, recomeça (espera + 5 s) no novo. Mob novo = HP máximo diferente ou HP que sobe de repente (mob do mesmo tipo).
- **Mob morreu:** volta ao assist. Lista de NÃO atacar, membro do grupo nunca atacado (alvo de jogador não tem barra de HP), confirmação, HP parado e o clique no nick do membro sem alvo funcionam como no Assist.
- Ligar o AOE desliga o Assist e o Next Target. Tudo editável no Ajustar (skills: nome, tecla, recarga, ativa, ▲▼ para a prioridade).

### Personagem (perfil por personagem)
- Botão **Personagem**: cada perfil guarda a configuração inteira (teclas, membros, songs...) com o nome do personagem e a imagem do nick (recortada de cima do seu CP/HP/MP).
- **Na abertura, uma vez**, o programa lê o nick logado e carrega o perfil dele. Não fica identificando depois; troque na mão pelo botão. As regiões (calibração) continuam as do PC.
- Salvar qualquer Ajustar atualiza o perfil em uso. Arquivos: `SEQUENCES\personagens\<nome>.json` e `IMAGENS\personagens\<nome>.png`.

### Exportar / Importar configuração
- **Exportar** gera um zip com a configuração, os perfis de personagem e **só as imagens usadas** (mais âncoras e nicks).
- **Importar** (no outro PC): guarda a configuração atual em `BACKUPS\antes_de_importar_<data>`, aplica a do zip e **acrescenta** as imagens que faltam — nunca troca uma imagem que você já tem.

### Imagens: miniaturas, Escolher e Galeria
- **Miniatura ao lado de cada imagem** em todos os Ajustar (songs, Buffs OL, buffs, nicks do grupo, alvos e não atacar, mensagens do Spoil/Debuff, dc do Vigia): borda **verde** = o arquivo existe; **vermelha com "?"** = não existe (nome errado ou imagem apagada). Muda na hora ao capturar ou digitar.
- **Clique na miniatura**: a imagem 4× maior, com o caminho e o tamanho, e os botões **Recapturar** e **Abrir pasta**.
- **Escolher...**: grade com as miniaturas da pasta (dá para trocar de pasta); clique na imagem e o campo é preenchido. Em campos de lista (alvos, dc), acrescenta.
- **Painel**: embaixo de cada função com imagens (Bufar), os ícones com moldura **verde** (ativo na última leitura), **vermelha** (faltando) ou **cinza** (função OFF). No card do Grupo, o nick capturado aparece ao lado do nome.
- **Galeria de imagens** (botão no topo): todas as imagens da pasta IMAGENS com miniatura e situação — **em uso** (e por qual função, ou pelo Auto-calibrar / pastas de alvos), **sem uso** e **faltando** (cadastrada, mas sem arquivo). Filtros por situação.
  - **Mover as sem uso para _sem_uso**: move (não apaga) para `IMAGENS\_sem_uso`, mantendo a pasta. O que está lá não é usado por nada; para usar de novo, traga de volta.
  - **Padronizar nomes**: renomeia para minúsculas, sem espaços e acentos (`Olacumen.png` → `olacumen.png`) e corrige o funcoes.json.
- **Nicks do grupo:** a posição de cada nick fica guardada; a cada leitura (0,3 s) só um pedacinho em volta dela é conferido (~1 ms para o grupo todo, antes ~25 ms). Se um nick que estava lá não bater (alguém saiu/entrou, a ordem mudou), procura todos de novo na hora. Dois nicks no mesmo lugar (ex.: YourBro × YourStepDad, que começam igual): fica só o de nota maior.
- Padrão de pastas: `songs`, `buffs_ol`, `buffs`, `grupo`, `alvos`, `nao_atacar`, `spoil`, `ancoras`, `alvo`.

### Medir confiança (botão no topo do painel)
Lista todas as imagens de buff/SONG/OL ativas com a nota de agora. Com o buff na barra, clique **"está"**; sem ele, **"não está"** (2–3 vezes cada). A sugestão é o meio entre as duas notas; **Aplicar sugestões** grava (no bloco vale a menor). Se "presente" e "ausente" se misturam, a sugestão fica vazia: a imagem ou a região está ruim — recorte de novo.

### Diagnóstico (botão no topo do painel ou tecla **Scroll Lock**)
Salva em `LOGS\diagnostico\<data_hora>`: `tela.png`, `regioes.png` (todas as regiões desenhadas) e `estado.txt` (versão, START, cada função com status, alvo, janelas e as últimas 80 linhas do log). Aperte na hora em que algo der errado e mande a pasta. Guarda os 20 mais recentes. A tecla é editável junto com START/PAUSE (não pode ser o Pause/Break, que é o PARAR TUDO).

### Log
`LOGS\automation.log` com no máximo 5 arquivos de 2 MB (o mais velho sai). A mesma mensagem repetida dentro de 30 s vira uma linha só, com "(+N iguais)". As mensagens de alvo (encontrado/morto/sumiu) sempre entram.

### SPOIL
- Em cada **alvo novo da lista do Spoil** (imagens do nome, como no Next Target, ou "todos os alvos"): aperta a tecla (**F3**), espera (**1 s**) e confere se apareceu a **mensagem de sucesso NOVA** na região do chat.
  - Sucesso → libera o DEBUFF e o ataque. Falhou → Spoil de novo, até **2 tentativas**; esgotou → ataca assim mesmo.
  - Mensagem antiga no chat não engana: as antigas só sobem; só vale a que aparece embaixo depois de apertar.
  - Alvo morreu/sumiu durante o Spoil → desiste e o Next Target segue.
- Ordem: **SPOIL → DEBUFF → ataque**.
- **Sweep:** quando um alvo spoilado morre, aperta a tecla de Sweep N vezes **antes do Auto Loot** (vazio = não usa).
- A imagem padrão da mensagem é `IMAGENS/spoil_sucesso.png`. Alvos capturados vão para `IMAGENS/spoil`.

### DEBUFF
A cada alvo novo (encontrado pelo Next Target ou selecionado à mão), aplica as regras em ordem, uma vez por alvo, e só então libera o Atacar, que bate até o alvo morrer. Cada regra: tecla da skill, espera (tempo de conjuração), imagem opcional (ex.: ícone do debuff ausente no alvo → aplica; sem imagem → aplica sempre), região, semelhança, "só na tela" e clique opcional. Se o DEBUFF não terminar em "Liberar o ataque após (s)", o ataque começa assim mesmo. O tempo do HP parado só começa a contar depois do DEBUFF.

### Auto Loot
Quando aparece a imagem de morto, aperta a tecla de loot (F4) N vezes (4), com um intervalo entre os toques (0,3 s), e só então o Next Target chama o próximo alvo. Tudo editável no Ajustar: tecla, vezes, intervalo, espera depois do loot, "só na tela" e o tempo máximo de espera do Next Target (5 s). Trocas de alvo por outros motivos (HP parado, não atacar, limite de tempo) não disparam o loot.

### Nomes e numeração
O nome de cada função é editável no campo "Nome no painel" do Ajustar. O **número** vem sozinho da ordem no painel (1. Next Target, 2. Assist, 3. AOE, 4. Atacar, 5. SPOIL, 6. DEBUFF, 7. Auto Loot, 8. Bufar, 9. Heal/Recharge, 10. Pressionar teclas, 11. Alternar telas) — não precisa digitar.

### Bufar: lista de regras
**Bufar – reconhecimento:** um buff só conta como presente se, no ponto em que foi achado, ele se parece mais consigo mesmo do que com qualquer outro buff cadastrado (evita trocar buffs parecidos). Só age depois de N leituras seguidas com o buff ausente (padrão 2, editável). **Modo diagnóstico** (caixa no Ajustar, desligado por padrão): grava em `LOGS\diagnostico` a captura, uma imagem marcando onde cada buff foi achado e uma linha com tela, região, buff, nota e resultado (máximo de 200 imagens). **Teste sem o jogo:** `python testar_buffs.py captura.png` mostra a nota de cada buff numa captura gravada (tela inteira ou só a barra) e grava `captura_resultado.png`.

**Confirmação (Bufar, desligada por padrão):** depois de apertar a tecla, a regra confere se o ícone apareceu com nota ≥ 0,90 em até 3 s. Confirmado: só usa de novo depois da "Espera" da regra (ex.: 300 s). Não confirmado (a tecla falhou): tenta de novo em 3 s. Tudo editável por regra; desmarcando "Confirmar", a regra volta a só apertar e esperar.

Cada uma dessas funções é uma lista de regras, e cada regra tem a sua própria imagem, região, semelhança mínima, condição (presente ou ausente), tecla e espera. No Ajustar dá para adicionar, remover, desativar, capturar a imagem, marcar a região e testar cada regra separadamente.

```json
{"nome": "mp", "imagem": "mp", "regiao": {"left": 900, "top": 980, "width": 120, "height": 40},
 "confianca": 0.7, "quando": "presente", "tecla": "F1", "espera_s": 3, "ativa": true}
```

### Heal/Recharge (HP/MP pela cor)
- **Seu personagem:** marque a barra de HP e a de MP do seu status **com HP e MP cheios**; o programa ajusta a região sozinho. Para se curar, clica no seu próprio status.
- **Grupo (até 8):** marque a **janela do grupo inteira**, adicione cada membro (nome) e clique em **Capturar nick** (arraste só sobre o nome). A ordem do grupo pode mudar: o nick é procurado a cada leitura. Depois, com alguém de HP ou MP cheio, clique uma vez em **Calibrar barras do grupo** (mede onde ficam as barras em relação ao nick; vale para todos).
- Cores: HP = vermelho, MP = azul. O **amarelo (CP) é ignorado**. Números brancos por cima da barra não atrapalham.
- **Regras** (quantas quiser; cada uma com Ativa, Para quem = todos/eu/grupo/nome, Abaixo de %, Tecla, Espera = tempo de conjuração, Recarga = só usa de novo após N s):
  - **Heal**: HP abaixo de X% → clica no membro → tecla. Com várias regras (ex.: <70% F1 e <40% F6), usa a de menor % que se aplica.
  - **Recharge**: MP abaixo de X% → clica no membro → tecla.
  - **Heal em grupo**: N ou mais com HP abaixo de X% → tecla, sem clicar.
  - **Ressurreição**: membro com 0% → clica nele → tecla.
- Ordem: heal em grupo → heal (menor HP primeiro; empate = você) → ressurreição → recharge (menor MP primeiro).
- Depois de clicar em alguém, aperta a **tecla de assist** (obrigatória) para voltar ao alvo.
- **Prioridade:** enquanto cura (inclusive a espera de conjuração) as outras funções esperam e depois continuam. O **Bufar** também tem prioridade sobre a rotina normal (e espera mais "pausar_outras_s", padrão 1,5 s, depois do último buff); a cura passa na frente do Bufar.
- As regras antigas do Recharge por imagem ficam guardadas em `regras_por_imagem_antigas` no funcoes.json.

### START/PAUSE geral
- **F12** inicia e **F11** pausa (editáveis no botão "Teclas" do painel), com qualquer janela em foco. Também há o botão grande no topo do painel.
- O programa sempre abre em **PAUSE**. No PAUSE nenhuma função age, mas cada uma mantém o seu ON/OFF.
- As teclas F11/F12 que a própria placa envia são ignoradas, e o jogo continua recebendo essas teclas. Se uma função usar a mesma tecla do START, apertar essa tecla à mão também liga o bot.
- O PARAR TUDO (Pause/Break) desliga todas as funções e pausa.

### Duas janelas: Alternar telas e "só na tela"
- **7. Alternar telas**: lista de etapas que se repetem. Cada etapa move o mouse para X, Y, clica (direito) para dar foco à janela, aperta a tecla de assist N vezes e fica "tempo na tela" segundos. Posições pelo botão "Capturar posição" (3 s com o mouse parado no ponto).
- Toda função tem **"Só na tela"** (qualquer, 1 ou 2), e cada regra do DEBUFF/Bufar/Recharge também. Com o Alternar telas ligado, só age quando a sua tela está em foco; desligado, tudo vale.
- Regras podem **clicar em X, Y antes da tecla** (ex.: retrato do membro do grupo na TELA 2). Clique e tecla saem juntos e a janela nunca troca no meio de uma ação.
- O tempo de ataque do Next Target (HP parado, desistir após X s) só conta com a tela dele em foco.

## Instalação

### 1. Pico (uma vez)

1. Instale o CircuitPython: segure **BOOTSEL**, conecte o USB, e copie o arquivo `.uf2` do Raspberry Pi Pico (circuitpython.org/board/raspberry_pi_pico) para a unidade `RPI-RP2`. A unidade `CIRCUITPY` aparece.
2. Copie para a unidade `CIRCUITPY` todo o conteúdo da pasta `PICO` (os 4 arquivos `.py` e a pasta `lib`, que já traz a `adafruit_hid` em código-fonte .py, que funciona em qualquer versão do CircuitPython). Tutorial completo em `TUTORIAL_PLACA_NOVA.pdf`.
3. Copie os quatro arquivos de `PICO/` para a raiz de `CIRCUITPY`.
4. **Desconecte e reconecte o cabo USB.** O `boot.py` só vale depois disso.

O Windows deve passar a mostrar duas portas COM novas, um teclado HID e um mouse HID. Isto substitui o `code.py` antigo da placa; guarde uma cópia se quiser voltar.

### 2. PC

```
cd AUTOMACAO_PICO\PC
pip install -r requirements.txt
python main.py
```

`opencv-python`, `mss` e `numpy` só são usados por funções com reconhecimento de imagem.

## Uso

- **Indicador de conexão**: verde quando o Pico respondeu ao handshake. A porta é detectada sozinha; para forçar, defina `PORT = "COM5"` em `config.py`.
- **Botão ON/OFF por função**: cada uma liga e desliga de forma independente. Desligar uma função interrompe a sequência dela se estiver no meio.
- **PARAR TUDO** (ou a tecla **Pause/Break**, com qualquer janela em foco): desliga todas as funções e solta todas as teclas e botões. O atalho é configurável em `config.py`.
- **cursor X= Y=**: mostra a posição atual do mouse em pixels, para você anotar os pontos.
- Uma função sem passos não liga e avisa no log.

Duas funções nunca usam teclado/mouse ao mesmo tempo: uma espera a outra terminar a sequência (ordem de chegada).

## As cinco funções (já configuradas em `SEQUENCES/funcoes.json`)

| Função | Comportamento |
|---|---|
| **1. Next Target** | Enquanto não houver alvo, aperta **F2** a cada 2 s e procura as imagens de alvo na região `477, 32, 109x109`. Ao achar uma, para o F2 e aguarda `dead.jpeg`; quando ela aparece, volta a apertar F2. |
| **2. Atacar** | Com um alvo encontrado, aperta **F1** a cada 1 s até aparecer `dead.jpeg`. |
| **3. Summon** | A cada 5 s procura `pet.jpeg` na região `6, 911, 305x100`. Se não achar, aperta **F12** e espera 7 s. |
| **4. Bufar** | Na região `12, 688, 429x120`, para cada buff ausente aperta a tecla do keypad: acumen=1, haste=2, ctr=3, shield=4, ww=5, mdef=6. |
| **5. Heal/Recharge** | Lê HP/MP (pela cor) do seu personagem e de até 8 membros do grupo (achados pelo nick) e cura/recarrega conforme as regras. |

Next Target e Atacar compartilham o estado "procurando / atacando" (bloco `combate` do JSON), mas cada uma tem seu botão: com Atacar em OFF, o Next Target só seleciona o alvo e espera ele morrer; com Next Target em OFF, o Atacar bate em qualquer alvo que você selecionar à mão.

**Imagens**: pasta `C:\Users\<REDACTED>\Downloads\crystal\IMAGENS` (definida em `config.py`). Nela ficam `dead.jpeg`, `pet.jpeg`, `mp.jpeg`; os buffs em `IMAGENS\buffs\`; e as imagens de alvo em `IMAGENS\alvos\` (qualquer imagem colocada ali vira alvo) ou listadas em `"alvos"` no JSON.

Campos do bloco `combate`: `regiao`, `alvos`, `pasta_alvos`, `imagem_morto`, `confianca` e `tempo_max_ataque_s` (0 = desligado; se preenchido, desiste do alvo após esse tempo sem ver `dead.jpeg`). Campos de Bufar: `checar_a_cada_s`, `espera_entre_s` (entre uma tecla e outra) e `espera_apos_s` (antes de checar de novo o mesmo buff).

## Criando outras funções (tipo "simples")

```json
{
  "id": "bufar",
  "nome": "4. Bufar",
  "intervalo_s": 7,
  "checar_a_cada_s": 2,
  "condicao": {
    "imagem": "buff.png",
    "regiao": {"left": 24, "top": 533, "width": 282, "height": 103},
    "quando": "ausente",
    "confianca": 0.6
  },
  "passos": [
    {"command": "mouse_click", "x": 235, "y": 654, "button": "RIGHT", "after_ms": 300},
    {"command": "key_press", "key": "F9", "duration_ms": 80}
  ]
}
```

| Campo | Significado |
|---|---|
| `intervalo_s` | espera depois de executar os passos, antes do próximo ciclo |
| `checar_a_cada_s` | espera entre verificações quando a condição não foi atendida |
| `condicao` | `null` = executa sempre. Com imagem: executa quando ela está `"ausente"` ou `"presente"` na região (`"regiao": null` = tela inteira) |
| `imagem` | arquivo dentro de `IMAGENS/` (precisa ser menor que a região) |
| `passos` | sequência enviada ao Pico |

Passos disponíveis (tempos em milissegundos; `after_ms` é opcional em todos):

| `command` | Campos |
|---|---|
| `key_press` | `key` ou `keys` (lista, para combinações), `duration_ms` |
| `key_down` / `key_up` | `key` ou `keys` |
| `mouse_click` | `button` (`LEFT`, `RIGHT`, `MIDDLE`), `duration_ms`, e opcionalmente `x`, `y` em pixels |
| `mouse_move` | `x`, `y` em pixels |
| `mouse_down` / `mouse_up` | `button` |
| `mouse_scroll` | `amount` (-127 a 127, vertical) |
| `wait` | `ms` |

Nomes de tecla: `A`–`Z`, `0`–`9`, `F1`–`F12`, `ENTER`, `ESC`, `TAB`, `SPACE`, `CTRL`, `SHIFT`, `ALT`, `UP`, `DOWN`, `LEFT`, `RIGHT` e os demais nomes de `adafruit_hid.keycode.Keycode`. Reinicie o `main.py` depois de editar o arquivo.

## Protocolo (JSON, uma mensagem por linha)

| PC → Pico | Resposta |
|---|---|
| `{"id":1,"command":"hello","host_timeout_ms":5000}` | `result` com `device`, `fw`, `proto` |
| `{"id":2,"command":"ping"}` / `status` | `result` com `state`, `held`, `completed` |
| `{"id":3,"command":"seq","steps":[...]}` | `ack` ao aceitar, `done` ao terminar (`reason`: `completed`, `stopped`, `host_lost`, `error`) |
| `{"id":4,"command":"key_press","key":"F7","duration_ms":150}` | igual a `seq` de um passo |
| `{"id":5,"command":"stop"}` | `result`; a sequência em curso recebe `done` com `stopped` |
| `{"id":6,"command":"release_all"}` | `result` |

Erros: `{"type":"error","id":N,"code":"...","message":"..."}` com `bad_json`, `unknown_command`, `bad_key`, `bad_button`, `bad_value`, `bad_steps`, `missing_field`, `busy`, `too_long`, `internal`. O Pico só executa comandos desta lista; nada recebido é tratado como código.

## Segurança

- **Parada de emergência**: o Pico lê a serial antes de cada trecho de execução, então `stop` sempre passa na frente.
- **Watchdog**: se o PC ficar 5 s sem falar (programa fechado, travado, cabo de dados caído) com algo pressionado ou em execução, o Pico solta tudo sozinho.
- **Falhas**: qualquer erro durante uma sequência solta todas as teclas e botões antes de reportar.
- **Reconexão**: o PC tenta reconectar a cada 2 s. Ao perder a conexão, todas as funções vão para OFF e **não religam sozinhas**.
- Limites: 400 passos por sequência, 10 min por espera, 6 teclas simultâneas mais modificadores (limite do HID).

## Testes de validação

**O que foi verificado em simulação** (firmware rodando no PC com `usb_hid`/`usb_cdc` e a tela simulados, 42 de 42 verificações): as cinco funções com seus tempos, handshake, duração de tecla, combinação, conversão pixel → absoluto, rejeição de comandos inválidos, parada de emergência, recusa de sequência concorrente, duas funções simultâneas sem intercalar, OFF individual e watchdog.

**O que NÃO foi testado**: nada rodou em um Pico real nem no Windows. O painel (`main.py`), o atalho global, o descritor do mouse absoluto e o reconhecimento de imagem só passaram por verificação de sintaxe.

Roteiro para validar no hardware, nesta ordem:

1. Reconecte o Pico e abra `python main.py`: o indicador deve ficar verde.
2. Copie `exemplo_funcoes.json` sobre `funcoes.json`, abra o Bloco de Notas e ligue "Exemplo: combinação": deve selecionar tudo e digitar `w` por 2 s.
3. Ligue "Exemplo: periódica" com os pontos ajustados: o cursor deve ir ao ponto exato e clicar com o botão direito. Se parar deslocado, veja "mouse no lugar errado" abaixo.
4. Com uma função rodando, aperte Pause/Break: tudo deve parar.
5. Com uma função segurando tecla, feche o `main.py` pelo Gerenciador de Tarefas: a tecla deve soltar em até 5 s.

## Possíveis erros

| Sintoma | Causa provável e solução |
|---|---|
| Indicador fica vermelho | `boot.py` não aplicado (reconecte o cabo); porta aberta em outro programa (feche o script antigo, Thonny, Mu); `adafruit_hid` ausente em `lib/` |
| LED do Pico piscando, nada funciona | erro no firmware: abra a porta de console (a outra COM) num terminal serial para ler a mensagem |
| Mouse no lugar errado | mais de um monitor (o mouse absoluto mapeia a tela principal; informe se o jogo roda em outra) ou escala do Windows diferente de 100% |
| Símbolo errado ao usar teclas de pontuação | o Pico envia posições físicas no padrão US; com teclado ABNT2 algumas diferem. Letras, números e F1–F12 não mudam |
| Função "desligada - instale..." | falta `opencv-python`, `mss` ou `numpy` |
| Função "imagem ... maior que a região" | recorte a imagem menor que a região configurada |
| Jogo ignora a tecla | aumente `duration_ms` (toques abaixo de ~30 ms podem ser perdidos) |
