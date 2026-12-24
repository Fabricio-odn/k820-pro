# Protocolo do Ajazz AK820 Pro (0c45:800a)

Decifrado em 20/11/2026 a partir do software oficial (`DeviceDriver.exe` 1.0.0.5, o mesmo para os PIDs `8009` e `800A`), rodando no Wine com os pacotes registrados por `scripts/captura/hidlog.c` (LD_PRELOAD). As capturas estão em `captures/` e os testes em `tests/test_capturas.py` conferem byte a byte que o `k820_pro` reproduz o que o software oficial manda.

## Interfaces USB (pelo cabo)

| Interface | Usage page | Uso |
|---|---|---|
| 0 | teclado | teclas (nunca mexer) |
| 1 | consumer | teclas multimídia |
| 2 | 0xff68 | dados da tela: output report de 4096 bytes, input de 64 |
| 3 | 0xff13 | configuração: feature report de 64 bytes |

O descritor não declara report IDs, mas o primeiro byte de cada feature report funciona como um. No hidraw, um pacote que começa com 0x00 precisa de um 0x00 extra na frente (o kernel trata o primeiro byte como report ID e o descarta).

O driver web (ajazz.driveall.cn, protocolo `AA`/`55` com comando 0x10) não funciona com esta unidade. O dongle 2.4 GHz tem protocolo próprio, descrito no fim deste documento.

## Transações (interface 3)

Pacote de controle: `04 cmd b2 00 00 00 00 00 b8 00...` (64 bytes). Depois de cada um o software faz um GET_FEATURE; a resposta ecoa o pacote com o byte 3 = 01.

| Operação | Sequência |
|---|---|
| Iluminação | `18`, `13 b8=01`, dados, `02`, `f0` |
| Teclas (camada normal) | `18`, `11 b8=09`, 9 pacotes (tabela), `02`, `f0` |
| Teclas (camada Fn) | `18`, `27 b8=09`, 9 pacotes, `02`, `f0` (só vista zerada) |
| Luz por tecla | iluminação com efeito `0x80`, depois `18`, `23 b8=09`, 9 pacotes, `02`, `f0` |
| Configurações | `18`, `17 b2=01 b8=01`, dados, `02` |
| Relógio | `18`, `28 b8=01`, dados, `02` |
| Tela | `18`, `72 b2=02 b8=nº de blocos`, blocos na interface 2, `02` |
| Restauração de fábrica | `19`, `15 b8=08`, 8 pacotes zerados, `02`, e regrava teclas, Fn, iluminação e configurações padrão |

`f5 b8=09` é uma consulta que o software repete o tempo todo enquanto está aberto; a resposta traz `00`, `01` ou `ff` no byte 3. Não é necessária.

### Iluminação (dados)

`[efeito, R, G, B, 0, 0, 0, 0, arco-íris, brilho 0-5, velocidade 0-5, direção, 0, 0, AA, 55, 0...]`. Efeitos 0x00 a 0x13 e 0x80 (personalizado, cores da tabela `23`). Padrão de fábrica: `0b` (onda), arco-íris, brilho 5, velocidade 3.

### Tabelas de 144 entradas (`11`, `27`, `23`)

576 bytes = 144 entradas de 4 bytes, mandados em 9 pacotes; os dois últimos bytes são `AA 55`. A posição de cada tecla é o `key_index`/`light_index` do layout (`k820_pro/layout.py`; Caps Lock = 55).

- **Teclas** (`11`): entrada zerada = função de fábrica. `[02, modificadores, código HID, 0]` para tecla ou atalho (Ctrl esquerdo sozinho = `02 01 00 00`); `[03, uso consumer LE, 0]` para multimídia (Aumentar volume = `03 e9 00 00`).
- **Luz por tecla** (`23`): `[índice, R, G, B]`; o índice vai preenchido em toda posição que tem tecla, mesmo sem cor.

### Configurações (dados)

`[0, b1, 0, 0, 0, b5, sono, 0, resposta, 0..., AA, 55]`. Sono: 0 = nunca, 1 = 1 min, 2 = 5 min, 3 = 30 min. Resposta: nível 1 a 5. Padrão: b1 = 1, b5 = 0, sono = 2, resposta = 2. O significado de b1 e b5 é desconhecido (b5 virou 1 numa das capturas); são repassados como observados.

