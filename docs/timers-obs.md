# Timers › "Ler do OBS" (cooldown de magia pela imagem do OBS)

Um timer de áudio pode começar pela tecla (tempo fixo, como sempre) ou por **Ler do OBS**: o app olha o ícone da magia na
imagem da Captura de jogo do OBS e segue o número de cooldown que o Tibia escreve nele. Serve para magias cujo cooldown
muda durante a caça (ex.: UE do sorcerer, que cai ~1 s a cada beam).

Nada é lido do Tibia: só `GetSourceScreenshot` do obs-websocket 5 (porta e senha de
`%APPDATA%\obs-studio\plugin_config\obs-websocket\config.json`, via `obs_live.conexao_obs`). Nenhuma tecla é apertada.
A captura normal da tela não serve: o Tibia usa WDA_MONITOR e fica preto (ver docs/obs-live.md).

## Peças

- `leitor_obs.py`
  - `ler_numero(icone)`: OCR dos dígitos (branco com contorno preto de 1 px, centralizado) por máscaras de bits (`GLIFOS`).
    Tibia mostra inteiro de 11 s para cima ("39") e uma casa abaixo disso ("10.9"), truncando.
  - `ler(icone, pronto)`: `('cd', "38")`, `('pronta', None)` (igual à foto de referência, comparando em 8x8),
    `('escura', None)` (escurecido sem número legível, ex. cursor tapando) ou `('nao_confere', None)`.
  - `encaixar(imagem, x, y)`: acha o quadrado de 32 px em volta do clique pela moldura mais uniforme; `None` se não houver
    moldura (ex. barras com ícones menores).
  - `Leitor(ao_ler, ritmo)`: thread de fotos (jpg ~140 ms cada no OBS) só enquanto existe timer do OBS ligado.
    O ritmo vem de `Motor._ritmo_obs`: uma foto atrás da outra (~6/s) a até 2,5 s do aviso ou do fim, 4/s até 6 s,
    1/s quando falta mais, 2/s esperando a magia ser solta.
- `audio_timers.EstadoObs`: a volta começa quando aparece um número ≥ `obs.minimo` (padrão 3 s, para ignorar o cooldown
  de grupo de ~2 s que aparece em todos os ícones de ataque). Cada foto diz que o fim está em
  [hora + número, hora + número + passo) (±0,04 s); as faixas se cruzam e o fim estimado é o meio (fica a ~0,05 s do
  real). Foto fora da faixa = cooldown cortado (beam): recomeça pela foto (queda > 3 s precisa de 2 fotos).
  O ícone mostra o maior entre o cooldown da magia e o de grupo: número pequeno acima da faixa é o grupo tapando o fim
  e é ignorado, então o aviso toca quando a magia acaba (antes, esperava o grupo: ~1 s de atraso na caça).
  Ícone limpo encerra na hora se faltava < 1,5 s; longe do fim, precisa de 2 fotos.
- `web_api.audio_obs_foto` / `audio_obs_marcar(x, y, exato=False)` e a janela `#modal-obs-icone` (foto → clique → lupa 4x
  → clique no ícone → setas de ajuste fino de 1 px). O ícone precisa estar pronto na foto (vira a referência).
- Barra no Tibia: a barra do timer (overlay, `cfg_barra`) usa `restante / duracao` do estado; no modo OBS a duração
  é a da volta lida, então a barra cai junto quando a beam corta. Trocar um timer de tecla para "Ler do OBS" mantém
  a barra e a posição dela.
- Configuração no timer: `"gatilho": "obs"`, `"obs": {"caixa": [x0, y0, x1, y1], "icone": "<png base64>", "minimo": 3}`.

## Limites

- A caixa é em pixels da imagem do OBS: mudar a barra de lugar, o tamanho da Captura de jogo ou a escala da interface do
  Tibia exige escolher o ícone de novo.
- Ícones de 32 px (tamanho normal). Barras com ícones menores não são reconhecidas.

## Testes

`test_leitor_obs.py` usa recortes reais (`test_leitor_obs_icones.png`, `test_leitor_obs_barra.png`). Conferido também
com 3 gravações (3.100 fotos, knight e sorcerer, com beam) e com leituras ao vivo de caças em 15/12/2026 (fim real
medido pela foto do último décimo e a primeira foto limpa).

## Mirror na hora de escolher o ícone

O Mirror é uma janela por cima do Tibia: a Captura de jogo do OBS não pega ela. Quem clica onde o Mirror mostra a magia (em cima do personagem) acertaria o mapa. A foto vem com os Mirrors do perfil ativo (`leitor_obs.mirrors_na_foto`, só leitura do `mirrors.json`) e um clique dentro de um deles leva a lupa para o ícone original, na barra de magias.

## Só para o administrador

"Ler do OBS" só aparece para quem ativou o código de administrador em Configurações (o mesmo que abre o menu Admin: `recursos-dono.json` com `admin_ia: true`). Sem ele: o botão não aparece no formulário, `audio_obs_foto`/`audio_obs_marcar` recusam e o motor não olha o OBS (`Motor(obs_liberado=...)`).

## Item no slot (colar, anel)

Tipo `gatilho: "slot"` (também só para o administrador). Lê o número embaixo do item no equipamento:
cargas (`"348"`, o colar some quando acabam) ou tempo (`"56m"`, o item descarrega quando acaba).

- **Leitura** (`leitor_obs.ler_contagem`): fonte própria do slot (`GLIFOS_SLOT`, dígitos 0–9 e "m"), pixels
  cinza-claros (o desenho do item tem cor), linhas `SLOT_TOPO`..+7, alinhado à direita (`SLOT_DIREITA`).
  Lê da direita para a esquerda; cada dígito pode terminar até 5 colunas antes do anterior (o "1" é estreito
  e fica no meio do espaço de um dígito). Conferido em 660 fotos do colar e do anel, sem erro.
- **Escolha** (`encaixar_slot`): o quadrado é alinhado pelo número (sempre na mesma linha e coluna do slot).
  A altura certa vem do contorno preto do número (`_contorno_slot`): logo acima e logo abaixo de cada dígito
  não tem nada claro. Assim o desenho do item pode encostar no número (caveira branca, pingente do Garlic
  Necklace entre o "1" e o "2", pedra clara ao lado) sem atrapalhar.
- **Situação** (`ler_slot`): `conta` (com o número), `vazio` (sem número e sem o item) ou `nao_confere` (sem número
  e com o mesmo item: cursor em cima). O slot vazio é reconhecido pelos pixels "vivos" (com cor ou claros) do
  desenho: com item, 60–115; vazio, 0 (só o fundo e a silhueta apagada). Outra coisa no lugar (mais de 15% do
  desenho mudou) também é `vazio`; o anel animado muda até 9% entre quadros.
- **Estado** (`audio_timers.EstadoSlot`): avisa uma vez quando o número chega a `obs.abaixo` ("Colar: 20 cargas",
  "Anel: 5 min") e de novo quando o item acaba ("Colar acabou!"): 2 fotos `vazio`, 6 `nao_confere` ou o número 0.
  Na última carga (2 ou menos) ou no último minuto (`no_fim`), o motor lê o OBS sem pausa e **uma** foto vazia
  já avisa. Medido ao vivo com um colar de 5 cargas: aviso 0,02 s depois da primeira foto vazia (antes: 3 s, e
  com a UE contando nem chegava a avisar).
  Volta a vigiar quando um item com número aparece no slot. Sem barra e sem "avisar antes" em segundos.
- Formatos ainda não vistos (horas, segundos): o número não é lido, mas `tem_texto_slot` evita dizer que acabou.
