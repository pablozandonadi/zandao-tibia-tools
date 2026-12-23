// Menu de cima, submenu, gaveta, busca das Configurações e rodapé, no index.html de verdade (só com layout.js, novidades.js e a API trocada).
// Uso: CHROME_PATH=<chrome.exe> NODE_PATH=<node_modules com playwright> node test_layout_ui.cjs
const { chromium } = require('playwright'), assert = require('node:assert/strict'), fs = require('node:fs'), path = require('node:path');
const WEB = path.resolve(__dirname, 'web');
const STUBS = `
  const $ = (id) => document.getElementById(id), esc = (s) => String(s ?? ''), chamadas = [];
  let auVivo = false, MEUS = { lista: [{ nome: 'Knight Um', level: 100, vocacao: 'Elite Knight', mundo: 'Rasteibra' }], atual: 'Knight Um' };
  const acharMeu = (n) => MEUS.lista.find((p) => p.nome === n), toast = () => {}, pararTesteVivo = () => { auVivo = false; chamadas.push('parou teste'); };
  for (const f of ['radioLoad','mirrorLoad','vozLoad','crLoad','gsLoad','zbLoad','carregarHistorico','svCarregar','wodAbrirMenu','maPainelCarregar','adminIaCarregar','adminMensagensCarregar','adminComandosCarregar'])
    window[f] = () => chamadas.push(f);
  window.abrirConfiguracoes = (s) => chamadas.push('config:' + s);
  document.querySelectorAll('[data-assistente-tab]').forEach((b) => b.addEventListener('click', () => {
    document.querySelectorAll('[data-assistente-panel]').forEach((p) => { p.hidden = p.dataset.assistentePanel !== b.dataset.assistenteTab; });
  }));
  irPara('zandaobot'); rodapePersonagem();`;
