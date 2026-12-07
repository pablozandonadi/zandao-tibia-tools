/* Live no OBS: a página que o OBS mostra (Fonte de navegador), servida pelo app em 127.0.0.1 (obs_live.py).
   Desenha as camadas do app (barras dos timers, avisos, brilho e nome dos Mirrors) por cima da Captura de jogo e,
   pelo WebSocket do OBS, monta a cena "Tibia Tudo · Mirrors" com cópias recortadas da Captura de jogo no lugar de cada
   Mirror: o item é pixel do Tibia, protegido contra captura, e só a Captura de jogo do OBS consegue mostrá-lo.
   A senha do WebSocket o app lê da configuração do próprio OBS (/obs/conexao). Sem ela (ex.: OBS portátil), vale a senha
   depois do # no endereço: o que vem depois do # nunca é enviado a servidor nenhum. */
(function (raiz) {
  'use strict';
  const CENA = 'Tibia Tudo · Mirrors';

  // login do obs-websocket 5: base64(sha256(base64(sha256(senha + salt)) + challenge))
  async function autenticacao(senha, salt, challenge, sha256b64) {
    return sha256b64((await sha256b64(senha + salt)) + challenge);
  }

  // um recorte dentro da cena dos Mirrors (1 px da cena = 1 px da área do jogo): o pedaço do jogo, onde e de que tamanho
  function transformMirror(m, fonte, tibia) {
    const kx = fonte.w / tibia.w, ky = fonte.h / tibia.h, o = m.origem;
    const esq = Math.round(o.x * kx), topo = Math.round(o.y * ky), larg = Math.max(1, Math.round(o.w * kx)), alt = Math.max(1, Math.round(o.h * ky));
    return { positionX: m.x, positionY: m.y, alignment: 5, rotation: 0, boundsType: 'OBS_BOUNDS_NONE', scaleX: m.w / larg, scaleY: m.h / alt,
      cropLeft: esq, cropTop: topo, cropRight: Math.max(0, fonte.w - esq - larg), cropBottom: Math.max(0, fonte.h - topo - alt) };
  }

  // a cena dos Mirrors fica embaixo da página com a mesma posição, a mesma escala e o mesmo pedaço visível.
  // p: transform da página no OBS; cena: tamanho de uma cena (canvas); tibia: área do jogo.
  // shortcut: com "limites" (bounds) que não deixam a página preencher a caixa, a cena pode deslocar; usar sem limites, como a Captura de jogo.
  function alinhar(p, cena, tibia) {
    const visW = p.sourceWidth - p.cropLeft - p.cropRight, visH = p.sourceHeight - p.cropTop - p.cropBottom;
    const ex = visW > 0 ? p.width / visW : p.scaleX, ey = visH > 0 ? p.height / visH : p.scaleY;   // a escala que vale na tela
    const px = p.sourceWidth / tibia.w, py = p.sourceHeight / tibia.h;   // px da página por px do jogo
    const esq = p.cropLeft / px, topo = p.cropTop / py;
    return { positionX: p.positionX, positionY: p.positionY, alignment: p.alignment, rotation: p.rotation, boundsType: 'OBS_BOUNDS_NONE',
      scaleX: ex * px, scaleY: ey * py, cropLeft: Math.round(esq), cropTop: Math.round(topo),
      cropRight: Math.max(0, Math.round(cena.w - esq - visW / px)), cropBottom: Math.max(0, Math.round(cena.h - topo - visH / py)) };
  }

  async function acharFonteTibia(req, nome) {
    if (nome) return nome;
    const { inputs } = await req('GetInputList', { inputKind: 'game_capture' });
    for (const i of inputs) {
      const { inputSettings } = await req('GetInputSettings', { inputName: i.inputName });
      if (/client\.exe/i.test(String(inputSettings.window || ''))) return i.inputName;
    }
    return null;
  }

  // esta página dentro do OBS: a Fonte de navegador com o mesmo endereço (sem o #), de preferência na cena no ar
  async function acharPagina(req, endereco) {
    const sem = (u) => String(u || '').split('#')[0].replace(/\/$/, '');
    const minhas = new Map();   // nome da Fonte de navegador -> configurações dela
    for (const i of (await req('GetInputList', { inputKind: 'browser_source' })).inputs) {
      const { inputSettings } = await req('GetInputSettings', { inputName: i.inputName });
      if (sem(inputSettings.url) === sem(endereco)) minhas.set(i.inputName, inputSettings);
    }
    if (!minhas.size) return null;
    const { scenes, currentProgramSceneName } = await req('GetSceneList');
    const ordem = scenes.map((s) => s.sceneName).sort((a, b) => (b === currentProgramSceneName) - (a === currentProgramSceneName));
    for (const cena of ordem) {
      const item = (await req('GetSceneItemList', { sceneName: cena })).sceneItems.find((i) => minhas.has(i.sourceName));
      if (item) return { cena, id: item.sceneItemId, input: item.sourceName, largura: minhas.get(item.sourceName).width, altura: minhas.get(item.sourceName).height };
    }
    return null;
  }

  // monta/atualiza no OBS a cena dos Mirrors. req(tipo, dados) -> Promise(resposta). ctx guarda o que já foi achado.
  async function sincronizar(req, est, ctx, endereco) {
    ctx.fonte = ctx.fonte || await acharFonteTibia(req, ctx.nomeFonte);
    if (!ctx.fonte) throw new Error('Não achei a Captura de jogo do Tibia no OBS.');
    ctx.pagina = ctx.pagina || await acharPagina(req, endereco);
    if (!ctx.pagina) throw new Error('Não achei esta página (Fonte de navegador) nas cenas do OBS.');
    const sceneName = ctx.pagina.cena;
    if (ctx.pagina.largura !== est.tibia.w || ctx.pagina.altura !== est.tibia.h) {   // a Fonte de navegador do tamanho da área do jogo, sozinha
      await req('SetInputSettings', { inputName: ctx.pagina.input, inputSettings: { width: est.tibia.w, height: est.tibia.h } });
      Object.assign(ctx.pagina, { largura: est.tibia.w, altura: est.tibia.h });
    }
    if (!(await req('GetSceneList')).scenes.some((s) => s.sceneName === CENA)) await req('CreateScene', { sceneName: CENA });
    const itens = (await req('GetSceneItemList', { sceneName })).sceneItems;
    const pag = itens.find((i) => i.sceneItemId === ctx.pagina.id);
    if (!pag) { ctx.pagina = null; throw new Error('A página saiu da cena; procurando de novo.'); }
    let aninhada = itens.find((i) => i.sourceName === CENA);
    if (!aninhada) aninhada = { sceneItemId: (await req('CreateSceneItem', { sceneName, sourceName: CENA })).sceneItemId, sceneItemIndex: Infinity };
    if (aninhada.sceneItemIndex > pag.sceneItemIndex)   // logo abaixo da página: o brilho do app fica por cima do item
      await req('SetSceneItemIndex', { sceneName, sceneItemId: aninhada.sceneItemId, sceneItemIndex: pag.sceneItemIndex });
    const { sceneItemTransform: tp } = await req('GetSceneItemTransform', { sceneName, sceneItemId: ctx.pagina.id });
    const video = await req('GetVideoSettings');
    await req('SetSceneItemTransform', { sceneName, sceneItemId: aninhada.sceneItemId, sceneItemTransform: alinhar(tp, { w: video.baseWidth, h: video.baseHeight }, est.tibia) });
    await req('SetSceneItemEnabled', { sceneName, sceneItemId: aninhada.sceneItemId, sceneItemEnabled: est.mirrors.length > 0 });
    if (!est.mirrors.length) return 0;   // Tibia sem foco: some como na tela, sem desmontar
    let dentro = (await req('GetSceneItemList', { sceneName: CENA })).sceneItems;
    if (dentro.length !== est.mirrors.length || dentro.some((i) => i.sourceName !== ctx.fonte)) {
      for (const i of dentro) await req('RemoveSceneItem', { sceneName: CENA, sceneItemId: i.sceneItemId });
      dentro = [];
      for (let k = 0; k < est.mirrors.length; k++) dentro.push({ sceneItemId: (await req('CreateSceneItem', { sceneName: CENA, sourceName: ctx.fonte })).sceneItemId });
    }
    const { sceneItemTransform: tf } = await req('GetSceneItemTransform', { sceneName: CENA, sceneItemId: dentro[0].sceneItemId });
    const fonte = tf.sourceWidth > 0 && tf.sourceHeight > 0 ? { w: tf.sourceWidth, h: tf.sourceHeight } : est.tibia;   // captura ainda sem imagem: usa a área do jogo
    for (let k = 0; k < est.mirrors.length; k++)
      await req('SetSceneItemTransform', { sceneName: CENA, sceneItemId: dentro[k].sceneItemId, sceneItemTransform: transformMirror(est.mirrors[k], fonte, est.tibia) });
    return est.mirrors.length;
  }

  // conexão com o obs-websocket 5 (op 0 Hello, 1 Identify, 2 Identified, 6 Request, 7 RequestResponse)
  function conectarObs(endereco, senha, aoPronto, aoFechar, WS, sha256b64) {
    const ws = new WS(endereco), pendentes = new Map();
    let seq = 0;
    const req = (requestType, requestData) => new Promise((ok, falha) => {
      const requestId = String(++seq);
      pendentes.set(requestId, { ok, falha });
      ws.send(JSON.stringify({ op: 6, d: { requestType, requestId, requestData } }));
    });
    ws.onmessage = async (e) => {
      const m = JSON.parse(e.data);
      if (m.op === 0) {
        const d = { rpcVersion: 1, eventSubscriptions: 0 };
        if (m.d.authentication) d.authentication = await autenticacao(senha, m.d.authentication.salt, m.d.authentication.challenge, sha256b64);
        ws.send(JSON.stringify({ op: 1, d }));
      } else if (m.op === 2) aoPronto(req);
      else if (m.op === 7) {
        const p = pendentes.get(m.d.requestId);
        if (!p) return;
        pendentes.delete(m.d.requestId);
        if (m.d.requestStatus.result) p.ok(m.d.responseData || {}); else p.falha(new Error(m.d.requestStatus.comment || 'O OBS recusou ' + m.d.requestType));
      }
    };
    ws.onclose = (e) => {
      for (const p of pendentes.values()) p.falha(new Error('Conexão com o OBS fechada.'));
      pendentes.clear();
      aoFechar(e.code === 4009 ? 'Senha do WebSocket do OBS errada: copie o endereço de novo no Tibia Tudo.' : 'Sem conexão com o WebSocket do OBS: ligue em Ferramentas › Configurações do servidor WebSocket.', e.code);
    };
    return ws;
  }

  if (typeof module !== 'undefined' && module.exports) module.exports = { CENA, autenticacao, transformMirror, alinhar, acharFonteTibia, acharPagina, sincronizar, conectarObs };
  if (!raiz.document) return;

  // ---------------- a página ----------------
  const opcoes = new URLSearchParams(location.hash.slice(1));
  const senhaUrl = opcoes.get('senha') || '', portaUrl = /^\d{2,5}$/.test(opcoes.get('porta') || '') ? opcoes.get('porta') : '4455';
  const endereco = location.href.split('#')[0];
  if (location.hash) history.replaceState(null, '', location.pathname);   // a senha não fica à vista em mais nada da página
  const palco = document.getElementById('palco'), imagens = new Map();
  let est = { tibia: null, camadas: [], mirrors: [] }, req = null, ctx = { nomeFonte: opcoes.get('fonte') || '' }, ocupado = false, assinatura = '', ultimaSinc = 0;
  let status = 'Conectando ao OBS…';

  async function sha256b64(texto) {
    const h = new Uint8Array(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(texto)));
    return btoa(String.fromCharCode(...h));
  }
  function desenhar() {
    const t = est.tibia;
    palco.hidden = !t;
    if (!t) return;
    palco.style.width = t.w + 'px'; palco.style.height = t.h + 'px';
    palco.style.transform = `scale(${innerWidth / t.w}, ${innerHeight / t.h})`;   // ocupa a Fonte de navegador inteira
    const vivas = new Set();
    for (const c of est.camadas) {
      vivas.add(c.id);
      let img = imagens.get(c.id);
      if (!img) { img = document.createElement('img'); img.alt = ''; palco.append(img); imagens.set(c.id, img); }
      if (img.dataset.v !== String(c.v)) { img.src = `/obs/camada/${c.id}.png?v=${c.v}`; img.dataset.v = c.v; }
      Object.assign(img.style, { left: c.x + 'px', top: c.y + 'px', width: c.w + 'px', height: c.h + 'px', opacity: c.alfa / 255 });
    }
    for (const [id, img] of imagens) if (!vivas.has(id)) { img.remove(); imagens.delete(id); }
  }
  async function sincronizarObs() {
    if (!req || ocupado || !est.tibia) return;
    const agora = Date.now(), nova = JSON.stringify([est.tibia, est.mirrors]);
    if (nova === assinatura && agora - ultimaSinc < 3000) return;   // a cada mudança e, de 3 em 3 s, realinha (a página pode ter sido movida)
    ocupado = true;
    try {
      const n = await sincronizar(req, est, ctx, endereco);
      assinatura = nova; ultimaSinc = agora;
      status = `OBS conectado: ${n} Mirror${n === 1 ? '' : 's'} na cena "${CENA}".`;
    } catch (e) { status = e.message; ultimaSinc = agora; assinatura = ''; }
    finally { ocupado = false; }
  }
  async function ligarObs() {   // a cada tentativa o app relê a senha e a porta que o OBS guardou: trocou a senha no OBS, a página acompanha
    let c;
    try { const r = await fetch('/obs/conexao', { cache: 'no-store', headers: { 'X-Tibia-Tudo': '1' } }); if (r.ok) c = await r.json(); } catch (e) {}
    if (c === undefined) return setTimeout(ligarObs, 5000);   // app fechado: espera ele voltar
    if (c && !c.ativo) { status = 'O WebSocket está desligado no OBS: Ferramentas › Configurações do servidor WebSocket › Ativar.'; return setTimeout(ligarObs, 5000); }
    conectarObs(`ws://127.0.0.1:${c ? c.porta : portaUrl}`, c ? c.senha : senhaUrl, (r) => { req = r; ctx = { nomeFonte: ctx.nomeFonte }; assinatura = ''; },
      (motivo, codigo) => {
        req = null;
        status = codigo === 4009 && c ? 'O OBS recusou a senha que ele mesmo guardou: no OBS, abra Ferramentas › Configurações do servidor WebSocket e clique em OK.' : motivo;
        setTimeout(ligarObs, 5000);
      }, WebSocket, sha256b64);
  }
  async function ciclo() {
    try { est = await (await fetch('/obs/estado', { cache: 'no-store' })).json(); }
    catch (e) { est = { tibia: null, camadas: [], mirrors: [] }; }   // app fechado: a página fica transparente e tenta de novo
    desenhar();
    await sincronizarObs();
    setTimeout(ciclo, 150);
  }
  setInterval(() => {   // o painel do app mostra este status (a página não escreve nada na live)
    fetch('/obs/status', { method: 'POST', headers: { 'X-Tibia-Tudo': '1', 'Content-Type': 'application/json' }, body: JSON.stringify({ texto: status }) }).catch(() => {});
  }, 3000);
  ligarObs();
  ciclo();
})(typeof window !== 'undefined' ? window : globalThis);
