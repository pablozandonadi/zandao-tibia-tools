/* Serviceiro: quem faz service de hunt organiza clientes, chars, dias, horários, valores e as hunts de cada serviço.
   Os dados ficam em servicos.json (servicos.py); a tela manda o estado inteiro para salvar e recebe de volta já normalizado.
   O cliente vê o serviço pelo código TTS1. (aqui em "Compartilhar", ou no HTML servico_cliente.html sem o app). */
(() => {
  const root = document.getElementById('page-servicos');
  if (!root) return;
  const api = () => window.pywebview && window.pywebview.api;
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const aviso = (msg, erro = false) => (window.toast ? window.toast(msg, erro) : alert(msg));
  const pad = (n) => String(n).padStart(2, '0');
  const iso = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
  const hoje = () => iso(new Date());
  const somaDias = (data, n) => { const d = new Date(data + 'T12:00'); d.setDate(d.getDate() + n); return iso(d); };
  const segunda = (data) => { const d = new Date(data + 'T12:00'); d.setDate(d.getDate() - ((d.getDay() + 6) % 7)); return iso(d); };
  const somaMes = (mes, n) => { const d = new Date(mes + '-15T12:00'); d.setMonth(d.getMonth() + n); return iso(d).slice(0, 7); };
  const fimDoMes = (mes) => { const d = new Date(mes + '-15T12:00'); d.setMonth(d.getMonth() + 1, 0); return iso(d); };
  const MESES = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez'];
  const nomeMes = (mes) => `${MESES[+mes.slice(5, 7) - 1]}/${mes.slice(0, 4)}`;
  const DIAS = ['dom', 'seg', 'ter', 'qua', 'qui', 'sex', 'sáb'];
  const diaSemana = (data) => DIAS[new Date(data + 'T12:00').getDay()];
  const dataBr = (data) => (data ? `${data.slice(8, 10)}/${data.slice(5, 7)}` : '');
  const reais = (n) => (Number(n) || 0).toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' });
  const inteiro = (n) => Math.round(Number(n) || 0).toLocaleString('pt-BR');
  const horas = (h) => { const m = Math.round((Number(h) || 0) * 60); return `${Math.floor(m / 60)}h${m % 60 ? pad(m % 60) : ''}`; };
  const tibia = (n) => { n = Number(n) || 0; const a = Math.abs(n), s = n < 0 ? '-' : '';
    return a >= 1e6 ? s + (a / 1e6).toLocaleString('pt-BR', { maximumFractionDigits: 2 }) + 'kk' : a >= 1e3 ? s + Math.round(a / 1e3) + 'k' : String(n); };
  const novoId = () => Date.now().toString(36) + Math.random().toString(36).slice(2, 8);
  const minutosEntre = (ini, fim) => {
    if (!/^\d\d:\d\d$/.test(ini || '') || !/^\d\d:\d\d$/.test(fim || '')) return null;
    const a = +ini.slice(0, 2) * 60 + +ini.slice(3), b = +fim.slice(0, 2) * 60 + +fim.slice(3);
    return (b - a + 1440) % 1440;   // fim antes do início = passou da meia-noite
  };
  const soma = (lista, k) => lista.reduce((t, x) => t + (Number(x[k]) || 0), 0);
  const VOCACOES = [['', '—'], ['EK', 'Knight (EK)'], ['RP', 'Paladin (RP)'], ['MS', 'Sorcerer (MS)'], ['ED', 'Druid (ED)'], ['EM', 'Monk (EM)']];
  // "Master Sorcerer" (como vem do tibia.com, nas Configurações) -> "MS"
  const vocCodigo = (v) => { v = String(v || '').toLowerCase();
    return v.includes('knight') ? 'EK' : v.includes('paladin') ? 'RP' : v.includes('sorcerer') ? 'MS' : v.includes('druid') ? 'ED' : v.includes('monk') ? 'EM' : ''; };
  const ABAS = [['painel', 'Painel'], ['agenda', 'Agenda'], ['lista', 'Serviços'], ['clientes', 'Clientes'], ['compartilhar', 'Compartilhar'], ['perfil', 'Preço e Pix']];

  let D = null, erroCarga = '', aba = 'painel';
  let mesPainel = hoje().slice(0, 7), semana = segunda(hoje());
  const filtro = { mes: hoje().slice(0, 7), cliente: '', status: '' };
  const comp = { cliente: '', periodo: 'mes', de: '', ate: '', hunts: true, pix: true, codigo: '', ver: '', erro: '' };
  let ultimoCliente = '';

  // ---------- dados ----------
  const cliente = (id) => D.clientes.find((c) => c.id === id);
  const charDe = (s) => { const c = cliente(s.cliente); return (c && c.chars.find((x) => x.id === s.char)) || null; };
  const situacao = (s) => s.status === 'cancelado' ? 'cancelado' : s.status === 'agendado' ? (s.pago ? 'pago' : 'agendado') : s.pago ? 'pago' : 'areceber';
  const SITUACAO = { agendado: ['📅', 'Agendado'], areceber: ['⏳', 'A receber'], pago: ['✓', 'Pago'], cancelado: ['✕', 'Cancelado'] };
  const selo = (s) => { const k = situacao(s); return `<span class="sv-selo sv-${k}">${SITUACAO[k][0]} ${SITUACAO[k][1]}</span>`; };

  function precoDe(c) {
    const p = D.perfil;
    return { tc: (c && c.tc_bloco) || p.tc_bloco, reais: (c && c.reais_bloco) || p.reais_bloco, horas: p.horas_bloco || 3 };
  }
  function sugerido(clienteId, h) {
    const p = precoDe(cliente(clienteId)), f = (Number(h) || 0) / p.horas;
    return { tc: Math.round(p.tc * f), reais: Math.round(p.reais * f * 100) / 100 };
  }

  async function carregar() {
    const a = api();
    if (!a || !a.servicos_carregar) return;
    try {
      const r = await a.servicos_carregar();
      if (r && r.ok) { D = r.dados; erroCarga = ''; } else { D = null; erroCarga = (r && r.erro) || 'Não consegui abrir os serviços.'; }
    } catch (e) { D = null; erroCarga = 'Não consegui abrir os serviços.'; }
    render();
  }
  window.svCarregar = carregar;

  async function salvar(msg) {
    try {
      const r = await api().servicos_salvar(D);
      if (!r || !r.ok) { aviso((r && r.erro) || 'Não consegui salvar.', true); return false; }
      D = r.dados;
    } catch (e) { aviso('Não consegui salvar.', true); return false; }
    render();
    if (msg) aviso(msg);
    return true;
  }

  // ---------- tela ----------
  function render() {
    if (erroCarga) {
      root.innerHTML = `<h1 class="titulo">Serviceiro</h1><div class="card calmo"><b>${esc(erroCarga)}</b>
        <p class="dica">Nada foi apagado. Dá para restaurar um backup em Configurações.</p></div>`;
      return;
    }
    if (!D) { root.innerHTML = '<div class="vazio">Carregando…</div>'; return; }
    const p = D.perfil, hora = sugerido('', 1);
    root.innerHTML = `
      <div class="sv-topo"><div><div class="sv-eyebrow">SERVICEIRO</div><h1 class="titulo">Seus services</h1>
        <p class="dica">Clientes, chars, dias, horários, valores e as hunts de cada service · ${horas(p.horas_bloco)} = ${inteiro(p.tc_bloco)} TC = ${reais(p.reais_bloco)} (1h ≈ ${inteiro(hora.tc)} TC)</p></div>
        <div class="acoes"><button class="btn" data-acao="ir-abrir">📥 Abrir código</button><button class="btn btn-primary" data-acao="novo">＋ Serviço</button></div></div>
      <div class="segmentado sv-abas" role="tablist">${ABAS.map(([k, t]) => `<button role="tab" aria-selected="${aba === k}" data-aba="${k}" class="${aba === k ? 'on' : ''}">${t}</button>`).join('')}</div>
      <div class="sv-corpo">${({ painel, agenda, lista, clientes: listaClientes, compartilhar, perfil })[aba]()}</div>`;
    if (aba === 'painel') ligarGrafico();
    if (aba === 'perfil') { previaPreco(); previaPix(); }
  }

  function comeco() {
    return `<div class="card calmo sv-comeco"><h2 class="sub">Comece por aqui</h2>
      <ol><li>Cadastre o <b>cliente</b> e o <b>char</b> dele.</li><li>Marque o <b>serviço</b>: dia, horário e valor (vem do seu preço: ${horas(D.perfil.horas_bloco)} = ${inteiro(D.perfil.tc_bloco)} TC).</li>
      <li>Depois da hunt, ligue a <b>hunt do Histórico</b> ao serviço e marque <b>feito</b> / <b>pago</b>.</li><li>Em <b>Compartilhar</b>, gere o código ou o HTML para o cliente acompanhar.</li></ol>
      <div class="acoes"><button class="btn btn-primary" data-acao="novo-cliente">＋ Cliente</button><button class="btn" data-aba="perfil">Ajustar preço e Pix</button></div></div>`;
  }

  // ----- Painel -----
  function painel() {
    if (!D.clientes.length) return comeco();
    const doMes = D.servicos.filter((s) => s.data.startsWith(mesPainel) && s.status !== 'cancelado');
    const feitos = doMes.filter((s) => s.status === 'feito');
    const pagos = doMes.filter((s) => s.pago);
    const agendados = doMes.filter((s) => s.status === 'agendado');
    const aReceber = D.servicos.filter((s) => s.status === 'feito' && !s.pago);
    const proximos = D.servicos.filter((s) => s.status === 'agendado' && s.data >= hoje()).slice(0, 8);
    const porCliente = D.clientes.map((c) => {
      const l = doMes.filter((s) => s.cliente === c.id);
      return { c, h: soma(l.filter((s) => s.status === 'feito'), 'horas'), r: soma(l, 'reais'), ar: soma(l.filter((s) => s.status === 'feito' && !s.pago), 'reais'), n: l.length };
    }).filter((x) => x.n).sort((a, b) => b.r - a.r);
    const linha = (s, botoes) => `<div class="sv-linha"><button class="sv-link" data-acao="editar" data-id="${s.id}">
        <b>${diaSemana(s.data)} ${dataBr(s.data)}</b> ${s.inicio ? esc(s.inicio) + (s.fim ? '–' + esc(s.fim) : '') : ''} · ${esc((charDe(s) || {}).nome || '—')} <span class="dica">${esc((cliente(s.cliente) || {}).nome || '')}</span></button>
        <span class="sv-num">${reais(s.reais)}</span>${botoes}</div>`;
    return `
      <div class="sv-filtros"><button class="btn btn-sm" data-acao="mes" data-n="-1" aria-label="Mês anterior">‹</button><b class="sv-mes">${nomeMes(mesPainel)}</b>
        <button class="btn btn-sm" data-acao="mes" data-n="1" aria-label="Próximo mês">›</button>${mesPainel !== hoje().slice(0, 7) ? '<button class="btn btn-sm" data-acao="mes" data-n="0">Este mês</button>' : ''}</div>
      <div class="sv-tiles">
        <div class="sv-tile"><div class="sv-rot">Horas feitas</div><div class="sv-val">${horas(soma(feitos, 'horas'))}</div><div class="sv-sub">${feitos.length} serviço${feitos.length === 1 ? '' : 's'}${agendados.length ? ` · +${horas(soma(agendados, 'horas'))} agendadas` : ''}</div></div>
        <div class="sv-tile"><div class="sv-rot">Valor do mês</div><div class="sv-val">${reais(soma(doMes, 'reais'))}</div><div class="sv-sub">${inteiro(soma(doMes, 'tc'))} TC</div></div>
        <div class="sv-tile"><div class="sv-rot">Pago</div><div class="sv-val">${reais(soma(pagos, 'reais'))}</div><div class="sv-sub">${pagos.length} serviço${pagos.length === 1 ? '' : 's'} do mês</div></div>
        <div class="sv-tile sv-tile-areceber"><div class="sv-rot">A receber</div><div class="sv-val">${reais(soma(aReceber, 'reais'))}</div><div class="sv-sub">${aReceber.length} feito${aReceber.length === 1 ? '' : 's'} sem pagar · todos os meses</div></div>
      </div>
      <div class="sv-duas">
        <div class="card calmo"><h2 class="sub">Próximos</h2>${proximos.length ? proximos.map((s) => linha(s, `<button class="btn btn-sm" data-acao="feito" data-id="${s.id}">✓ Feito</button>`)).join('') : '<p class="dica">Nenhum serviço agendado daqui para frente.</p>'}</div>
        <div class="card calmo"><h2 class="sub">A receber</h2>${aReceber.length ? aReceber.map((s) => linha(s, `<button class="btn btn-sm" data-acao="pago" data-id="${s.id}">💰 Pago</button>`)).join('') : '<p class="dica">Tudo pago. 👌</p>'}</div>
      </div>
      <div class="card calmo"><h2 class="sub">Horas por dia · ${nomeMes(mesPainel)} <span class="dica">(feitas e agendadas)</span></h2>${grafico(doMes)}</div>
      ${porCliente.length ? `<div class="card calmo"><h2 class="sub">Por cliente · ${nomeMes(mesPainel)}</h2><table class="sv-tabela"><thead><tr><th>Cliente</th><th class="n">Horas feitas</th><th class="n">Valor</th><th class="n">A receber</th></tr></thead>
        <tbody>${porCliente.map((x) => `<tr><td>${esc(x.c.nome)}</td><td class="n">${horas(x.h)}</td><td class="n">${reais(x.r)}</td><td class="n">${x.ar ? reais(x.ar) : '—'}</td></tr>`).join('')}</tbody></table></div>` : ''}`;
  }

  // gráfico de colunas: uma série (horas por dia do mês), tooltip ao passar o mouse
  let diasGrafico = [];
  function grafico(lista) {
    const porDia = new Map();
    lista.forEach((s) => { const d = porDia.get(s.data) || { h: 0, r: 0, n: 0 }; d.h += s.horas; d.r += s.reais; d.n++; porDia.set(s.data, d); });
    const ultimo = +fimDoMes(mesPainel).slice(8);
    diasGrafico = [...Array(ultimo)].map((_, i) => { const data = `${mesPainel}-${pad(i + 1)}`; return [data, porDia.get(data) || { h: 0, r: 0, n: 0 }]; });
    if (!porDia.size) return '<p class="dica">Sem serviços neste mês.</p>';
    const W = 900, H = 200, esq = 34, base = H - 24, topo = 10;
    const max = Math.max(3, Math.ceil(Math.max(...diasGrafico.map(([, d]) => d.h))));
    const passo = max <= 6 ? 1 : max <= 12 ? 2 : 4;
    const banda = (W - esq) / diasGrafico.length, larg = Math.min(24, banda * 0.62);
    const y = (h) => base - (h / max) * (base - topo);
    let svg = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Horas de service por dia em ${nomeMes(mesPainel)}">`;
    for (let v = 0; v <= max; v += passo) svg += `<line class="sv-grade" x1="${esq}" x2="${W}" y1="${y(v)}" y2="${y(v)}"/><text class="sv-eixo" x="${esq - 8}" y="${y(v) + 4}" text-anchor="end">${v}h</text>`;
    diasGrafico.forEach(([data, d], i) => {
      const cx = esq + banda * i + banda / 2;
      svg += `<rect class="sv-alvo" x="${esq + banda * i}" y="${topo}" width="${banda}" height="${base - topo}" data-i="${i}"/>`;
      if (d.h > 0) {
        const x = cx - larg / 2, yy = y(d.h), r = Math.min(4, base - yy, larg / 2);
        svg += `<path class="sv-col" data-col="${i}" d="M${x},${base} V${yy + r} Q${x},${yy} ${x + r},${yy} H${x + larg - r} Q${x + larg},${yy} ${x + larg},${yy + r} V${base} Z"/>`;
      }
      if (i === 0 || (i + 1) % 5 === 0) svg += `<text class="sv-eixo" x="${cx}" y="${H - 6}" text-anchor="middle">${i + 1}</text>`;
    });
    svg += `<line x1="${esq}" x2="${W}" y1="${base}" y2="${base}" class="sv-base"/></svg>`;
    return `<div class="sv-grafico">${svg}<div class="sv-tip" role="tooltip"></div></div>`;
  }
  function ligarGrafico() {
    const caixa = root.querySelector('.sv-grafico');
    if (!caixa) return;
    const tip = caixa.querySelector('.sv-tip');
    const limpar = () => { tip.style.display = 'none'; caixa.querySelectorAll('.sv-col.on').forEach((c) => c.classList.remove('on')); };
    caixa.addEventListener('mousemove', (e) => {
      const alvo = e.target.closest('.sv-alvo');
      limpar();
      if (!alvo) return;
      const [data, d] = diasGrafico[+alvo.dataset.i];
      const col = caixa.querySelector(`.sv-col[data-col="${alvo.dataset.i}"]`);
      if (col) col.classList.add('on');
      const r = caixa.getBoundingClientRect();
      tip.innerHTML = `${diaSemana(data)} ${dataBr(data)} · <b>${horas(d.h)}</b>${d.n ? ` · ${reais(d.r)} · ${d.n} serviço${d.n === 1 ? '' : 's'}` : ''}`;
      tip.style.left = e.clientX - r.left + 'px';
      tip.style.top = e.clientY - r.top + 'px';
      tip.style.display = 'block';
    });
    caixa.addEventListener('mouseleave', limpar);
  }

  // ----- Agenda (semana) -----
  function conflitos(lista) {
    // dois serviços no mesmo horário: avisa (você só joga um char por vez)
    const out = new Map();
    const com = lista.filter((s) => s.status !== 'cancelado' && minutosEntre(s.inicio, s.fim) !== null)
      .map((s) => { const a = +s.inicio.slice(0, 2) * 60 + +s.inicio.slice(3); return { s, a, b: a + (minutosEntre(s.inicio, s.fim) || 0) }; })
      .sort((x, y) => x.a - y.a);
    for (let i = 0; i < com.length; i++) for (let j = i + 1; j < com.length; j++) {
      if (com[j].a < com[i].b) { out.set(com[i].s.id, com[j].s); out.set(com[j].s.id, com[i].s); }
    }
    return out;
  }
  function agenda() {
    if (!D.clientes.length) return comeco();
    const dias = [...Array(7)].map((_, i) => somaDias(semana, i));
    const colunas = dias.map((dia) => {
      const l = D.servicos.filter((s) => s.data === dia).sort((a, b) => (a.inicio || '99').localeCompare(b.inicio || '99'));
      const choques = conflitos(l), ativos = l.filter((s) => s.status !== 'cancelado');
      return `<div class="sv-dia ${dia === hoje() ? 'sv-hoje' : ''}"><div class="sv-dia-topo"><div><b>${diaSemana(dia)}</b> ${dataBr(dia)}</div>
          <button class="btn btn-sm" data-acao="novo" data-data="${dia}" title="Novo serviço neste dia" aria-label="Novo serviço em ${dataBr(dia)}">＋</button></div>
        ${ativos.length ? `<div class="sv-dia-total">${horas(soma(ativos, 'horas'))} · ${reais(soma(ativos, 'reais'))}</div>` : ''}
        ${l.map((s) => { const ch = choques.get(s.id); return `<button class="sv-ag sv-ag-${situacao(s)}" data-acao="editar" data-id="${s.id}">
          <b>${s.inicio ? esc(s.inicio) + (s.fim ? '–' + esc(s.fim) : '') : 'Sem horário'}</b><span>${esc((charDe(s) || {}).nome || '—')}</span>
          <span class="dica">${esc((cliente(s.cliente) || {}).nome || '')} · ${horas(s.horas)}</span>${selo(s)}
          ${ch ? `<span class="sv-choque">⚠ Choca com ${esc(ch.inicio)} ${esc((charDe(ch) || {}).nome || '')}</span>` : ''}</button>`; }).join('')}</div>`;
    }).join('');
    return `<div class="sv-filtros"><button class="btn btn-sm" data-acao="semana" data-n="-7" aria-label="Semana anterior">‹</button>
        <b class="sv-mes">${dataBr(dias[0])} – ${dataBr(dias[6])}</b><button class="btn btn-sm" data-acao="semana" data-n="7" aria-label="Próxima semana">›</button>
        ${semana !== segunda(hoje()) ? '<button class="btn btn-sm" data-acao="semana" data-n="0">Hoje</button>' : ''}</div>
      <div class="sv-semana">${colunas}</div>`;
  }

  // ----- Serviços (a "planilha") -----
  function lista() {
    if (!D.clientes.length) return comeco();
    const meses = [...new Set([hoje().slice(0, 7), ...D.servicos.map((s) => s.data.slice(0, 7))])].sort().reverse();
    const l = D.servicos.filter((s) => (!filtro.mes || s.data.startsWith(filtro.mes)) && (!filtro.cliente || s.cliente === filtro.cliente)
      && (!filtro.status || situacao(s) === filtro.status)).slice().reverse();
    const validos = l.filter((s) => s.status !== 'cancelado');
    const sel = (k, opcoes) => `<select data-filtro="${k}">${opcoes.map(([v, t]) => `<option value="${esc(v)}" ${filtro[k] === v ? 'selected' : ''}>${esc(t)}</option>`).join('')}</select>`;
    return `<div class="sv-filtros">
        ${sel('mes', [['', 'Todos os meses'], ...meses.map((m) => [m, nomeMes(m)])])}
        ${sel('cliente', [['', 'Todos os clientes'], ...D.clientes.map((c) => [c.id, c.nome])])}
        ${sel('status', [['', 'Todas as situações'], ...Object.entries(SITUACAO).map(([k, [ic, t]]) => [k, `${ic} ${t}`])])}
        <span class="sv-espaco"></span><button class="btn btn-sm" data-acao="csv">⬇ Planilha (.csv)</button></div>
      ${l.length ? `<div class="card calmo sv-rolar"><table class="sv-tabela"><thead><tr><th>Dia</th><th class="n">Horário</th><th>Char · cliente</th><th class="n">Horas</th><th class="n">TC</th><th class="n">R$</th><th>Situação</th><th class="n">Hunts</th><th></th></tr></thead>
        <tbody>${l.map((s) => `<tr class="${s.status === 'cancelado' ? 'sv-riscado' : ''}"><td>${diaSemana(s.data)} ${dataBr(s.data)}</td>
          <td class="n">${s.inicio ? esc(s.inicio) + (s.fim ? '–' + esc(s.fim) : '') : '—'}</td>
          <td>${esc((charDe(s) || {}).nome || '—')} <span class="dica">${esc((cliente(s.cliente) || {}).nome || '')}</span></td>
          <td class="n">${horas(s.horas)}</td><td class="n">${inteiro(s.tc)}</td><td class="n">${reais(s.reais)}</td>
          <td><button class="sv-selo-btn" data-acao="ciclo" data-id="${s.id}" title="Clique para mudar: agendado → feito → pago">${selo(s)}</button></td>
          <td class="n">${s.hunts.length || '—'}</td><td class="n"><button class="btn btn-sm" data-acao="editar" data-id="${s.id}" aria-label="Editar serviço">✎</button></td></tr>`).join('')}</tbody>
        <tfoot><tr><td colspan="3"><b>${validos.length} serviço${validos.length === 1 ? '' : 's'}</b> <span class="dica">(cancelados fora da soma)</span></td><td class="n">${horas(soma(validos, 'horas'))}</td>
          <td class="n">${inteiro(soma(validos, 'tc'))}</td><td class="n">${reais(soma(validos, 'reais'))}</td>
          <td colspan="3" class="dica">A receber: ${reais(soma(validos.filter((s) => s.status === 'feito' && !s.pago), 'reais'))}</td></tr></tfoot></table></div>`
        : '<div class="vazio">Nenhum serviço com esse filtro.</div>'}`;
  }

  // ----- Clientes -----
  function listaClientes() {
    if (!D.clientes.length) return comeco();
    return `<div class="sv-filtros"><span class="dica">Cada cliente pode ter vários chars e um preço próprio.</span><span class="sv-espaco"></span>
        <button class="btn btn-primary btn-sm" data-acao="novo-cliente">＋ Cliente</button></div>
      <div class="sv-clientes">${D.clientes.map((c) => {
        const l = D.servicos.filter((s) => s.cliente === c.id && s.status !== 'cancelado');
        const ar = soma(l.filter((s) => s.status === 'feito' && !s.pago), 'reais'), p = precoDe(c);
        return `<div class="card calmo sv-cliente"><div class="sv-cliente-topo"><h2 class="sub">${esc(c.nome)}</h2><button class="btn btn-sm" data-acao="editar-cliente" data-id="${c.id}">✎ Editar</button></div>
          ${c.contato ? `<div class="dica">📞 ${esc(c.contato)}</div>` : ''}
          <div class="sv-chips">${c.chars.map((x) => `<span class="chip chip-neutro">${esc(x.nome)}${x.vocacao ? ' · ' + esc(x.vocacao) : ''}${x.level ? ' ' + x.level : ''}${x.mundo ? ' · ' + esc(x.mundo) : ''}</span>`).join('') || '<span class="dica">Sem char cadastrado.</span>'}</div>
          <div class="sv-cliente-num"><span>${l.length} serviço${l.length === 1 ? '' : 's'} · ${horas(soma(l.filter((s) => s.status === 'feito'), 'horas'))} feitas</span>
            <span>${ar ? `<b class="sv-ar">A receber ${reais(ar)}</b>` : 'Nada a receber'}</span></div>
          <div class="dica">Preço: ${horas(p.horas)} = ${inteiro(p.tc)} TC = ${reais(p.reais)}${c.tc_bloco || c.reais_bloco ? ' (próprio)' : ''}</div>
          <div class="acoes"><button class="btn btn-sm" data-acao="novo" data-cliente="${c.id}">＋ Serviço</button><button class="btn btn-sm" data-acao="compartilhar" data-cliente="${c.id}">🔗 Código / HTML</button></div></div>`;
      }).join('')}</div>`;
  }

  // ----- Compartilhar / abrir código -----
  function periodoDe() {
    const h = hoje(), m = h.slice(0, 7);
    if (comp.periodo === 'mes') return [m + '-01', fimDoMes(m)];
    if (comp.periodo === 'passado') { const p = somaMes(m, -1); return [p + '-01', fimDoMes(p)]; }
    if (comp.periodo === 'semana') { const s = segunda(h); return [s, somaDias(s, 6)]; }
    if (comp.periodo === 'datas') return [comp.de, comp.ate];
    return ['', ''];
  }
  function compartilhar() {
    const opc = [['mes', 'Este mês'], ['passado', 'Mês passado'], ['semana', 'Esta semana'], ['tudo', 'Tudo'], ['datas', 'Escolher datas']];
    if (!comp.cliente || !cliente(comp.cliente)) comp.cliente = (D.clientes[0] || {}).id || '';
    return `${D.clientes.length ? `<div class="card calmo"><h2 class="sub">Mandar para o cliente</h2>
        <p class="dica">O cliente vê dias, horários, horas, valor, o que falta pagar, as hunts e o seu Pix. Suas observações e o contato dele não vão.</p>
        <div class="sv-form">
          <label><span class="campo-label">Cliente</span><select data-comp="cliente">${D.clientes.map((c) => `<option value="${c.id}" ${comp.cliente === c.id ? 'selected' : ''}>${esc(c.nome)}</option>`).join('')}</select></label>
          <label><span class="campo-label">Período</span><select data-comp="periodo">${opc.map(([v, t]) => `<option value="${v}" ${comp.periodo === v ? 'selected' : ''}>${t}</option>`).join('')}</select></label>
          ${comp.periodo === 'datas' ? `<label><span class="campo-label">De</span><input type="date" data-comp="de" value="${esc(comp.de)}"></label><label><span class="campo-label">Até</span><input type="date" data-comp="ate" value="${esc(comp.ate)}"></label>` : ''}
        </div>
        <div class="opcoes"><label class="check"><input type="checkbox" data-comp="hunts" ${comp.hunts ? 'checked' : ''}> Mostrar as hunts</label>
          ${D.perfil.pix ? '<span class="dica">O QR code do seu Pix vai sempre junto.</span>' : '<span class="dica">Cadastre seu Pix em Preço e Pix para o QR code ir junto.</span>'}</div>
        <div class="acoes"><button class="btn btn-primary" data-acao="gerar">Gerar código</button><button class="btn" data-acao="html">⬇ Salvar HTML para o cliente</button><button class="btn" data-acao="pdf">⬇ Salvar PDF</button></div>
        ${comp.erro ? `<p class="sv-erro">${esc(comp.erro)}</p>` : ''}
        ${comp.codigo ? `<div class="sv-codigo"><textarea readonly rows="3">${esc(comp.codigo)}</textarea>
          <div class="acoes"><button class="btn btn-sm btn-primary" data-acao="copiar-codigo">Copiar código</button><button class="btn btn-sm" data-acao="ver-codigo">👁 Ver como o cliente vê</button>
          <span class="dica">${comp.codigo.length} caracteres${comp.codigo.length > 1900 ? ' · grande para o Discord: mande o HTML' : ''}</span></div></div>` : ''}
        <p class="dica">Quem tem o Tibia Tudo cola o código em <b>Serviceiro › Abrir código</b>. Quem não tem abre o <b>HTML</b> (dois cliques, abre no navegador).</p></div>` : comeco()}
      <div class="card calmo" id="sv-abrir"><h2 class="sub">Abrir um código</h2><p class="dica">Recebeu um código de service (começa com <b>TTS1.</b>)? Cole aqui.</p>
        <textarea data-comp="colado" rows="2" placeholder="TTS1.…" spellcheck="false"></textarea>
        <div class="acoes"><button class="btn btn-primary btn-sm" data-acao="abrir-colado">Abrir</button></div></div>
      ${comp.ver ? `<div class="sv-frame-caixa"><div class="sv-filtros"><b>Como o cliente vê</b><span class="sv-espaco"></span><button class="btn btn-sm" data-acao="fechar-ver">Fechar</button></div>
        <iframe class="sv-frame" title="Dashboard do cliente" src="servico_cliente.html?app=1#${encodeURIComponent(comp.ver)}"></iframe></div>` : ''}`;
  }

  // ----- Preço e Pix -----
  function perfil() {
    const p = D.perfil, campo = (k, rot, extra = '') => `<label><span class="campo-label">${rot}</span><input type="text" data-perfil="${k}" value="${esc(p[k])}" ${extra}></label>`;
    return `<div class="card calmo"><h2 class="sub">Seu preço padrão</h2><p class="dica">Um "bloco" de hunt. O valor do serviço é proporcional às horas (dá para mudar em cada serviço e ter preço próprio por cliente).</p>
        <div class="sv-form">${campo('horas_bloco', 'Horas por bloco', 'inputmode="decimal"')}${campo('tc_bloco', 'TC por bloco', 'inputmode="numeric"')}${campo('reais_bloco', 'R$ por bloco', 'inputmode="decimal"')}</div>
        <p class="dica" id="sv-preco-previa"></p></div>
      <div class="card calmo"><h2 class="sub">Seu Pix (aparece para o cliente)</h2>
        <div class="sv-form">${campo('nome', 'Seu nome / nick (como o cliente vê)')}${campo('pix', 'Chave Pix', 'placeholder="celular com DDD, CPF, e-mail ou aleatória"')}
          <label><span class="campo-label">Tipo da chave</span><select data-perfil="pix_tipo">${[['', 'Descobrir sozinho'], ['celular', 'Celular'], ['cpf', 'CPF'], ['cnpj', 'CNPJ'], ['email', 'E-mail'], ['aleatoria', 'Aleatória']]
            .map(([v, t]) => `<option value="${v}" ${(p.pix_tipo || '') === v ? 'selected' : ''}>${t}</option>`).join('')}</select></label>
          ${campo('pix_nome', 'Nome de quem recebe (até 25)', 'maxlength="25"')}${campo('pix_cidade', 'Cidade (até 15)', 'maxlength="15"')}</div>
        <p class="dica">O HTML e o PDF do cliente levam o <b>QR code</b> e o <b>Pix copia e cola</b> já com o valor que falta pagar. Celular pode ser digitado com DDD (ex.: 65 99999-8888): o app põe o +55.</p>
        <div class="sv-pix-previa" id="sv-pix-previa"></div></div>
      <div class="acoes"><button class="btn btn-primary" data-acao="salvar-perfil">Salvar</button><button class="btn" data-acao="csv">⬇ Planilha (.csv)</button>
        <span class="dica">O backup de tudo (com os serviços) fica em Configurações › Backup.</span></div>`;
  }
  let pixPreviaN = 0;
  async function previaPix() {   // QR do Pix sem valor: dá para apontar o app do banco e conferir nome e chave
    const el = root.querySelector('#sv-pix-previa'); if (!el) return;
    const v = (k) => (root.querySelector(`[data-perfil="${k}"]`) || {}).value || '';
    const n = ++pixPreviaN;
    if (!v('pix').trim()) { el.innerHTML = ''; return; }
    const r = await api().servicos_pix_chave(v('pix'), v('pix_tipo'));
    if (n !== pixPreviaN || !r) return;
    const nomes = { celular: 'celular', cpf: 'CPF', cnpj: 'CNPJ', email: 'e-mail', aleatoria: 'chave aleatória' };
    let qr = '';
    try { qr = qrSvg(pixCopiaECola({ chave: r.chave, nome: v('pix_nome') || v('nome'), cidade: v('pix_cidade') }), 'QR code do seu Pix'); } catch (e) { qr = ''; }
    el.innerHTML = `${qr ? `<div class="sv-qr">${qr}</div>` : ''}<div><b>Teste antes de mandar:</b> aponte o app do seu banco para este QR (não precisa pagar) e confira se aparece o seu nome.
      <div class="dica">Chave que vai no QR: <code>${esc(r.chave)}</code> · ${esc(nomes[r.tipo] || r.tipo)}${v('pix_tipo') ? '' : ' (descoberto pelo formato: se estiver errado, escolha o tipo)'}</div></div>`;
  }
  function previaPreco() {
    const el = root.querySelector('#sv-preco-previa'); if (!el) return;
    const v = (k) => Number(String(root.querySelector(`[data-perfil="${k}"]`).value).replace(',', '.')) || 0;
    const h = v('horas_bloco') || 3;
    el.textContent = `1 hora ≈ ${inteiro(v('tc_bloco') / h)} TC ≈ ${reais(v('reais_bloco') / h)} · 1 TC ≈ ${reais(v('tc_bloco') ? v('reais_bloco') / v('tc_bloco') : 0)}`;
  }

  // ---------- janelas de edição ----------
  let dlg = null;
  function dialogo(html) {
    if (!dlg) {
      dlg = document.createElement('dialog');
      dlg.className = 'sv-dlg';
      document.body.appendChild(dlg);
      dlg.addEventListener('cancel', () => { ed = null; edCliente = null; });
    }
    dlg.innerHTML = html;
    if (!dlg.open) dlg.showModal();
    return dlg;
  }
  const fechar = () => { if (dlg && dlg.open) dlg.close(); ed = null; edCliente = null; };

  // ----- serviço -----
  let ed = null;
  function editarServico(id, base = {}) {
    if (!D.clientes.length) { editarCliente('', true); aviso('Cadastre o cliente primeiro.'); return; }
    if (id) {
      ed = JSON.parse(JSON.stringify(D.servicos.find((s) => s.id === id)));
      const sug = sugerido(ed.cliente, ed.horas);
      ed._manual = sug.tc !== ed.tc || sug.reais !== ed.reais;
    } else {
      const cid = base.cliente || (cliente(ultimoCliente) ? ultimoCliente : D.clientes[0].id);
      const c = cliente(cid);
      ed = { id: '', cliente: cid, char: (c.chars[0] || {}).id || '', data: base.data || hoje(), inicio: '', fim: '', horas: D.perfil.horas_bloco,
        status: 'agendado', pago: false, obs: '', hunts: [], _manual: false, ...base };
      if (!ed._manual) Object.assign(ed, sugerido(ed.cliente, ed.horas));
    }
    ed._apagar = false;
    desenharServico();
  }
  function desenharServico() {
    const c = cliente(ed.cliente) || { chars: [] };
    const st = (k, t) => `<button type="button" data-st="${k}" class="${ed.status === k ? 'on' : ''}">${t}</button>`;
    dialogo(`<form method="dialog" class="sv-ed" data-form="servico">
      <div class="sv-dlg-topo"><h2 class="sub">${ed.id ? 'Editar serviço' : 'Novo serviço'}</h2><button type="button" class="btn btn-sm" data-acao="fechar" aria-label="Fechar">✕</button></div>
      <div class="sv-form">
        <label><span class="campo-label">Cliente</span><select data-ed="cliente">${D.clientes.map((x) => `<option value="${x.id}" ${x.id === ed.cliente ? 'selected' : ''}>${esc(x.nome)}</option>`).join('')}</select></label>
        <label><span class="campo-label">Char</span><select data-ed="char"><option value="">—</option>${c.chars.map((x) => `<option value="${x.id}" ${x.id === ed.char ? 'selected' : ''}>${esc(x.nome)}</option>`).join('')}</select></label>
        <label><span class="campo-label">Dia</span><input type="date" data-ed="data" value="${esc(ed.data)}" required></label>
        <label><span class="campo-label">Início</span><input type="time" data-ed="inicio" value="${esc(ed.inicio)}"></label>
        <label><span class="campo-label">Fim</span><input type="time" data-ed="fim" value="${esc(ed.fim)}"></label>
        <label><span class="campo-label">Horas</span><input type="text" inputmode="decimal" data-ed="horas" value="${String(ed.horas).replace('.', ',')}" ${minutosEntre(ed.inicio, ed.fim) ? 'readonly title="Calculado pelo início e fim"' : ''}></label>
        <label><span class="campo-label">TC</span><input type="text" inputmode="numeric" data-ed="tc" value="${ed.tc}"></label>
        <label><span class="campo-label">R$</span><input type="text" inputmode="decimal" data-ed="reais" value="${String(ed.reais).replace('.', ',')}"></label>
      </div>
      <div class="sv-linha-ed"><span class="dica" id="sv-ed-preco">${ed._manual ? 'Valor editado à mão.' : 'Valor pelo seu preço.'}</span>${ed._manual ? '<button type="button" class="btn btn-sm" data-acao="usar-preco">↺ Usar o preço</button>' : ''}</div>
      <div class="sv-linha-ed"><div class="segmentado sv-st">${st('agendado', '📅 Agendado')}${st('feito', '✓ Feito')}${st('cancelado', '✕ Cancelado')}</div>
        <label class="check"><input type="checkbox" data-ed="pago" ${ed.pago ? 'checked' : ''}> 💰 Pago</label></div>
      <label><span class="campo-label">Observações (só suas, não vão para o cliente)</span><textarea data-ed="obs" rows="2">${esc(ed.obs)}</textarea></label>
      <div class="sv-hunts-ed"><div class="sv-dlg-topo"><h2 class="sub">Hunts deste serviço</h2><div class="acoes">
        <button type="button" class="btn btn-sm" data-acao="hist">＋ Do Histórico</button><button type="button" class="btn btn-sm" data-acao="manual">＋ Manual / colar</button></div></div>
        <div id="sv-ed-hunts">${huntsEd()}</div><div id="sv-ed-extra"></div></div>
      <div class="sv-dlg-rodape"><button type="submit" class="btn btn-primary" data-acao="salvar-servico">Salvar</button>
        ${ed.id ? `<button type="button" class="btn" data-acao="duplicar">Duplicar para outro dia</button><span class="sv-espaco"></span><button type="button" class="btn ${ed._apagar ? 'btn-danger' : ''}" data-acao="apagar-servico">${ed._apagar ? 'Clique de novo para excluir' : 'Excluir'}</button>` : ''}</div>
    </form>`);
  }
  function huntsEd() {
    if (!ed.hunts.length) return '<p class="dica">Nenhuma hunt ainda. Depois de caçar, salve a hunt no Hunt Analyser e ligue aqui pelo "Do Histórico".</p>';
    return ed.hunts.map((h, i) => `<div class="sv-hunt"><b>${esc(h.nome || 'Hunt')}</b><span>${h.minutos ? horas(h.minutos / 60) : ''}</span>
      <span>XP ${inteiro(h.xp)}</span><span>Balance ${inteiro(h.balance)}</span>${h.data ? `<span class="dica">${esc(h.data)}</span>` : ''}
      ${h.origem === 'historico' ? `<span class="dica" title="O cliente vê o painel completo desta hunt">📜 Histórico${h.detalhe ? ' · painel completo' : ''}</span>` : ''}<button type="button" class="btn btn-sm" data-acao="tirar-hunt" data-i="${i}" aria-label="Tirar hunt">✕</button></div>`).join('')
      + (ed.hunts.length > 1 ? `<div class="sv-hunt dica">Total: ${inteiro(soma(ed.hunts, 'xp'))} xp · balance ${inteiro(soma(ed.hunts, 'balance'))}</div>` : '');
  }
  function recalcular() {
    const m = minutosEntre(ed.inicio, ed.fim);
    const campoHoras = dlg.querySelector('[data-ed="horas"]');
    if (m) { ed.horas = Math.round(m / 60 * 100) / 100; campoHoras.value = String(ed.horas).replace('.', ','); }
    campoHoras.readOnly = !!m;
    if (!ed._manual) {
      Object.assign(ed, sugerido(ed.cliente, ed.horas));
      dlg.querySelector('[data-ed="tc"]').value = ed.tc;
      dlg.querySelector('[data-ed="reais"]').value = String(ed.reais).replace('.', ',');
    }
  }
  async function mostrarHistorico() {
    const extra = dlg.querySelector('#sv-ed-extra');
    extra.innerHTML = '<p class="dica">Carregando o Histórico…</p>';
    let lista = [];
    try { lista = await api().servicos_hunts_historico((charDe(ed) || {}).nome || ''); } catch (e) { lista = []; }
    const nome = ((charDe(ed) || {}).nome || '').toLowerCase();
    const ja = new Set(ed.hunts.map((h) => h.hunt_id).filter(Boolean));
    extra.innerHTML = lista.length ? `<div class="sv-hist">${lista.map((h, i) => `<button type="button" class="sv-hist-item ${h.personagem.toLowerCase() === nome && nome ? 'sv-mesmo' : ''}" data-acao="pegar-hist" data-i="${i}" ${ja.has(h.hunt_id) ? 'disabled' : ''}>
        <b>${esc(h.nome)}</b><span>${esc(h.personagem || '')}</span><span class="dica">${esc(h.data)}</span><span>${h.minutos ? horas(h.minutos / 60) : ''}</span><span>XP ${tibia(h.xp)}</span><span>${ja.has(h.hunt_id) ? 'já ligada' : ''}</span></button>`).join('')}</div>
        <p class="dica">As hunts do char deste serviço aparecem primeiro (destacadas).</p>`
      : '<p class="dica">O Histórico está vazio. Salve a hunt no Hunt Analyser primeiro.</p>';
    extra._lista = lista;
  }
  function mostrarManual() {
    dlg.querySelector('#sv-ed-extra').innerHTML = `<div class="sv-manual">
      <label><span class="campo-label">Colar o Hunt Analyser do Tibia (opcional: preenche tempo, XP e balance)</span><textarea data-man="colar" rows="3" placeholder="Session data: From …"></textarea></label>
      <div class="sv-form"><label><span class="campo-label">Local / spawn</span><input type="text" data-man="nome" placeholder="Ex.: Falcon Bastion"></label>
        <label><span class="campo-label">Tempo (h:mm)</span><input type="text" data-man="tempo" placeholder="3:00"></label>
        <label><span class="campo-label">XP</span><input type="text" inputmode="numeric" data-man="xp"></label>
        <label><span class="campo-label">Balance</span><input type="text" inputmode="numeric" data-man="balance"></label></div>
      <div class="acoes"><button type="button" class="btn btn-sm btn-primary" data-acao="add-manual">Adicionar hunt</button></div></div>`;
  }
  // Texto copiado do Hunt Analyser do cliente do Tibia: "Session: 03:01h", "XP Gain: 1,234,567", "Balance: -12,345"
  function lerAnalyser(texto) {
    const num = (re) => { const m = texto.match(re); return m ? Number(m[1].replace(/[^\d-]/g, '')) || 0 : null; };
    const s = texto.match(/Session:\s*(\d+):(\d+)\s*h/i);
    return { tempo: s ? `${+s[1]}:${s[2]}` : null, xp: num(/(?:^|\n)\s*XP Gain:\s*(-?[\d.,]+)/i), balance: num(/Balance:\s*(-?[\d.,]+)/i) };
  }
  function lerTempo(t) {
    const m = String(t || '').trim().match(/^(\d+)(?:[:h](\d{1,2}))?/);
    return m ? (+m[1]) * 60 + (+(m[2] || 0)) : 0;
  }
  async function salvarServico() {
    if (!ed.data) { aviso('Escolha o dia.', true); return; }
    const { _manual, _apagar, ...limpo } = ed;
    if (!limpo.id) limpo.id = novoId();
    const i = D.servicos.findIndex((s) => s.id === limpo.id);
    if (i >= 0) D.servicos[i] = limpo; else D.servicos.push(limpo);
    ultimoCliente = limpo.cliente;
    if (await salvar(i >= 0 ? 'Serviço salvo.' : 'Serviço marcado.')) fechar();
  }

  // ----- cliente -----
  let edCliente = null, voltarParaServico = false, meusChars = null;   // meusChars: os de Configurações › Meus personagens
  async function carregarMeusChars() {
    try { const r = await api().meus_personagens(); meusChars = ((r && r.lista) || []).filter((p) => p && p.nome); } catch (e) { meusChars = []; }
    if (edCliente && dlg && dlg.open) { lerCliente(); desenharCliente(); }
  }
  const meuChar = (nome) => (meusChars || []).find((p) => p.nome.toLowerCase() === String(nome || '').trim().toLowerCase());
  function meusCharsHtml(c) {
    if (meusChars === null) return '<div class="sv-meus"><span class="dica">Buscando seus personagens salvos…</span></div>';
    if (!meusChars.length) return '<div class="sv-meus"><span class="dica">Nenhum personagem salvo. Cadastre em Configurações › Meus personagens e ele aparece aqui.</span></div>';
    const tem = new Set(c.chars.map((x) => (x.nome || '').toLowerCase()));
    return `<div class="sv-meus"><span class="dica">Dos seus personagens salvos:</span>${meusChars.map((p, i) => {
      const ja = tem.has(p.nome.toLowerCase());
      return `<button type="button" class="chip sv-meu" data-acao="usar-meu-char" data-n="${i}" ${ja ? 'disabled title="Já está neste cliente"' : 'title="Pôr este char no cliente"'}>${ja ? '✓ ' : '＋ '}${esc(p.nome)}${vocCodigo(p.vocacao) ? ' · ' + vocCodigo(p.vocacao) : ''}${p.level ? ' ' + p.level : ''}</button>`;
    }).join('')}</div>`;
  }
  function editarCliente(id, depoisServico = false) {
    voltarParaServico = depoisServico;
    if (meusChars === null) carregarMeusChars();
    edCliente = id ? JSON.parse(JSON.stringify(cliente(id)))
      : { id: '', nome: '', contato: '', pix: '', obs: '', tc_bloco: 0, reais_bloco: 0, chars: [{ id: novoId(), nome: '', vocacao: '', level: 0, mundo: '' }] };
    edCliente._apagar = false;
    desenharCliente();
  }
  function desenharCliente() {
    const c = edCliente, n = c.id ? D.servicos.filter((s) => s.cliente === c.id).length : 0;
    dialogo(`<form method="dialog" class="sv-ed" data-form="cliente">
      <div class="sv-dlg-topo"><h2 class="sub">${c.id ? 'Editar cliente' : 'Novo cliente'}</h2><button type="button" class="btn btn-sm" data-acao="fechar" aria-label="Fechar">✕</button></div>
      <div class="sv-form">
        <label><span class="campo-label">Nome do cliente</span><input type="text" data-cl="nome" value="${esc(c.nome)}" required maxlength="40"></label>
        <label><span class="campo-label">Contato (Discord, WhatsApp…)</span><input type="text" data-cl="contato" value="${esc(c.contato)}" maxlength="80"></label>
        <label><span class="campo-label">Preço próprio: TC por bloco</span><input type="text" inputmode="numeric" data-cl="tc_bloco" value="${c.tc_bloco || ''}" placeholder="${D.perfil.tc_bloco} (padrão)"></label>
        <label><span class="campo-label">Preço próprio: R$ por bloco</span><input type="text" inputmode="decimal" data-cl="reais_bloco" value="${c.reais_bloco ? String(c.reais_bloco).replace('.', ',') : ''}" placeholder="${String(D.perfil.reais_bloco).replace('.', ',')} (padrão)"></label>
      </div>
      <label><span class="campo-label">Observações (só suas)</span><textarea data-cl="obs" rows="2" maxlength="500">${esc(c.obs)}</textarea></label>
      <div class="sv-dlg-topo"><h2 class="sub">Chars</h2><button type="button" class="btn btn-sm" data-acao="add-char">＋ Char</button></div>
      ${meusCharsHtml(c)}
      <datalist id="sv-meus-chars">${(meusChars || []).map((p) => `<option value="${esc(p.nome)}">`).join('')}</datalist>
      <div class="sv-chars-ed">${c.chars.map((x, i) => `<div class="sv-char-ed" data-ci="${i}">
        <input type="text" data-ch="nome" value="${esc(x.nome)}" placeholder="Nome do char" maxlength="30" aria-label="Nome do char" list="sv-meus-chars">
        <select data-ch="vocacao" aria-label="Vocação">${VOCACOES.map(([v, t]) => `<option value="${v}" ${x.vocacao === v ? 'selected' : ''}>${t}</option>`).join('')}</select>
        <input type="text" inputmode="numeric" data-ch="level" value="${x.level || ''}" placeholder="Level" aria-label="Level">
        <input type="text" data-ch="mundo" value="${esc(x.mundo)}" placeholder="Mundo" maxlength="20" aria-label="Mundo">
        <button type="button" class="btn btn-sm" data-acao="tirar-char" data-i="${i}" aria-label="Tirar char">✕</button></div>`).join('')}</div>
      <div class="sv-dlg-rodape"><button type="submit" class="btn btn-primary" data-acao="salvar-cliente">Salvar</button><span class="sv-espaco"></span>
        ${c.id ? `<button type="button" class="btn ${c._apagar ? 'btn-danger' : ''}" data-acao="apagar-cliente">${c._apagar ? `Clique de novo: apaga o cliente${n ? ` e ${n} serviço${n === 1 ? '' : 's'}` : ''}` : 'Excluir cliente'}</button>` : ''}</div>
    </form>`);
  }
  function lerCliente() {
    const c = edCliente, val = (sel) => (dlg.querySelector(sel) || {}).value || '';
    c.nome = val('[data-cl="nome"]').trim(); c.contato = val('[data-cl="contato"]').trim(); c.obs = val('[data-cl="obs"]');
    c.tc_bloco = Number(val('[data-cl="tc_bloco"]').replace(/\D/g, '')) || 0;
    c.reais_bloco = Number(val('[data-cl="reais_bloco"]').replace(',', '.')) || 0;
    dlg.querySelectorAll('.sv-char-ed').forEach((linha) => {
      const x = c.chars[+linha.dataset.ci], v = (k) => linha.querySelector(`[data-ch="${k}"]`).value;
      Object.assign(x, { nome: v('nome').trim(), vocacao: v('vocacao'), level: Number(v('level').replace(/\D/g, '')) || 0, mundo: v('mundo').trim() });
    });
  }
  async function salvarCliente() {
    lerCliente();
    const { _apagar, ...c } = edCliente;
    if (!c.nome) { aviso('Escreva o nome do cliente.', true); return; }
    c.chars = c.chars.filter((x) => x.nome);
    if (!c.id) c.id = novoId();
    const i = D.clientes.findIndex((x) => x.id === c.id);
    if (i >= 0) D.clientes[i] = c; else D.clientes.push(c);
    if (!(await salvar('Cliente salvo.'))) return;
    fechar();
    if (voltarParaServico) editarServico('', { cliente: c.id });
  }

  // ---------- ações ----------
  async function marcar(id, mudar) {
    const s = D.servicos.find((x) => x.id === id);
    if (!s) return;
    mudar(s);
    await salvar();
  }
  async function gerarCodigo() {
    comp.erro = ''; comp.codigo = '';
    const [de, ate] = periodoDe();
    const r = await api().servicos_codigo(comp.cliente, de || '', ate || '', comp.hunts, true);
    if (r && r.ok) comp.codigo = r.codigo; else comp.erro = (r && r.erro) || 'Não consegui gerar o código.';
    render();
  }
  async function verCodigo(texto) {
    texto = String(texto || '').replace(/\s+/g, '');
    const r = await api().servicos_ler_codigo(texto);
    if (!r || !r.ok) { aviso((r && r.erro) || 'Código inválido.', true); return; }
    comp.ver = texto;
    aba = 'compartilhar';
    render();
    const f = root.querySelector('.sv-frame-caixa');
    if (f) f.scrollIntoView({ block: 'start' });
  }

  root.addEventListener('click', async (e) => {
    const abaBtn = e.target.closest('[data-aba]');
    if (abaBtn) { aba = abaBtn.dataset.aba; render(); return; }
    const b = e.target.closest('[data-acao]');
    if (!b || !D) return;
    const id = b.dataset.id, a = b.dataset.acao;
    if (a === 'novo') editarServico('', { ...(b.dataset.data ? { data: b.dataset.data } : {}), ...(b.dataset.cliente ? { cliente: b.dataset.cliente } : {}) });
    else if (a === 'editar') editarServico(id);
    else if (a === 'novo-cliente') editarCliente('');
    else if (a === 'editar-cliente') editarCliente(id);
    else if (a === 'mes') { mesPainel = b.dataset.n === '0' ? hoje().slice(0, 7) : somaMes(mesPainel, +b.dataset.n); render(); }
    else if (a === 'semana') { semana = b.dataset.n === '0' ? segunda(hoje()) : somaDias(semana, +b.dataset.n); render(); }
    else if (a === 'feito') marcar(id, (s) => { s.status = 'feito'; });
    else if (a === 'pago') marcar(id, (s) => { s.pago = true; });
    else if (a === 'ciclo') marcar(id, (s) => {   // agendado → feito (a receber) → pago → agendado
      if (s.status === 'cancelado') { s.status = 'agendado'; s.pago = false; }
      else if (s.status === 'agendado') s.status = 'feito';
      else if (!s.pago) s.pago = true;
      else { s.status = 'agendado'; s.pago = false; }
    });
    else if (a === 'csv') { const r = await api().servicos_exportar_csv(); if (r && r.ok) aviso('Planilha salva.'); else if (r && !r.cancelado) aviso(r.erro || 'Não consegui salvar.', true); }
    else if (a === 'compartilhar') { comp.cliente = b.dataset.cliente; comp.codigo = ''; aba = 'compartilhar'; render(); }
    else if (a === 'ir-abrir') { aba = 'compartilhar'; render(); const c = root.querySelector('#sv-abrir textarea'); if (c) { c.scrollIntoView({ block: 'center' }); c.focus(); } }
    else if (a === 'gerar') gerarCodigo();
    else if (a === 'html' || a === 'pdf') {
      const [de, ate] = periodoDe();
      if (a === 'pdf') { b.disabled = true; b.textContent = 'Gerando PDF…'; }
      const f = a === 'pdf' ? api().servicos_exportar_pdf : api().servicos_exportar_html;
      const r = await f(comp.cliente, de || '', ate || '', comp.hunts, true);
      if (a === 'pdf') { b.disabled = false; b.textContent = '⬇ Salvar PDF'; }
      if (r && r.ok) aviso(a === 'pdf' ? 'PDF salvo: mande o arquivo para o cliente.' : 'HTML salvo: mande o arquivo para o cliente.');
      else if (r && !r.cancelado) { comp.erro = r.erro || 'Não consegui salvar.'; render(); }
    }
    else if (a === 'copiar-codigo') { const ok = await api().copiar(comp.codigo); aviso(ok ? 'Código copiado!' : 'Não consegui copiar.', !ok); }
    else if (a === 'ver-codigo') verCodigo(comp.codigo);
    else if (a === 'abrir-colado') verCodigo(root.querySelector('[data-comp="colado"]').value);
    else if (a === 'fechar-ver') { comp.ver = ''; render(); }
    else if (a === 'salvar-perfil') {
      root.querySelectorAll('[data-perfil]').forEach((i) => { D.perfil[i.dataset.perfil] = i.value; });
      ['horas_bloco', 'tc_bloco', 'reais_bloco'].forEach((k) => { D.perfil[k] = Number(String(D.perfil[k]).replace(',', '.')) || 0; });
      salvar('Preço e Pix salvos.');
    }
  });
  root.addEventListener('change', (e) => {
    const f = e.target.dataset.filtro, c = e.target.dataset.comp;
    if (f) { filtro[f] = e.target.value; render(); }
    else if (c && c !== 'colado') {
      comp[c] = e.target.type === 'checkbox' ? e.target.checked : e.target.value;
      comp.codigo = ''; comp.erro = '';
      if (c !== 'de' && c !== 'ate') render();
    }
  });
  let pixTempo = 0;
  root.addEventListener('input', (e) => {
    if (!e.target.dataset.perfil) return;
    previaPreco();
    clearTimeout(pixTempo); pixTempo = setTimeout(previaPix, 250);
  });

  // o HTML do cliente avisa a altura dele para o iframe crescer junto
  window.addEventListener('message', (e) => {
    const f = root.querySelector('.sv-frame');
    if (!e.data || !f || e.source !== f.contentWindow) return;
    if (e.data.tipo === 'servico-cliente-altura') f.style.height = Math.max(300, Math.min(12000, +e.data.altura || 0) + 8) + 'px';
    if (e.data.tipo === 'servico-cliente-topo') f.scrollIntoView({ block: 'start' });   // abriu os detalhes de uma hunt
  });

  // ----- eventos das janelas (o <dialog> fica fora da página) -----
  document.addEventListener('click', async (e) => {
    if (!dlg || !dlg.contains(e.target)) return;
    const st = e.target.closest('[data-st]');
    if (st && ed) { ed.status = st.dataset.st; dlg.querySelectorAll('[data-st]').forEach((x) => x.classList.toggle('on', x === st)); return; }
    const b = e.target.closest('[data-acao]');
    if (!b) return;
    const a = b.dataset.acao;
    if (a === 'fechar') fechar();
    else if (a === 'salvar-servico') { e.preventDefault(); salvarServico(); }
    else if (a === 'salvar-cliente') { e.preventDefault(); salvarCliente(); }
    else if (a === 'usar-preco') { ed._manual = false; recalcular(); dlg.querySelector('#sv-ed-preco').textContent = 'Valor pelo seu preço.'; b.remove(); }
    else if (a === 'hist') mostrarHistorico();
    else if (a === 'manual') mostrarManual();
    else if (a === 'pegar-hist') {
      const h = dlg.querySelector('#sv-ed-extra')._lista[+b.dataset.i];
      const { personagem, ...hunt } = h;
      ed.hunts.push({ id: novoId(), ...hunt });
      dlg.querySelector('#sv-ed-hunts').innerHTML = huntsEd();
      b.disabled = true; b.lastElementChild.textContent = 'já ligada';
    }
    else if (a === 'add-manual') {
      const v = (k) => dlg.querySelector(`[data-man="${k}"]`).value;
      const hunt = { id: novoId(), origem: 'manual', nome: v('nome').trim() || 'Hunt', data: ed.data || '', minutos: lerTempo(v('tempo')),
        xp: Number(v('xp').replace(/[^\d]/g, '')) || 0, balance: Number(v('balance').replace(/[^\d-]/g, '')) || 0 };
      if (!hunt.minutos && !hunt.xp && !hunt.balance && hunt.nome === 'Hunt') { aviso('Preencha a hunt (ou cole o Hunt Analyser).', true); return; }
      ed.hunts.push(hunt);
      dlg.querySelector('#sv-ed-hunts').innerHTML = huntsEd();
      dlg.querySelector('#sv-ed-extra').innerHTML = '';
    }
    else if (a === 'tirar-hunt') { ed.hunts.splice(+b.dataset.i, 1); dlg.querySelector('#sv-ed-hunts').innerHTML = huntsEd(); }
    else if (a === 'duplicar') {
      const { id, hunts, ...resto } = ed;
      fechar();
      editarServico('', { ...resto, data: somaDias(resto.data, 1), status: 'agendado', pago: false, hunts: [], _manual: resto._manual });
      aviso('Cópia para o dia seguinte: ajuste o dia e salve.');
    }
    else if (a === 'apagar-servico') {
      if (!ed._apagar) { ed._apagar = true; b.classList.add('btn-danger'); b.textContent = 'Clique de novo para excluir'; return; }
      D.servicos = D.servicos.filter((s) => s.id !== ed.id);
      if (await salvar('Serviço excluído.')) fechar();
    }
    else if (a === 'add-char') { lerCliente(); edCliente.chars.push({ id: novoId(), nome: '', vocacao: '', level: 0, mundo: '' }); desenharCliente(); }
    else if (a === 'usar-meu-char') {   // personagem salvo nas Configurações: entra com vocação, level e mundo
      lerCliente();
      const p = (meusChars || [])[+b.dataset.n];
      if (!p) return;
      if (edCliente.chars.some((x) => x.nome.toLowerCase() === p.nome.toLowerCase())) { desenharCliente(); return; }   // já está (digitado)
      const dados = { nome: p.nome, vocacao: vocCodigo(p.vocacao), level: Number(p.level) || 0, mundo: p.mundo || '' };
      const vazio = edCliente.chars.find((x) => !x.nome);
      if (vazio) Object.assign(vazio, dados); else edCliente.chars.push({ id: novoId(), ...dados });
      desenharCliente();
    }
    else if (a === 'tirar-char') { lerCliente(); edCliente.chars.splice(+b.dataset.i, 1); desenharCliente(); }
    else if (a === 'apagar-cliente') {
      if (!edCliente._apagar) { lerCliente(); edCliente._apagar = true; desenharCliente(); return; }
      D.clientes = D.clientes.filter((c) => c.id !== edCliente.id);
      D.servicos = D.servicos.filter((s) => s.cliente !== edCliente.id);
      if (await salvar('Cliente excluído.')) fechar();
    }
  });
  document.addEventListener('input', (e) => {
    if (!dlg || !dlg.contains(e.target) || !ed) return;
    const k = e.target.dataset.ed, m = e.target.dataset.man;
    if (m === 'colar') {
      const r = lerAnalyser(e.target.value);
      if (r.tempo) dlg.querySelector('[data-man="tempo"]').value = r.tempo;
      if (r.xp !== null) dlg.querySelector('[data-man="xp"]').value = r.xp;
      if (r.balance !== null) dlg.querySelector('[data-man="balance"]').value = r.balance;
      return;
    }
    if (!k) return;
    if (k === 'pago') ed.pago = e.target.checked;
    else if (k === 'tc') { ed.tc = Number(e.target.value.replace(/\D/g, '')) || 0; ed._manual = true; dlg.querySelector('#sv-ed-preco').textContent = 'Valor editado à mão.'; }
    else if (k === 'reais') { ed.reais = Number(e.target.value.replace(',', '.')) || 0; ed._manual = true; dlg.querySelector('#sv-ed-preco').textContent = 'Valor editado à mão.'; }
    else if (k === 'horas') { ed.horas = Number(e.target.value.replace(',', '.')) || 0; recalcular(); }
    else if (k === 'inicio' || k === 'fim') { ed[k] = e.target.value; recalcular(); }
    else if (k === 'cliente') {
      ed.cliente = e.target.value; ed.char = (cliente(ed.cliente).chars[0] || {}).id || '';
      if (!ed._manual) Object.assign(ed, sugerido(ed.cliente, ed.horas));
      desenharServico();
    }
    else ed[k] = e.target.value;
  });
  document.addEventListener('change', (e) => {
    if (dlg && dlg.contains(e.target) && ed && e.target.dataset.ed === 'pago') ed.pago = e.target.checked;
    if (dlg && dlg.contains(e.target) && edCliente && e.target.dataset.ch === 'nome') {
      const p = meuChar(e.target.value), linha = e.target.closest('.sv-char-ed');
      if (!p || !linha) return;
      e.target.value = p.nome;   // a grafia certa do tibia.com
      linha.querySelector('[data-ch="vocacao"]').value = vocCodigo(p.vocacao);
      if (p.level) linha.querySelector('[data-ch="level"]').value = p.level;
      if (p.mundo) linha.querySelector('[data-ch="mundo"]').value = p.mundo;
    }
  });

  window.addEventListener('pywebviewready', () => { if (root.classList.contains('shown')) carregar(); });
})();