(async () => {
  const browser = await chromium.launch({ headless: true, executablePath: process.env.CHROME_PATH });
  try {
    const page = await browser.newPage({ viewport: { width: 1320, height: 840 } }), erros = [];
    page.on('pageerror', (e) => erros.push(String(e)));
    await page.route('**/*', (r) => {
      const url = new URL(r.request().url()), arq = path.join(WEB, decodeURIComponent(url.pathname));
      if (url.hostname !== 'app.test' || !fs.existsSync(arq)) return r.fulfill({ status: 404, body: '' });
      if (!arq.endsWith('index.html')) return r.fulfill({ path: arq });
      const html = fs.readFileSync(arq, 'utf8').replace(/<script\b[^>]*>[\s\S]*?<\/script>/g, (t) => (/layout\.js|novidades\.js|obs_painel\.js/.test(t) ? t : '')).replace('</body>', `<script>${STUBS}</script></body>`);
      return r.fulfill({ contentType: 'text/html; charset=utf-8', body: html });
    });
    await page.goto('http://app.test/index.html');
    const ve = (s) => page.locator(s).isVisible(), titulo = () => page.locator('.page.shown .titulo').first().innerText();
    const ativo = () => page.locator('.nav-item.active').evaluateAll((l) => l.map((n) => n.querySelector('.txt').textContent));

    // cada item do menu abre exatamente uma página, com algo escrito, e fica marcado sozinho
    const rotas = await page.locator('.nav-item').evaluateAll((l) => l.map((n) => [n.dataset.pagina, n.dataset.secao || '']));
    assert.ok(rotas.length >= 30);
    for (let i = 0; i < rotas.length; i++) {
      await page.locator('.nav-item').nth(i).evaluate((n) => n.click());
      assert.equal(await page.locator('.page.shown').count(), 1, rotas[i].join(':'));
      assert.equal(await page.locator('#page-' + rotas[i][0]).evaluate((p) => p.checkVisibility()), true, rotas[i].join(':'));
      assert.equal((await ativo()).length, 1, rotas[i].join(':'));
      if (rotas[i][0] === 'config') assert.ok(await page.locator('#page-config > .card:visible').count() >= 1, rotas[i].join(':'));
      if (rotas[i][0] === 'voz') assert.deepEqual(await page.locator('[data-assistente-panel]').evaluateAll((l) => l.filter((p) => p.checkVisibility()).map((p) => p.dataset.assistentePanel)), [rotas[i][1]]);
    }

    // menu de cima: abre o grupo, lembra onde a pessoa estava e some com o submenu quando só há um item
    await page.reload();
    await page.click('[data-menu=personagem]'); assert.equal(await titulo(), 'Meus personagens'); assert.equal(await ve('.zt-lado'), true);
    await page.click('[data-pagina=voz][data-secao=bosses]'); assert.equal(await titulo(), 'Boss Cooldowns');
    await page.click('[data-menu=inicio]'); assert.equal(await ve('.zt-lado'), false);
    await page.click('[data-menu=personagem]'); assert.equal(await titulo(), 'Boss Cooldowns');

    // uma tabela larga rola dentro da página: não estica o menu nem corta os botões de cima
    await page.evaluate(() => { irPara('hunt'); document.getElementById('page-hunt').insertAdjacentHTML('beforeend', '<div id="larga" style="width:3000px;height:9px"></div>'); });
    assert.ok(await page.evaluate(() => document.querySelector('.zt-topo').getBoundingClientRect().right <= innerWidth && document.querySelector('.zt-topo [data-menu=config]').getBoundingClientRect().right <= innerWidth));
    await page.evaluate(() => document.getElementById('larga').remove());

    // menus de quem tem acesso nascem escondidos, e os recém-liberados aparecem
    await page.click('[data-menu=guild]'); assert.equal(await ve('#mensagens-menu'), false);
    await page.evaluate(() => { document.getElementById('mensagens-menu').hidden = false; }); assert.equal(await ve('#mensagens-menu'), true);

    // sair dos Timers de áudio para o teste de som
    await page.evaluate(() => { irPara('audio'); auVivo = true; }); await page.click('[data-menu=hunt]');
    assert.ok(await page.evaluate(() => chamadas.includes('parou teste')));

    // busca das Configurações: acha pelo que está escrito dentro de cada parte, sem acento
    await page.click('.zt-topo [data-menu=config]'); assert.equal(await titulo(), 'Janela e aparência'); assert.equal(await ve('#admin-menu'), false);
    const achados = () => page.locator('[data-grupo=config] .nav-item:visible').evaluateAll((l) => l.map((n) => n.querySelector('.txt').textContent));
    await page.fill('#cfg-busca', 'transparencia'); assert.ok((await achados()).includes('Janela e aparência')); assert.ok(!(await achados()).includes('Comunidade'));
    await page.fill('#cfg-busca', 'pix'); await page.press('#cfg-busca', 'Enter'); assert.equal(await ve('#page-apoiar'), true);
    await page.fill('#cfg-busca', 'zzzz'); assert.equal(await ve('#cfg-busca-nada'), true); await page.fill('#cfg-busca', '');

    // rodapé e "onde foi parar"
    assert.match(await page.locator('.rp-pers').innerText(), /Knight Um\s*Level 100 · Elite Knight · Rasteibra/);
    await page.click('.rp-pers'); assert.equal(await titulo(), 'Meus personagens');
    await page.click('#cafe-apoio'); assert.equal(await ve('#apoio-pix'), true);
    // as duas linhas mais novas de novidades.js: a próxima original (em teste na Beta) e a última publicada
    const [nova, base] = [...fs.readFileSync(path.join(__dirname, 'web', 'novidades.js'), 'utf8').matchAll(/versao: '([\d.]+)'/g)].map((m) => m[1]);
    const linha = (v, selo) => new RegExp('^v' + v.replaceAll('.', '\\.') + '.*' + selo, 's');
    for (const [v, nome, selo] of [[base + '-beta.1.1', `Tibia Tudo Beta · v${base}-beta.1.1`, linha(nova, 'em teste nesta Beta')], [base, 'Tibia Tudo (versão original) · v' + base, linha(base, 'instalada')], [nova, 'Tibia Tudo (versão original) · v' + nova, linha(nova, 'instalada')]]) {
      await page.evaluate((t) => { document.getElementById('versao-app').textContent = 'v' + t; }, v); await page.click('#t-ajuda');
      assert.equal(await page.locator('#nov-instalado').innerText(), nome); assert.match(await page.locator('#nov-lista .atual').innerText(), selo); assert.equal(await page.locator('#nov-lista .atual').count(), 1);
      await page.click('#onde-fechar');
    }
    await page.click('#t-ajuda'); await page.click('.nov-onde summary'); assert.ok(await page.locator('#onde-lista tr').count() >= 30);
    await page.click('#onde-lista [data-ir="config:live"]'); assert.equal(await page.locator('#onde-dialog').evaluate((d) => d.open), false);

    // Live no OBS: só o administrador vê o cartão, o nome no menu e o atalho dentro do Mirror
    const live = async () => { await page.evaluate(() => irPara('config', 'live')); return [await titulo(), await ve('#cfg-twitch-live'), await ve('#obs-live')]; };
    const noMirror = async () => { await page.evaluate(() => irPara('mirror')); return ve('#page-mirror [data-ir="config:live"]'); };
    const falaObs = () => page.evaluate(() => { document.getElementById('t-ajuda').click(); const t = document.getElementById('onde-dialog').textContent; document.getElementById('onde-fechar').click(); return /OBS/.test(t) || /OBS/.test(document.querySelector('.nav-item[data-secao=live]').outerHTML); });
    const comPonte = (estado) => page.evaluate(async (e) => { window.pywebview = { api: { obs_estado: async () => e } }; await obsLiveCarregar(); }, estado);
    const comum = ['Live na Twitch', true, false], dono = ['Live (Twitch e OBS)', true, true];
    assert.deepEqual(await live(), comum); assert.equal(await noMirror(), false);
    await comPonte({ liberado: false }); assert.deepEqual(await live(), comum); assert.equal(await noMirror(), false); assert.equal(await falaObs(), false, 'nada de OBS nas novidades nem no menu');
    await page.evaluate(() => irPara('config')); await page.fill('#cfg-busca', 'obs'); assert.ok(!(await achados()).includes('Live na Twitch')); await page.fill('#cfg-busca', '');
    await comPonte({ liberado: true, ligado: false, endereco: '', tibia: null, obs: null, status: '' });
    assert.deepEqual(await live(), dono); assert.match(await page.locator('#obs-live').innerText(), /Ligar a Live no OBS/); assert.equal(await noMirror(), true);

    // janela estreita / modo gadget: gaveta com tudo, e nada passa da largura
    for (const width of [300, 340, 700, 801, 960, 1320]) {
      await page.setViewportSize({ width, height: 640 });
      const estreito = width <= 800;
      assert.equal(await ve('#abrir-gaveta'), estreito, 'gaveta em ' + width); assert.equal(await ve('.zt-menu'), !estreito, 'menu em ' + width);
      assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth || ['.zt-topo', '.zt-rodape'].some((s) => { const e = document.querySelector(s); return e.scrollWidth > e.clientWidth; })), false, 'cabe em ' + width);
    }
    await page.setViewportSize({ width: 340, height: 640 });
    // sem personagem o texto do rodapé é mais comprido: quem encolhe é ele, não a versão e a xícara
    await page.evaluate(() => { document.getElementById('rp-nome').textContent = 'Cadastrar personagem'; document.getElementById('dia-ss').textContent = '5h23'; for (const id of ['boost-boss', 'boost-criatura']) document.getElementById(id).innerHTML = '<img alt="">'; });
    assert.ok(await page.evaluate(() => document.getElementById('cafe-apoio').getBoundingClientRect().right <= innerWidth));
    assert.equal(await ve('.zt-lado'), false); await page.click('#abrir-gaveta');
    assert.equal(await page.locator('.nav-item:visible').count(), rotas.length - 1, 'a gaveta lista tudo (menos o Admin escondido)');
    await page.keyboard.press('Escape'); assert.equal(await ve('.zt-lado'), false);
    await page.click('#abrir-gaveta'); await page.click('.nav-item[data-pagina=emb]');
    assert.equal(await ve('.zt-lado'), false); assert.equal(await ve('#page-emb'), true);
    assert.equal(await page.locator('#abrir-gaveta').innerText().then((t) => t.replace(/\s+/g, ' ')), 'Economia Embuimentos');
    assert.deepEqual(erros, []);
    console.log('layout: ok');
  } finally { await browser.close(); }
})().catch((e) => { console.error(e); process.exitCode = 1; });
