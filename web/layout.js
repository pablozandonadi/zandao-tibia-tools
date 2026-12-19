/* Menu de cima, submenu ao lado e rodapé.
   Cada .nav-item do index.html diz a página (data-pagina), a parte dela (data-secao) e onde isso ficava no menu antigo (data-antes). */
const navItens = () => [...document.querySelectorAll('.nav-item')];
const navVisivel = (n) => !n.hidden;
const ultimoDoGrupo = {};

function marcarMenu(pagina, secao) {
  const itens = navItens(), item = itens.find((n) => n.dataset.pagina === pagina && (n.dataset.secao || '') === secao);
  itens.forEach((n) => { n.classList.toggle('active', n === item); n.toggleAttribute('aria-current', n === item); });
  abrirGaveta(false);
  if (!item) return '';
  const grupo = item.closest('[data-grupo]'), nome = item.querySelector('.txt').textContent;
  ultimoDoGrupo[grupo.dataset.grupo] = item;
  document.querySelectorAll('[data-grupo]').forEach((g) => g.classList.toggle('on', g === grupo));
  document.querySelectorAll('[data-menu]').forEach((b) => b.classList.toggle('on', b.dataset.menu === grupo.dataset.grupo));
  const sozinho = [...grupo.querySelectorAll('.nav-item')].filter(navVisivel).length < 2;
  document.querySelector('.app').classList.toggle('sem-lado', sozinho);
  document.getElementById('onde-grupo').textContent = sozinho ? '' : grupo.querySelector('h3').textContent;
  document.getElementById('onde-item').textContent = nome;
  return nome;
}

function irPara(pagina, secao = { config: 'janela', voz: 'overview' }[pagina] || '') {
  const nome = marcarMenu(pagina, secao);
  if (pagina !== 'audio' && auVivo) pararTesteVivo();   // saiu dos Timers de áudio: para o teste
  document.querySelectorAll('.page').forEach((p) => p.classList.toggle('shown', p.id === 'page-' + pagina));
  $('content').scrollTop = 0;
  if (pagina === 'radio') radioLoad();
  if (pagina === 'mirror') mirrorLoad();
  if (pagina === 'voz') {
    document.querySelector('#page-voz .titulo').textContent = secao === 'overview' ? 'Assistente Tibiano' : nome;
    document.querySelector(`[data-assistente-tab="${secao}"]`).click();
    vozLoad();
  }
  if (pagina === 'criaturas') crLoad();
  if (pagina === 'guildstats') gsLoad();
  if (pagina === 'zandaobot') zbLoad();
  if (pagina === 'hist') carregarHistorico();
  if (pagina === 'servicos' && window.svCarregar) svCarregar();
  if (pagina === 'config') {
    document.querySelector('#page-config .titulo').textContent = nome;
    document.querySelectorAll('#page-config [data-secao]').forEach((c) => { c.hidden = c.dataset.secao !== secao; });
    abrirConfiguracoes(secao);
  }
  if (pagina === 'wod') wodAbrirMenu();
  if (pagina === 'mensagens' && window.maPainelCarregar) maPainelCarregar();
  if (pagina === 'admin' && window.adminIaCarregar) adminIaCarregar();
  if (pagina === 'admin' && window.adminMensagensCarregar) adminMensagensCarregar();
  if (pagina === 'admin' && window.adminComandosCarregar) adminComandosCarregar();
}

// janela estreita e modo gadget: o botão ☰ abre a lista com tudo
function abrirGaveta(aberta) {
  document.querySelector('.app').classList.toggle('gaveta', aberta);
  document.getElementById('abrir-gaveta').setAttribute('aria-expanded', String(aberta));
}

function rodapePersonagem() {
  const p = acharMeu(MEUS.atual);
  $('rp-nome').textContent = MEUS.atual || 'Cadastrar personagem';
  $('rp-info').textContent = p ? `Level ${p.level} · ${p.vocacao || '?'} · ${p.mundo || '?'}` : '';
}

