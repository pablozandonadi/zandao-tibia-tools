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
  - `Leitor`: thread que tira 4 fotos/s (jpg ~90-150 ms no OBS) só enquanto existe timer do OBS ligado.
- `audio_timers.EstadoObs`: a volta começa quando aparece um número ≥ `obs.minimo` (padrão 3 s, para ignorar o cooldown
  de grupo de ~2 s que aparece em todos os ícones de ataque); o fim acompanha o número (queda grande precisa de 2 fotos
  seguidas); duas fotos "pronta" seguidas encerram antes.
- `web_api.audio_obs_foto` / `audio_obs_marcar(x, y, exato=False)` e a janela `#modal-obs-icone` (foto → clique → lupa 4x
  → clique no ícone → setas de ajuste fino de 1 px). O ícone precisa estar pronto na foto (vira a referência).
- Configuração no timer: `"gatilho": "obs"`, `"obs": {"caixa": [x0, y0, x1, y1], "icone": "<png base64>", "minimo": 3}`.

## Limites

- A caixa é em pixels da imagem do OBS: mudar a barra de lugar, o tamanho da Captura de jogo ou a escala da interface do
  Tibia exige escolher o ícone de novo.
- Ícones de 32 px (tamanho normal). Barras com ícones menores não são reconhecidas.

## Testes

`test_leitor_obs.py` usa recortes reais (`test_leitor_obs_icones.png`, `test_leitor_obs_barra.png`). Conferido também
com 3 gravações (3.100 fotos, knight e sorcerer, com beam) e ao vivo numa caça em 15/12/2026.