O nível de resposta é o tempo de filtro do contato (debounce). Pelo cabo, segundo a [análise do software oficial feita por TheJenos](https://gist.github.com/TheJenos/9d5116a1dd6896388b4fb6f5fbf66ce7): 2-3, 5-6, 8-9, 13-14 e 17-18 ms, do nível 1 ao 5. Não medimos aqui, e não há valores conhecidos para o dongle.

### Bateria

Não aparece nas nossas capturas pelo cabo. O pacote veio do [ak820-center](https://github.com/Twyx22/ak820-center) e foi testado no `800a` (firmware 1.10) em 24/12/2026, com o aval do mantenedor: SET_FEATURE `20 01 00…` (64 bytes, sem o `04` e sem a sequência `18`/`02`), GET_FEATURE com report ID `20`, resposta `20 01 00 <carga>`.

- A resposta vista foi `ff`. O ak820-center interpreta como "no cabo, cheia"; não confirmamos se muda durante a carga, então o programa só diz "No cabo".
- Pelo dongle, o comando `20` devolve a carga (1 a 100) no byte 3, segundo três projetos independentes. Neste teclado ele vem sempre `00`, mesmo acordado: foi assim na `sessao3-dongle.log` e em novo teste em 24/12/2026.
- Por Bluetooth o teclado tem o serviço de bateria padrão (GATT `180f`) e informa a porcentagem: 98% no teste de 24/12/2026. O programa a lê do BlueZ (`k820_pro/bluetooth.py`), sem mandar nada ao teclado.
- Por Bluetooth não há canal de configuração (leitura dos serviços em 24/12/2026). O descritor HID só tem teclado, mouse, multimídia, energia e o botão giratório, sem a usage page `ff60` do dongle. O serviço `fee0`/`fee1` se descreve como "OTA Channel", de atualização de firmware: **não escrever nele**. Há ainda um relatório feature (id 6, 1 byte, valor `00`) que não aparece no descritor e tem função desconhecida.
- Nenhum comando conhecido informa tempo restante ou se está carregando. O programa estima o tempo pelas leituras guardadas (`k820_pro/bateria.py`).

### Relógio (dados)

`[0, 01, 5a, ano-2000, mês, dia, hora, minuto, segundo, 0, dia da semana (domingo = 0), 0..., AA, 55]`.

### Tela

Dados = cabeçalho de 256 bytes (`[nº de quadros, tempo de cada quadro em unidades de 2 ms...]`, completado com `ff`) + quadros de 128×128 em RGB565 little-endian, completados com `ff` até um múltiplo de 4096. Cada bloco vai como output report de 4096 bytes na interface 2, e o teclado responde `01 5a 02` em um input report antes do próximo. Até 140 quadros (`gif_maxframes` do software).

## Dongle 2.4 GHz (`0c45:fdfd`, interface 3)

Gravado em `captures/sessao3-dongle.log` com o software oficial (o `config.xml` dele lista o modo `2.4G TYPE-A` em `MI_03`). Bluetooth não aparece como modo no software oficial.

Interfaces do dongle: 0 teclado, 1 mouse, 2 multimídia/sistema, **3 configuração** (usage page 0xff60, input e output de 32 bytes), 4 vendor de 64 bytes (não usada pelo software oficial nas ações gravadas).

Cada pacote é um output report de 32 bytes: `[comando, tamanho, posição, dados (até 28), …, soma]`, com o último byte igual à soma dos 31 anteriores. O teclado responde com um eco `[comando, tamanho, posição, 0…, soma]` no input report da mesma interface. Se o teclado estiver dormindo ou desligado, não há eco.

| Comando | Uso | Dados |
|---|---|---|
| `02` | identificação | sem dados; a resposta traz `45 0c 0a 80` (VID/PID `0c45:800a`) e `10 01` (firmware 1.10) |
| `20` | bateria e presença, a cada 15 s | `[00]` (tamanho 1); a resposta traz a carga no byte 3 (veja Bateria) |
| `05` | iluminação | os 16 primeiros bytes do pacote de luz do cabo (até o `AA 55`) |
| `05` + `14` | luz por tecla | `05` com o efeito `0x80`; depois a tabela de 576 bytes do cabo em 21 pacotes `14`: posições 0 a 19 com 28 bytes, posição 20 com 16 |
| `03` | uma tecla | posição = índice da tecla; 4 bytes da ação, como no cabo. Para voltar ao padrão, o software manda `02 00 <código original> 00` |
| `07` | ajustes | os 14 primeiros bytes do pacote de ajustes do cabo + `AA 55` |
| `0c` | relógio | os 14 primeiros bytes do pacote de relógio do cabo + `AA 55` |

A tela não tem comando pelo dongle (o layout oficial marca `screen="0"` no modo sem fio) e a restauração de fábrica não foi gravada; os dois ficam só pelo cabo.
