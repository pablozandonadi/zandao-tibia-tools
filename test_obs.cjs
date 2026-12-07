// Live no OBS: contas de recorte/alinhamento e a montagem da cena dos Mirrors num OBS de mentira. Rodar: node test_obs.cjs
const assert = require('assert');
const crypto = require('crypto');
const O = require('./web/obs.js');

const sha = async (s) => crypto.createHash('sha256').update(s).digest('base64');

// OBS de mentira: só o que a página usa do obs-websocket 5
function obsFalso() {
  let proximo = 100;
  const inputs = [{ inputName: 'tibia', inputKind: 'game_capture', settings: { window: 'Tibia - Zandao:Qt6103QWindowIcon:client.exe' } },
    { inputName: 'DOta 2', inputKind: 'game_capture', settings: { window: 'Dota 2:SDL_app:dota2.exe' } },
    { inputName: 'Tibia Tudo', inputKind: 'browser_source', settings: { url: 'http://127.0.0.1:42011/obs#senha=abc' } }];
  const transf = () => ({ positionX: 0, positionY: 0, alignment: 5, rotation: 0, scaleX: 1, scaleY: 1, cropLeft: 0, cropTop: 0, cropRight: 0, cropBottom: 0,
    sourceWidth: 2560, sourceHeight: 1369, width: 2560, height: 1369 });
  const cenas = { JOGOTIBIA: [{ sceneItemId: 1, sourceName: 'tibia', enabled: true, t: transf() }, { sceneItemId: 2, sourceName: 'Tibia Tudo', enabled: true, t: transf() }] };
  const lista = (c) => cenas[c].map((i, k) => ({ sceneItemId: i.sceneItemId, sourceName: i.sourceName, sceneItemIndex: k, sceneItemEnabled: i.enabled }));
  const item = (c, id) => cenas[c].find((i) => i.sceneItemId === id);
  const pedidos = [];
  const req = async (tipo, d = {}) => {
    pedidos.push(tipo);
    switch (tipo) {
      case 'GetInputList': return { inputs: inputs.filter((i) => i.inputKind === d.inputKind).map((i) => ({ inputName: i.inputName })) };
      case 'GetInputSettings': return { inputSettings: inputs.find((i) => i.inputName === d.inputName).settings };
      case 'GetSceneList': return { currentProgramSceneName: 'JOGOTIBIA', scenes: Object.keys(cenas).map((sceneName) => ({ sceneName })) };
      case 'CreateScene': cenas[d.sceneName] = []; return {};
      case 'GetSceneItemList': return { sceneItems: lista(d.sceneName) };
      case 'CreateSceneItem': cenas[d.sceneName].push({ sceneItemId: ++proximo, sourceName: d.sourceName, enabled: true, t: transf() }); return { sceneItemId: proximo };
      case 'RemoveSceneItem': cenas[d.sceneName] = cenas[d.sceneName].filter((i) => i.sceneItemId !== d.sceneItemId); return {};
      case 'SetSceneItemIndex': { const arr = cenas[d.sceneName], i = arr.findIndex((x) => x.sceneItemId === d.sceneItemId); const [x] = arr.splice(i, 1); arr.splice(d.sceneItemIndex, 0, x); return {}; }
      case 'GetSceneItemTransform': return { sceneItemTransform: item(d.sceneName, d.sceneItemId).t };
      case 'SetSceneItemTransform': Object.assign(item(d.sceneName, d.sceneItemId).t, d.sceneItemTransform); return {};
      case 'SetSceneItemEnabled': item(d.sceneName, d.sceneItemId).enabled = d.sceneItemEnabled; return {};
      case 'GetVideoSettings': return { baseWidth: 2560, baseHeight: 1440 };
      case 'SetInputSettings': Object.assign(inputs.find((i) => i.inputName === d.inputName).settings, d.inputSettings); return {};
      default: throw new Error('pedido não esperado: ' + tipo);
    }
  };
  return { req, cenas, inputs, pedidos };
}

