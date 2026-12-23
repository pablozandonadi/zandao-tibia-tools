# Live no OBS (Configurações › Live)

Mostra na live o que o app desenha por cima do Tibia: barras dos timers (UE, utamo…), avisos de texto, brilho e nome dos Mirrors, e o item de cada Mirror.

## Só para o administrador

Mesma trava do "Ler do OBS" dos Timers (`web_api._obs_liberado`, código de administrador ativado nesta instalação). Sem ela, `obs_estado` responde só `{"liberado": false}`, `obs_ligar` recusa, a preferência `obs_live` não religa ao abrir (`obs_ao_abrir`) e a tela não cita o OBS: o que é `so-obs` só aparece com `.app.com-obs` (`web/obs_painel.js`). A Beta e a original têm liberações separadas.

## Como funciona

- **Por que não capturar a tela:** o cliente do Tibia usa `WDA_MONITOR` (afinidade de exibição). Captura de monitor ou de janela mostra o jogo preto, e o item dentro do Mirror também (é uma miniatura DWM do Tibia). Só a **Captura de jogo** do OBS mostra o Tibia. Não contornar essa proteção.
- **Camadas do app:** tudo o que o app desenha passa por `layered_image.mostrar`, que agora guarda a última imagem de cada janela em `layered_image.ULTIMAS` (a versão só muda quando a imagem muda; o alfa do piscar não).
- **Servidor local (`obs_live.py`):** só em `127.0.0.1`, porta `versao.porta_obs` (42011 estável, 42012 Beta). `GET /obs` (página), `/obs.js`, `/obs/estado` (camadas e Mirrors relativos à área do jogo, `overlay.cliente_do_tibia`), `/obs/camada/<hwnd>.png`. `GET /obs/conexao` (senha e porta do WebSocket, lidas de `%APPDATA%\obs-studio\plugin_config\obs-websocket\config.json` por `conexao_obs`) e `POST /obs/status` só com o cabeçalho `X-Tibia-Tudo: 1`. Recusa `Host` diferente de `127.0.0.1:<porta>`/`localhost:<porta>` (DNS rebinding). Liga pelo quadro; a preferência `obs_live` religa ao abrir o app.
- **Página (`web/obs.html` + `web/obs.js`), dentro do OBS como Fonte de navegador:** desenha as camadas com fundo transparente e conecta no obs-websocket 5. A cada tentativa pede ao app a senha e a porta que o OBS guardou (trocou a senha no OBS e clicou OK: a página acompanha). Só se o app não achar a configuração do OBS (ex.: OBS portátil) valem `#senha=` e `#porta=` do endereço; `#fonte=` escolhe a Captura de jogo. Conectada:
  - acha a Captura de jogo do Tibia (`game_capture` com `client.exe`) e a própria Fonte de navegador (mesmo endereço sem o `#`);
  - ajusta a largura × altura da Fonte de navegador para a área do jogo;
  - cria a cena **"Tibia Tudo · Mirrors"** com cópias (referências) recortadas da Captura de jogo no lugar de cada Mirror (`mirror_native.VISIVEIS`) e põe essa cena logo abaixo da página, com a mesma posição, escala e recorte (`alinhar`);
  - esconde a cena quando o Tibia perde o foco (como na tela) e realinha a cada 3 s.
- **OBS aberto antes do app:** a Fonte de navegador fica vazia (o app ainda não respondia). Ao abrir o app (e ao Ligar a Live), `avisar_obs` entra no WebSocket do OBS (`_ObsWs`, cliente mínimo sem bibliotecas) e aperta "Atualizar" (`refreshnocache`) só nas Fontes de navegador com o endereço deste app. Depois de uma atualização do app, a fonte já pega a página nova.
- A senha nunca vai para a tela do app (`obs_estado` só diz se o WebSocket está ativo) nem é salva. O `#` nunca vai para servidor nenhum; a página tira o `#` do endereço ao abrir.

## Passos do usuário

1. OBS: Ferramentas › Configurações do servidor WebSocket › Ativar › OK (a senha o app lê sozinho).
2. App: Configurações › Live (Twitch e OBS) › Ligar; Copiar endereço (sem OBS achado, aparece o campo da senha).
3. OBS: + › Navegador, colar o endereço.
4. Copiar transformação da Captura de jogo do Tibia e colar na Fonte de navegador.

## Testes

`test_obs_live.py` (servidor, estado, segurança, leitura da senha do OBS, preferência, portas) e `test_obs.cjs` (login com o exemplo oficial do protocolo, recorte, alinhamento com a cena real do usuário e a montagem num OBS de mentira).

## Limites

- Com "limites" (bounds) na Fonte de navegador que não deixam a página preencher a caixa, a cena dos Mirrors pode deslocar.
- Sem o OBS aberto quando o app abre, nada a fazer: o OBS carrega a página quando abrir.