(() => {
  const el = (id) => document.getElementById(id);
  const ir = (alvo) => irPara(...alvo.split(':'));
  document.addEventListener('click', (e) => {
    const n = e.target.closest('.nav-item, [data-menu], [data-ir]');
    if (!n) { if (e.target.closest('#content')) abrirGaveta(false); return; }
    if (n.dataset.ir) { el('onde-dialog').close(); ir(n.dataset.ir); return; }
    const item = n.dataset.menu ? ultimoDoGrupo[n.dataset.menu] || [...document.querySelectorAll(`[data-grupo="${n.dataset.menu}"] .nav-item`)].find(navVisivel) : n;
    irPara(item.dataset.pagina, item.dataset.secao);
  });
  el('abrir-gaveta').addEventListener('click', () => abrirGaveta(!document.querySelector('.app').classList.contains('gaveta')));
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape') abrirGaveta(false); });

  // atalhos de cima: fazem o mesmo que os botões de Configurações › Janela e aparência
  el('t-topo').addEventListener('click', () => el('j-topo').click());
  el('t-gadget').addEventListener('click', () => el('j-gadget').click());

  // busca das Configurações: procura no nome do item e em tudo o que está escrito dentro dele
  const limpo = (t) => t.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
  const busca = el('cfg-busca'), doConfig = () => [...document.querySelectorAll('[data-grupo="config"] .nav-item')].filter(navVisivel);
  busca.addEventListener('input', () => {
    const q = limpo(busca.value.trim());
    for (const n of doConfig()) {
      const dentro = n.dataset.pagina === 'config' ? document.querySelectorAll(`#page-config [data-secao="${n.dataset.secao}"]`) : [el('page-' + n.dataset.pagina)];
      n.classList.toggle('fora', !limpo([n.textContent, ...[...dentro].map((c) => c.textContent)].join(' ')).includes(q));
    }
    el('cfg-busca-nada').hidden = doConfig().some((n) => !n.classList.contains('fora'));
  });
  busca.addEventListener('keydown', (e) => { if (e.key === 'Enter') doConfig().find((n) => !n.classList.contains('fora'))?.click(); });

  // botão ?: versão instalada, o que mudou em cada uma (novidades.js) e, pelos próprios itens do menu, onde foi parar cada coisa
  el('t-ajuda').addEventListener('click', () => {
    const v = el('versao-app').textContent.replace(/^v/, ''), base = v.split('-')[0], beta = v.includes('-beta.');
    const atual = (beta && NOVIDADES.find((n) => n.versao.localeCompare(base, 'en', { numeric: true }) > 0)) || NOVIDADES.find((n) => n.versao === base);
    el('nov-instalado').textContent = v ? `Tibia Tudo ${beta ? 'Beta' : '(versão original)'} · v${v}` : 'Tibia Tudo';
    el('nov-lista').innerHTML = NOVIDADES.map((n) => `<li class="${n === atual ? 'atual' : ''}"><div><b>v${n.versao}</b><small>${n.data}</small>${n === atual ? `<i>${beta && n.versao !== base ? 'em teste nesta Beta' : 'instalada'}</i>` : ''}</div><p>${esc(n.texto)}</p></li>`).join('');
    const linhas = navItens().filter(navVisivel).map((n) => {
      const g = n.closest('[data-grupo]').querySelector('h3').textContent, nome = n.querySelector('.txt').textContent;
      return `<tr><td>${esc(n.dataset.antes)}</td><td><button class="onde-ir" data-ir="${n.dataset.pagina}:${n.dataset.secao || ''}">${esc(g === nome ? nome : `${g} › ${nome}`)}</button></td></tr>`;
    });
    el('onde-lista').innerHTML = linhas.join('') + '<tr><td>Boss, criatura do dia, Rashid e server save</td><td>Rodapé, sempre à vista</td></tr>';
    el('onde-dialog').showModal();
    try { localStorage.setItem('zt-layout-visto', '1'); } catch (e) { /* só conveniência */ }
    el('t-ajuda').classList.remove('novo');
  });
  el('onde-fechar').addEventListener('click', () => el('onde-dialog').close());
  try { el('t-ajuda').classList.toggle('novo', !localStorage.getItem('zt-layout-visto')); } catch (e) { /* só conveniência */ }

  // rodapé: um clique liga a rádio, mesmo sem ter passado pela página dela
  el('rp-radio').addEventListener('click', async () => { await radioLoad(); if (el('radio-mini-toggle').disabled) irPara('radio'); else el('radio-mini-toggle').click(); });
  el('com-copiar').addEventListener('click', async () => { (await api.copiar(el('com-site').href)) ? toast('Link copiado.') : toast('Não consegui copiar.', true); });
})();