(async () => {
  // 1) login: o exemplo oficial do protocolo do obs-websocket
  assert.strictEqual(await O.autenticacao('supersecretpassword', 'lM1GncleQOaCu9lT1yeUZhFYnqhsLLP1G5lAGo3ixaI=', '+IxH4CnCiqpX1rM9scsNynZzbOe4KhDeYcTNS3PDaeY=', sha),
    '1Ct943GAT+6YQUUX47Ia/ncufilbe6+oD6lY+5kaCu4=');

  // 2) recorte do amuleto do perfil real (32x32 em 2393,133, desenhado 40x40 em 1049,267) na área do jogo 2560x1369
  const tibia = { w: 2560, h: 1369 };
  const amuleto = { id: 'a', origem: { x: 2393, y: 133, w: 32, h: 32 }, x: 1049, y: 267, w: 40, h: 40 };
  const t = O.transformMirror(amuleto, tibia, tibia);
  assert.deepStrictEqual([t.cropLeft, t.cropTop, t.cropRight, t.cropBottom, t.scaleX, t.positionX, t.positionY], [2393, 133, 135, 1204, 1.25, 1049, 267]);
  const meio = O.transformMirror(amuleto, { w: 1280, h: 684.5 }, tibia);   // captura com metade do tamanho: recorte acompanha
  assert.deepStrictEqual([meio.cropLeft, meio.cropTop, meio.scaleX], [1197, 67, 2.5]);

  // 3) alinhamento com a página: sem recorte, e com o recorte/escala da cena do usuário (489/0/490/218, 1.18x1.065)
  const base = { positionX: 0, positionY: 0, alignment: 5, rotation: 0, scaleX: 1, scaleY: 1, cropLeft: 0, cropTop: 0, cropRight: 0, cropBottom: 0, sourceWidth: 2560, sourceHeight: 1369, width: 2560, height: 1369 };
  let a = O.alinhar(base, { w: 2560, h: 1440 }, tibia);
  assert.deepStrictEqual([a.scaleX, a.scaleY, a.cropLeft, a.cropTop, a.cropRight, a.cropBottom], [1, 1, 0, 0, 0, 71]);   // a cena tem 71 px a mais embaixo
  const usuario = { ...base, positionX: -2, positionY: 3, cropLeft: 489, cropRight: 490, cropBottom: 218, scaleX: 1.18, scaleY: 1.065, width: (2560 - 979) * 1.18, height: (1369 - 218) * 1.065 };
  a = O.alinhar(usuario, { w: 2560, h: 1440 }, tibia);
  assert.deepStrictEqual([a.positionX, a.positionY, a.cropLeft, a.cropTop, a.cropRight, a.cropBottom], [-2, 3, 489, 0, 490, 289]);
  assert.ok(Math.abs(a.scaleX - 1.18) < 1e-9 && Math.abs(a.scaleY - 1.065) < 1e-9);
  // o pedaço visível da cena ocupa na tela exatamente o mesmo tamanho que a página
  assert.ok(Math.abs((2560 - a.cropLeft - a.cropRight) * a.scaleX - usuario.width) < 1e-6 && Math.abs((1440 - a.cropTop - a.cropBottom) * a.scaleY - usuario.height) < 1e-6);

  // 4) montagem no OBS: acha a Captura de jogo do Tibia (não a do Dota) e esta página; cria a cena e põe embaixo da página
  const obs = obsFalso(), ctx = {}, endereco = 'http://127.0.0.1:42011/obs';
  const anel = { id: 'b', origem: { x: 2393, y: 205, w: 32, h: 32 }, x: 1358, y: 271, w: 40, h: 40 };
  assert.strictEqual(await O.sincronizar(obs.req, { tibia, mirrors: [amuleto, anel] }, ctx, endereco), 2);
  assert.deepStrictEqual([ctx.fonte, ctx.pagina.cena, ctx.pagina.id, ctx.pagina.input], ['tibia', 'JOGOTIBIA', 2, 'Tibia Tudo']);
  const pagina = obs.inputs.find((i) => i.inputName === 'Tibia Tudo').settings;
  assert.deepStrictEqual([pagina.width, pagina.height], [2560, 1369]);   // a Fonte de navegador fica do tamanho da área do jogo, sozinha
  const n = obs.pedidos.length;
  await O.sincronizar(obs.req, { tibia, mirrors: [amuleto, anel] }, ctx, endereco);
  assert.ok(!obs.pedidos.slice(n).includes('SetInputSettings'));   // já está do tamanho certo: não mexe de novo
  assert.deepStrictEqual(obs.cenas.JOGOTIBIA.map((i) => i.sourceName), ['tibia', O.CENA, 'Tibia Tudo']);   // a cena dos Mirrors logo abaixo da página
  const aninhada = obs.cenas.JOGOTIBIA[1];
  assert.strictEqual(aninhada.enabled, true);
  assert.strictEqual(aninhada.t.cropBottom, 71);
  assert.deepStrictEqual(obs.cenas[O.CENA].map((i) => [i.sourceName, i.t.cropLeft, i.t.cropTop, i.t.positionX]), [['tibia', 2393, 133, 1049], ['tibia', 2393, 205, 1358]]);

  // 5) Tibia sem foco: a cena some (como na tela) sem desmontar; volta com 1 Mirror: remonta só com ele
  await O.sincronizar(obs.req, { tibia, mirrors: [] }, ctx, endereco);
  assert.strictEqual(aninhada.enabled, false);
  assert.strictEqual(obs.cenas[O.CENA].length, 2);
  await O.sincronizar(obs.req, { tibia, mirrors: [anel] }, ctx, endereco);
  assert.strictEqual(aninhada.enabled, true);
  assert.deepStrictEqual(obs.cenas[O.CENA].map((i) => i.t.cropTop), [205]);
  assert.strictEqual(obs.cenas.JOGOTIBIA.filter((i) => i.sourceName === O.CENA).length, 1);   // não duplica a cena na página

  // 6) sem Captura de jogo do Tibia: erro claro, nada criado
  const vazio = obsFalso();
  vazio.inputs.splice(0, 1);
  await assert.rejects(O.sincronizar(vazio.req, { tibia, mirrors: [amuleto] }, {}, endereco), /Captura de jogo do Tibia/);
  assert.ok(!(O.CENA in vazio.cenas));

  // 7) conexão: Hello com senha -> Identify autenticado -> pedido respondido; senha errada (4009) avisa
  class WSFalso {
    constructor(url) { this.url = url; this.enviados = []; WSFalso.ultimo = this; }
    send(t) { this.enviados.push(JSON.parse(t)); }
  }
  let pronto = null, fechou = null;
  const ws = O.conectarObs('ws://127.0.0.1:4455', 'supersecretpassword', (r) => { pronto = r; }, (m) => { fechou = m; }, WSFalso, sha);
  await ws.onmessage({ data: JSON.stringify({ op: 0, d: { authentication: { salt: 'lM1GncleQOaCu9lT1yeUZhFYnqhsLLP1G5lAGo3ixaI=', challenge: '+IxH4CnCiqpX1rM9scsNynZzbOe4KhDeYcTNS3PDaeY=' } } }) });
  assert.deepStrictEqual(ws.enviados[0], { op: 1, d: { rpcVersion: 1, eventSubscriptions: 0, authentication: '1Ct943GAT+6YQUUX47Ia/ncufilbe6+oD6lY+5kaCu4=' } });
  await ws.onmessage({ data: JSON.stringify({ op: 2, d: {} }) });
  const resposta = pronto('GetVideoSettings', {});
  const pedido = ws.enviados[1];
  assert.strictEqual(pedido.op, 6);
  await ws.onmessage({ data: JSON.stringify({ op: 7, d: { requestId: pedido.d.requestId, requestType: 'GetVideoSettings', requestStatus: { result: true }, responseData: { baseWidth: 2560 } } }) });
  assert.strictEqual((await resposta).baseWidth, 2560);
  ws.onclose({ code: 4009 });
  assert.match(fechou, /Senha do WebSocket do OBS errada/);

  console.log('OK obs');
})().catch((e) => { console.error(e); process.exit(1); });
