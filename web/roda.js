// ---------- roda (Wheel of Destiny): o planner oficial do tibia.com rodando numa caixa isolada ----------
// Cada PC baixa os arquivos do planner (roda.py) e eles rodam num iframe "sandbox" SEM acesso ao app (sem window.pywebview,
// sem os seus arquivos): o iframe só recebe os arquivos e o código, desenha a roda e mostra o resumo dos perks.
// Sem internet / se o planner mudar: a tela cai no plano B (título + código + link para o planner oficial).
// Usa do index.html: api (pywebview) e esc().
let RODA_ARQ = null;       // arquivos do planner (texto), lidos uma vez por sessão (a cópia do PC só troca quando o app sobe a versão; ver roda.py)
const RODA_URL_OFICIAL = 'https://www.tibia.com/community/?subtopic=wheelofdestinyplanner&code=';
// código "W26.…": o formato que o Optimizer gerava (pontos de cada fatia, na ordem da prévia da comunidade). Não abre em
// planner nenhum: a roda é montada no planner oficial a partir dos pontos (W26_OFICIAL = a fatia oficial de cada posição).
const ehRodaNova = (codigo) => /^W26\./.test(codigo || '');
const W26_OFICIAL = [21, 20, 14, 15, 22, 27, 26, 19, 13, 8, 9, 16, 23, 28, 33, 32, 25, 18, 12, 7, 2, 3, 10, 17, 29, 34, 31, 24, 6, 1, 4, 11, 35, 30, 0, 5];
// {vocacao, pontos: [36, pela fatia oficial]} de um código W26; null se não for um W26 válido
function pontosDoW26(codigo) {
  try {
    const d = JSON.parse(atob(codigo.slice(4).replace(/-/g, '+').replace(/_/g, '/')));
    const voc = String(d.vocation || '').toLowerCase();
    if (!['knight', 'paladin', 'sorcerer', 'druid', 'monk'].includes(voc) || !Array.isArray(d.points) || d.points.length !== 36) return null;
    const pontos = Array(36).fill(0);
    d.points.forEach((n, k) => { pontos[W26_OFICIAL[k]] = Math.max(0, Math.min(200, Math.floor(+n) || 0)); });
    return { vocacao: voc, pontos };
  } catch (e) { return null; }
}
const semGraus = (codigo) => String(codigo || '').replace(/~G[0-3]+$/, '');   // o final "~G…" (graus das gemas) só o app entende
const linkRoda = (codigo) => RODA_URL_OFICIAL + encodeURIComponent(semGraus(codigo));

const RODA_IFRAME_HTML = `<!doctype html><html><head><meta charset="utf-8"><style>
  html, body { margin: 0; background: #14171c; color: #e8e4d9; font: 13px/1.45 Arial, Helvetica, sans-serif; }
  body { padding: 6px 8px 10px; }
  .hide { display: none !important; }
  #wod-canvas { display: block; width: 522px; height: 522px; max-width: none; margin: 6px auto; }  /* sem esticar: o planner calcula o clique assumindo tamanho real */
  .cabecalho { display: flex; gap: 16px; flex-wrap: wrap; align-items: center; padding: 4px 0 6px; }
  input[type=text] { background: #1c2027; color: #e8e4d9; border: 1px solid #555; border-radius: 4px; padding: 2px 4px; width: 54px; }
  .oculto-leitura { display: none !important; }
  .editor-vocacao { display: flex; gap: 12px; flex-wrap: wrap; }
  .editor-vocacao label { text-transform: capitalize; cursor: pointer; }
  body.leitura #vocacoes, body.leitura #painel-selecao { display: none !important; }   /* só ver: sem editar a roda */
  .PerkWrapper { margin: 0 0 8px; } .Bold { font-weight: bold; margin-bottom: 2px; }
  .SkillValue, .LargePerkValue, .ModEffectValue, .VesselValue { color: #cfcabd; }
  .LargePerkName { font-weight: bold; color: #f5b301; }
  .SkillPercentage { position: relative; height: 18px; background: #2a303b; border: 1px solid #555; border-radius: 4px; overflow: hidden; margin-bottom: 8px; }
  .PercentageBar { position: absolute; left: 0; top: 0; bottom: 0; width: 0; background: #a8741a; }
  .SkillPercentage .Text { position: relative; text-align: center; line-height: 18px; font-size: 12px; }
  .SmallButtonRow { display: flex; gap: 6px; flex-wrap: wrap; margin-top: 6px; }
  .SmallButtonRow input[type=button] { background: #2a303b; color: #e8e4d9; border: 1px solid #666; border-radius: 4px; padding: 4px 10px; cursor: pointer; }
  .SmallButtonRow input[type=button]:hover { border-color: #f5b301; }
  .GemWrapper, .VesselWrapper { margin-bottom: 8px; }
  /* vessels (roda do update de inverno): o planner monta uma caixa por vessel, com as gemas encaixadas; travado = apagado */
  #wod-vessels-box { display: flex; flex-wrap: wrap; gap: 4px; }
  .VesselContainer { display: flex; flex-direction: column; align-items: center; gap: 2px; padding: 3px; border: 1px solid #3a4150; border-radius: 6px; background: #20252e; cursor: pointer; }
  .VesselContainer:hover { border-color: #f5b301; }
  .VesselContainer.Locked { opacity: .5; }
  .VesselModsDisplay { display: flex; gap: 2px; }
  .ModIcon { background-repeat: no-repeat; }
  .VesselModsDisplay .ModIcon { position: relative; }
  /* grau de cada mod (I a IV) no canto do ícone, na caixa dos vessels */
  .GrauSelo { position: absolute; right: -3px; bottom: -4px; font: bold 9px/1 Arial, sans-serif; color: #ffd36b; pointer-events: none;
    text-shadow: 0 0 2px #000, 0 0 2px #000, 0 0 2px #000; }
  .GemModsWrapper { display: grid; gap: 4px; }
  .GemDropdownWrapper { display: flex; gap: 4px; }
  .GemDropdownWrapper select.GemDropdown { flex: 1; min-width: 0; width: 100%; }
  .GemDropdownWrapper select.GrauMod { flex: none; width: auto; }
  .ModEffectWrapper { display: flex; gap: 6px; align-items: center; min-height: 18px; margin-bottom: 4px; }
  .ModGrades { display: none; }   /* o planner mostra sempre grau IV; o grau de verdade fica no seletor e no selo de cada mod */
  /* ícones recortados de uma folha: o planner define o tamanho e desloca a imagem; o recorte (overflow) vem do CSS do site */
  #wod-selection-box [id$="-icon"], #wod-information-box [id$="-icon"] { overflow: hidden; flex: none; }
  #wod-selection-box [id$="-icon"] img, #wod-information-box [id$="-icon"] img { max-width: none; display: block; }
  .painel { border: 1px solid #3a4150; border-radius: 8px; padding: 6px 10px; margin: 6px 0; background: #1a1e25; }
  .painel h4 { margin: 0 0 4px; font-size: 13px; color: #f5b301; }
  table { border-collapse: collapse; width: 100%; } td { padding: 1px 4px; vertical-align: top; } td:last-child { text-align: right; white-space: nowrap; }
  .nota { color: #9aa1b0; font-size: 11px; }
  .popup-dica { position: fixed; z-index: 9999; max-width: 300px; background: #0b0d12; border: 2px solid #e7b73c; border-radius: 8px; padding: 8px 10px;
    font-size: 12px; line-height: 1.4; color: #e8eaf0; box-shadow: 0 4px 14px rgba(0,0,0,.65); pointer-events: none; }
  .popup-dica b { color: #e7b73c; display: block; margin-bottom: 3px; }
  /* duas colunas: o desenho (522 px, tamanho real) à esquerda; seleção/gemas, informação e resumos à direita */
  #wod-wrapper { display: grid; grid-template-columns: 540px minmax(300px, 1fr); gap: 14px; align-items: start; }
  .col-info { min-width: 0; }
  .resumos { display: grid; grid-template-columns: repeat(auto-fit, minmax(270px, 1fr)); gap: 8px; }
  .resumos .painel, .col-info .painel { margin: 0 0 8px; }
  .painel:empty { display: none; }
  select { background: #1c2027; color: #e8e4d9; border: 1px solid #555; border-radius: 4px; padding: 3px 4px; max-width: 100%; }
  select:disabled { opacity: .45; }
  @media (max-width: 920px) { #wod-wrapper { display: block; } .resumos { grid-template-columns: 1fr; } }
  /* só o desenho (a roda calculada pelo Optimizer): a roda e, embaixo, a informação da fatia sob o mouse */
  body.so-roda #wod-wrapper { display: block; }
  body.so-roda .cabecalho, body.so-roda #painel-vessels, body.so-roda #painel-selecao, body.so-roda .resumos,
  body.so-roda #wod-summary-note { display: none !important; }
</style></head><body>
<p id="wod-warning" class="nota">Carregando a roda...</p>
<div id="wod-wrapper" class="hide">
  <div class="col-roda">
    <div class="cabecalho">
      <span id="vocacoes" class="editor-vocacao"></span>
      <span>Pontos de promoção: <span id="wod-reqpoints">0</span> / <input id="wod-limitpoints" type="text" maxlength="4" inputmode="numeric"></span>
    </div>
    <canvas id="wod-canvas" width="522" height="522"></canvas>
    <div class="painel" id="painel-vessels"><h4>Vessels e gemas</h4><div id="wod-vessels-box"></div></div>
  </div>
  <div class="col-info">
    <div class="painel" id="painel-selecao"><h4>Seleção</h4><div id="wod-selection-box"></div></div>
    <div class="painel" id="painel-info"><h4>Informação</h4><div id="wod-information-box"></div></div>
    <div class="resumos">
      <div class="painel"><h4 id="wod-dedication-perks-header"></h4><div id="wod-dedication-perks"></div></div>
      <div class="painel"><h4 id="wod-conviction-perks-header"></h4><div id="wod-conviction-perks"></div></div>
      <div class="painel"><h4 id="wod-revelation-perks-header"></h4><div id="wod-revelation-perks"></div></div>
      <div class="painel"><h4 id="wod-gem-perks-header"></h4><div id="wod-gem-perks"></div></div>
    </div>
    <p id="wod-summary-note" class="nota"></p>
  </div>
  <div class="oculto-leitura">
    <span id="wod-code-mobile"></span><span id="wod-code"></span>
    <button id="wod-code-copy"></button><button id="wod-code-url"></button><button id="wod-code-copy-mobile"></button><button id="wod-code-url-mobile"></button>
    <input id="wod-code-input" type="text"><button id="wod-code-import"></button><button id="wod-code-reset"></button><span id="wod-code-invalid"></span>
    <input id="wod-code-input-mobile" type="text"><button id="wod-code-import-mobile"></button><button id="wod-code-reset-mobile"></button><span id="wod-code-invalid-mobile"></span>
  </div>
</div>
<script>
  // o que o planner espera encontrar na página do tibia.com
  var JS_DIR_IMAGES = 'https://static.tibia.com/images/';
  function CopyTextOfElement() {}
  // popup simples dos "?" (no tibia.com é o HelperDiv): título e texto aparecem ao passar o mouse e somem ao sair
  var popupDica = null;
  function DeactivateHelperDiv() { if (popupDica) { popupDica.remove(); popupDica = null; } }
  function ActivateHelperDiv(el, titulo, texto) {
    DeactivateHelperDiv();
    if (!titulo && !texto) return;
    popupDica = document.createElement('div');
    popupDica.className = 'popup-dica';
    popupDica.innerHTML = (titulo ? '<b>' + titulo + '</b>' : '') + (texto ? '<div>' + texto + '</div>' : '');
    document.body.appendChild(popupDica);
    var alvo = el && el[0] ? el[0] : el;   // o planner passa um objeto jQuery
    var r = alvo.getBoundingClientRect(), w = popupDica.offsetWidth, h = popupDica.offsetHeight, vw = document.documentElement.clientWidth;
    popupDica.style.left = Math.min(Math.max(8, r.left + r.width / 2 - w / 2), Math.max(8, vw - w - 8)) + 'px';
    popupDica.style.top = ((r.bottom + 6 + h > window.innerHeight && r.top - h - 6 > 0) ? r.top - h - 6 : r.bottom + 6) + 'px';
  }
  // 1 -> I, 4 -> IV, 12 -> XII (o planner usa para escrever os níveis dos perks)
  function toRomanNumeral(n) {
    if (isNaN(n) || n < 0 || parseInt(n) !== n) return n;
    var d = String(+n).split(''), k = ['', 'C', 'CC', 'CCC', 'CD', 'D', 'DC', 'DCC', 'DCCC', 'CM', '', 'X', 'XX', 'XXX', 'XL', 'L', 'LX', 'LXX', 'LXXX', 'XC',
      '', 'I', 'II', 'III', 'IV', 'V', 'VI', 'VII', 'VIII', 'IX'], r = '', i = 3;
    while (i--) r = (k[+d.pop() + (i * 10)] || '') + r;
    return Array(+d.join('') + 1).join('M') + r;
  }
  history.replaceState = function () {};
  function alturaConteudo() { return Math.ceil(document.body.getBoundingClientRect().height) + 16; }
  // Seleção e Informação: o planner espera esta estrutura pronta (ids com o nome da caixa) e só mostra/esconde e preenche.
  function montarPainel(p, comSelecao) {
    var perk = function (k, t) { return '<div id="' + p + '-' + k + '-wrapper" class="PerkWrapper"><div id="' + p + '-' + k + '-header" class="Bold">' + t + '</div><div id="' + p + '-' + k + '-value" class="SkillValue"></div></div>'; };
    var mod = function (n) {
      var grauMod = '<select class="GrauMod hide" data-mod="' + (n - 1) + '" title="Grau deste mod (Fragment Workshop)">'
        + ROMANOS.map(function (r, g) { return '<option value="' + g + '">Grau ' + r + '</option>'; }).join('') + '</select>';
      return '<div class="GemDropdownWrapper">' + (comSelecao ? '<select name="' + p + '-gem-mod' + n + '-dropdown" class="GemDropdown"></select>' + grauMod : '') + '</div>'
        + '<div class="ModEffectWrapper"><div class="ModEffectIconWrapper"><div id="' + p + '-gem-mod' + n + '-icon"></div></div><div id="' + p + '-gem-mod' + n + '" class="ModEffectValue"></div></div>';
    };
    var grau = function (n) { return '<img id="' + p + '-gem-modgrades-' + n + '" class="hide" src="https://static.tibia.com/images/community/wheelofdestiny/icon_modgrade4.png">'; };
    var botoes = '<div id="' + p + '-buttons" class="SmallButtonRow"><input type="button" id="wod-maxminus-button" value="− Max"><input type="button" id="wod-minus-button" value="− 1">'
      + '<input type="button" id="wod-plus-button" value="+ 1"><input type="button" id="wod-maxplus-button" value="+ Max"></div>';
    return '<div id="' + p + '-bar" class="SkillPercentage hide"><span id="' + p + '-bar-filling" class="PercentageBar"></span><div id="' + p + '-bar-text" class="Text">0/100</div></div>'
      + '<div id="' + p + '-empty" class="nota">' + (comSelecao ? 'Selecione uma fatia ou um encaixe de gema.' : 'Passe o mouse sobre uma fatia.') + '</div>'
      + '<div id="' + p + '-medium" class="hide">' + perk('dedication', 'Dedication Perk') + perk('conviction', 'Conviction Perk')
        + (comSelecao ? botoes : '<div id="' + p + '-fillinfo" class="nota"></div>') + '</div>'
      + '<div id="' + p + '-large" class="hide"><div id="' + p + '-revelation-wrapper" class="PerkWrapper"><div id="' + p + '-revelation-header" class="Bold">Revelation Perk</div>'
        + '<div id="' + p + '-revelation-icon"></div><div id="' + p + '-revelation-name" class="LargePerkName"></div><div id="' + p + '-revelation-description" class="LargePerkValue"></div></div></div>'
      + '<div id="' + p + '-socket" class="hide"><div id="' + p + '-gem-wrapper" class="GemWrapper"><div id="' + p + '-gem-modgrades" class="ModGrades">' + grau(1) + grau(2) + grau(3) + '</div>'
        + '<div id="' + p + '-gem-name" class="Bold">Gem</div><div id="' + p + '-gem-mod-wrapper" class="GemModsWrapper">' + mod(1) + mod(2) + mod(3) + '</div></div>'
        + '<div id="' + p + '-vessel-wrapper" class="VesselWrapper"><div id="' + p + '-vessel-header" class="Bold">Vessel</div><div id="' + p + '-vessel-value" class="VesselValue"></div></div></div>';
  }
  function avisar(o) { parent.postMessage(Object.assign({ fonte: 'roda' }, o), '*'); }
  window.onerror = function (m) { avisar({ tipo: 'erro', msg: String(m) }); };
  function injetar(texto) { var s = document.createElement('script'); s.text = texto; document.head.appendChild(s); }

  // ---------- graus das gemas: o planner do tibia.com calcula todo mod no grau IV; aqui cada mod tem o grau de verdade ----------
  // GRAUS[vessel] = [grau do mod 1, do mod 2, do supremo] (0 = I ... 3 = IV; o vessel é a posição dele, 0 a 7). O motor do planner
  // continua dando os números do grau IV e eles são refeitos pela tabela de graus que vem no próprio strings.json
  // (BasicModConfig e SupremeModInfos[].EffectInfo). O código ganha "~G" + 3 dígitos por vessel quando algum grau não é IV:
  // o planner e o app aceitam o "~", e é a troca do código que faz o planner refazer o resumo.
  var STR = null, GRAUS = {}, VESSELS = [], VESSEL_SEL = null, VESSEL_SOB = null, ROMANOS = ['I', 'II', 'III', 'IV'], VOC = 'knight';
  function grauDe(i, n) { var g = GRAUS[i]; return g && g[n] >= 0 && g[n] <= 3 ? g[n] : 3; }
  function numeroDe(t) { var m = String(t == null ? '' : t).match(/[+-]?[0-9]+(?:[.][0-9]+)?/); return m ? parseFloat(m[0]) : null; }
  function momentumDe(t) { var m = String(t == null ? '' : t).match(/([+-]?[0-9]+(?:[.][0-9]+)?)% Momentum/); return m ? parseFloat(m[1]) : 0; }
  function arred(x) { return Math.round(x * 10000) / 10000; }
  function vetor(l) { return { size: function () { return l.length; }, get: function (i) { return l[i]; }, delete: function () {} }; }
  function listaDe(v) { var l = []; if (v && v.size) for (var i = 0; i < v.size(); i++) l.push(v.get(i)); return l; }
  // "K…~G300" -> {base: "K…", graus: {0: [3, 0, 0]}}
  function separarGraus(codigo) {
    var m = /^(.*)~G([0-3]+)$/.exec(codigo || '');
    if (!m) return { base: codigo, graus: {} };
    var g = {};
    for (var i = 0; i * 3 < m[2].length; i++) g[i] = [0, 1, 2].map(function (n) { var c = m[2].charAt(i * 3 + n); return c === '' ? 3 : +c; });
    return { base: m[1], graus: g };
  }
  // o final do código com os graus (só dos mods que existem; tudo IV = sem final)
  function sufixoGraus(vessels) {
    var s = vessels.map(function (b, i) {
      return [b.keyBasicMod1, b.keyBasicMod2, b.keySupremeMod].map(function (k, n) { return k >= 0 ? grauDe(i, n) : 3; }).join('');
    }).join('').replace(/(333)+$/, '');
    return s ? '~G' + s : '';
  }
  // quanto o efeito vale no grau g, em relação ao grau IV (o motor só sabe o IV)
  function razaoBasico(voc, chave, efeito, g) {
    var e = ((STR && STR.BasicModConfig[String(chave)]) || []).filter(function (x) { return String(x.EffectId) === String(efeito); })[0];
    var t = e && e[voc], a = t ? numeroDe(t[g]) : null, b = t ? numeroDe(t[3]) : null;
    return a != null && b ? a / b : 1;
  }
  function razaoSupremo(chave, g) {
    var s = STR && STR.SupremeModInfos[String(chave)], a = s ? numeroDe(s.EffectInfo[g]) : null, b = s ? numeroDe(s.EffectInfo[3]) : null;
    return a != null && b ? a / b : 1;
  }
  function momentumSupremo(chave, g) { var s = STR && STR.SupremeModInfos[String(chave)]; return s ? momentumDe(s.EffectInfo[g]) : 0; }
  // troca, no motor do planner, o que ele devolve sobre as gemas pelos valores nos graus escolhidos
  function corrigirMotor(Mod) {
    var P = Mod && Mod.SkillwheelPlanner && Mod.SkillwheelPlanner.prototype;
    if (!P || P.__graus || !P.getVesselParameters) return;
    P.__graus = true;
    var orig = { vessels: P.getVesselParameters, basicos: P.getGemsBasicModEffectSummary, supremos: P.getGemsSupremeModSummary,
      momentum: P.getVesselsMomentumBonus, codigo: P.getCode, ler: P.updateByCode };
    var vocDo = function (p) {
      var v = p.getVocation(), nomes = ['Knight', 'Druid', 'Sorcerer', 'Paladin', 'Monk'];
      for (var i = 0; i < nomes.length; i++) { var e = Mod.EActiveVocation[nomes[i]]; if (e === v || (e && v && e.value === v.value)) return nomes[i].toLowerCase(); }
      return 'knight';
    };
    // os vessels como o motor dá (grau IV), com os efeitos dos dois mods básicos em listas
    var noIV = function (p) { return listaDe(orig.vessels.call(p)).map(function (b) { return { b: b, m: [listaDe(b.valueBasicMod1), listaDe(b.valueBasicMod2)] }; }); };
    P.getVesselParameters = function () {
      var voc = vocDo(this);
      var saida = noIV(this).map(function (v, i) {
        ['valueBasicMod1', 'valueBasicMod2'].forEach(function (campo, n) {
          var chave = n ? v.b.keyBasicMod2 : v.b.keyBasicMod1;
          v.b[campo] = vetor(v.m[n].map(function (ef) { return Object.assign({}, ef, { value: arred(ef.value * razaoBasico(voc, chave, ef.id, grauDe(i, n))) }); }));
        });
        return v.b;
      });
      VOC = voc;
      VESSELS = saida.map(function (b) { return { liberado: !!b.isUnlocked, k: [b.keyBasicMod1, b.keyBasicMod2, b.keySupremeMod] }; });
      return vetor(saida);
    };
    P.getGemsBasicModEffectSummary = function () {
      var voc = vocDo(this), dif = {};   // o que muda em cada efeito, somando os vessels liberados (travado não conta no motor)
      noIV(this).forEach(function (v, i) {
        if (!v.b.isUnlocked) return;
        [v.b.keyBasicMod1, v.b.keyBasicMod2].forEach(function (chave, n) {
          if (chave < 0) return;
          v.m[n].forEach(function (ef) { dif[ef.id] = (dif[ef.id] || 0) + ef.value * (razaoBasico(voc, chave, ef.id, grauDe(i, n)) - 1); });
        });
      });
      return vetor(listaDe(orig.basicos.call(this)).map(function (s) { return Object.assign({}, s, { value: arred(s.value + (dif[s.id] || 0)) }); }));
    };
    P.getGemsSupremeModSummary = function () {
      var soma = {}, conta = {};
      noIV(this).forEach(function (v, i) {
        var k = v.b.keySupremeMod;
        if (!v.b.isUnlocked || k < 0) return;
        soma[k] = (soma[k] || 0) + razaoSupremo(k, grauDe(i, 2));
        conta[k] = (conta[k] || 0) + 1;
      });
      return vetor(listaDe(orig.supremos.call(this)).map(function (s) {
        return conta[s.id] ? Object.assign({}, s, { value: arred(s.value * soma[s.id] / conta[s.id]) }) : s;
      }));
    };
    // Momentum vem dos augments de cooldown: cada grau acima do I soma +0,33%
    P.getVesselsMomentumBonus = function () {
      var m = orig.momentum.call(this), iv = 0, agora = 0;
      noIV(this).forEach(function (v, i) {
        var k = v.b.keySupremeMod;
        if (!v.b.isUnlocked || k < 0) return;
        iv += momentumSupremo(k, 3);
        agora += momentumSupremo(k, grauDe(i, 2));
      });
      return iv > 0 ? arred(m * agora / iv) : m;
    };
    P.getCode = function () { var c = orig.codigo.call(this); return c ? c + sufixoGraus(noIV(this).map(function (v) { return v.b; })) : c; };
    P.updateByCode = function (codigo) { var sep = separarGraus(String(codigo || '')); GRAUS = sep.graus; return orig.ler.call(this, sep.base); };
  }
  function envolverMotor() {
    var criar = window.createModule;
    if (typeof criar !== 'function' || criar.__graus) return;
    window.createModule = function () { return criar.apply(this, arguments).then(function (Mod) { corrigirMotor(Mod); return Mod; }); };
    window.createModule.__graus = true;
  }
  // a tela do planner, depois que ele desenha: seletores de grau do vessel escolhido, texto do mod supremo e selos dos vessels
  function corrigirSupremo(caixa, i) {
    var el = document.getElementById(caixa + '-gem-mod3'), v = i != null ? VESSELS[i] : null;
    if (!el || !v || v.k[2] < 0 || !STR) return;
    var s = STR.SupremeModInfos[String(v.k[2])], g = grauDe(i, 2);
    if (!s || g === 3 || s.EffectInfo[3] === s.EffectInfo[g]) return;
    var de = s.EffectInfo[3], para = s.EffectInfo[g], w = document.createTreeWalker(el, NodeFilter.SHOW_TEXT), no;
    while ((no = w.nextNode())) if (no.nodeValue.indexOf(de) >= 0) no.nodeValue = no.nodeValue.split(de).join(para);
  }
  // as opções das listas de mods do vessel escolhido, no grau dele (o planner escreve o valor do grau IV)
  function textoBasico(k, g) {
    var nomes = STR.BasicModEffectInfos || {};
    return (STR.BasicModConfig[String(k)] || []).map(function (e) {
      var t = e[VOC], nome = String((nomes[e.EffectId] || {}).Name || '').split('|')[0];
      return t && t[g] ? t[g] + ' ' + nome : '';
    }).filter(Boolean).join(' / ');
  }
  function textoSupremo(k, g) {
    var s = STR.SupremeModInfos[String(k)];
    if (!s || !s.EffectInfo[g]) return '';
    var nome = String(s.Name || '').split('|');
    return (nome[1] || nome[0]) ? (nome[1] || nome[0]) + ' (' + s.EffectInfo[g] + ')' : s.EffectInfo[g];
  }
  function corrigirOpcoes() {
    if (VESSEL_SEL == null || !STR) return;
    [1, 2, 3].forEach(function (n) {
      var sel = document.querySelector('select[name="wod-selection-box-gem-mod' + n + '-dropdown"]'), g = grauDe(VESSEL_SEL, n - 1);
      if (!sel || g === 3) return;
      Array.prototype.forEach.call(sel.options, function (o) {
        var k = parseInt(o.value, 10), t = k >= 0 ? (n < 3 ? textoBasico(k, g) : textoSupremo(k, g)) : '';
        if (t && o.textContent !== t) o.textContent = t;
      });
    });
  }
  function ajustarTela() {
    corrigirOpcoes();
    var v = VESSEL_SEL != null ? VESSELS[VESSEL_SEL] : null;
    Array.prototype.forEach.call(document.querySelectorAll('#wod-selection-box .GrauMod'), function (s) {
      var n = +s.getAttribute('data-mod'), tem = !!(v && v.k[n] >= 0);
      if (s.classList.contains('hide') === tem) s.classList.toggle('hide', !tem);
      if (tem && s.value !== String(grauDe(VESSEL_SEL, n))) s.value = String(grauDe(VESSEL_SEL, n));
    });
    corrigirSupremo('wod-selection-box', VESSEL_SEL);
    corrigirSupremo('wod-information-box', VESSEL_SOB);
    Array.prototype.forEach.call(document.querySelectorAll('#wod-vessels-box .VesselContainer'), function (c, i) {
      var vs = VESSELS[i];
      Array.prototype.forEach.call(c.querySelectorAll('.VesselModsDisplay > .ModIcon'), function (ic, n) {
        var txt = vs && vs.k[n] >= 0 ? ROMANOS[grauDe(i, n)] : '', selo = ic.querySelector('.GrauSelo');
        if (!txt) { if (selo) selo.remove(); return; }
        if (!selo) { selo = document.createElement('span'); selo.className = 'GrauSelo'; ic.appendChild(selo); }
        if (selo.textContent !== txt) selo.textContent = txt;
      });
    });
  }
  function ligarGraus() {
    var caixa = document.getElementById('wod-vessels-box'), agendado = false;
    var indice = function (e) { var c = e.target.closest ? e.target.closest('.VesselContainer') : null; return c ? Array.prototype.indexOf.call(c.parentNode.children, c) : null; };
    // na captura: o planner troca a caixa dos vessels a cada clique
    caixa.addEventListener('click', function (e) { var i = indice(e); if (i != null) VESSEL_SEL = i; }, true);
    caixa.addEventListener('mousemove', function (e) { VESSEL_SOB = indice(e); }, true);
    caixa.addEventListener('mouseleave', function () { VESSEL_SOB = null; });
    document.getElementById('wod-selection-box').addEventListener('change', function (e) {
      if (!e.target.classList.contains('GrauMod') || VESSEL_SEL == null) return;
      var g = (GRAUS[VESSEL_SEL] || [3, 3, 3]).slice();
      g[+e.target.getAttribute('data-mod')] = +e.target.value;
      GRAUS[VESSEL_SEL] = g;
      // o planner só refaz os números quando algo muda: o mod 1 "muda" para ele mesmo e o código novo (com os graus) refaz tudo
      var s = document.querySelector('select[name="wod-selection-box-gem-mod1-dropdown"]');
      if (s) s.dispatchEvent(new Event('change', { bubbles: true }));
    });
    new MutationObserver(function () {
      if (agendado) return;
      agendado = true;
      setTimeout(function () { agendado = false; ajustarTela(); }, 0);
    }).observe(document.getElementById('wod-wrapper'), { childList: true, subtree: true, characterData: true });
    ajustarTela();
  }
  // monta a roda pelos pontos de cada fatia (a do Optimizer): um motor do planner à parte recebe os pontos de dentro para fora
  // (a fatia só aceita pontos depois de liberada por uma vizinha cheia) e devolve o código, que o planner da tela importa
  function montarPelosPontos(m, depois) {
    createModule().then(function (Mod) {
      var nome = m.vocacao.charAt(0).toUpperCase() + m.vocacao.slice(1);
      var p = new Mod.SkillwheelPlanner(Mod.EActiveVocation[nome]), falta = m.pontos.slice(), andou = true;
      while (andou) {
        andou = false;
        var sk = p.getSkillParameters();
        for (var i = 0; i < sk.size(); i++) {
          var f = sk.get(i), n = f.id.value;   // f.id é a fatia (enum do motor); .value é o número dela (0 a 35)
          if (f.unlocked && falta[n] > 0) { p.addToSkill(f.id, falta[n]); falta[n] = 0; andou = true; }
        }
        if (sk.delete) sk.delete();
      }
      var codigo = p.getCode(), sobrou = falta.reduce(function (a, b) { return a + b; }, 0);
      p.delete();
      if (sobrou) avisar({ tipo: 'aviso', texto: sobrou + ' pontos ficaram de fora da roda: fatias sem caminho até o centro.' });
      document.getElementById('wod-code-input').value = codigo;
      document.getElementById('wod-code-import').click();
      depois();
    }).catch(function (err) { avisar({ tipo: 'erro', msg: 'não consegui montar a roda (' + (err && err.message || err) + ')' }); });
  }
  // o desenho da roda para a extensão da Twitch: um motor do planner à parte lê o código (com os graus) e devolve, fatia por fatia
  // (QTL0..QTL8, QTR, QBL, QBR), [pontos, máximo, liberada, ícone do meio, ícone pequeno] e, canto por canto (TL, TR, BL, BR),
  // [nível, preenchimento em milésimos, ícone grande]. O ícone do meio de uma revelação já vem somado ao do canto dela.
  var motorDesenho = null, NOMES_FATIAS = [];
  ['QTL', 'QTR', 'QBL', 'QBR'].forEach(function (q) { for (var i = 0; i < 9; i++) NOMES_FATIAS.push(q + i); });
  function lerDesenho(codigo) {
    motorDesenho = motorDesenho || createModule();
    return motorDesenho.then(function (Mod) {
      var p = new Mod.SkillwheelPlanner(Mod.EActiveVocation.Knight);
      try {
        if (p.updateByCode(codigo) < 0) return null;
        var cantos = {}, cs = p.getCornerParameters(), fatias = {}, sk = p.getSkillParameters(), i;
        for (i = 0; i < cs.size(); i++) { var c = cs.get(i); cantos[c.id.value] = c; }
        for (i = 0; i < sk.size(); i++) { var f = sk.get(i); fatias[f.id.value] = f; }
        if (cs.delete) cs.delete();
        if (sk.delete) sk.delete();
        var revelacao = Mod.EMediumPerkCategory.RevelationMastery.value;
        return {
          f: NOMES_FATIAS.map(function (n) {
            var f = fatias[Mod.EGridTile[n].value];
            if (!f) return [0, 0, 0, 0, 0];
            var icone = f.mediumPerkId, canto = cantos[f.quarter.value];
            if (f.mediumPerkCategory.value === revelacao && canto) icone += canto.largePerkId;
            return [f.currentSkillPoints, f.maxSkillPoints, f.unlocked ? 1 : 0, icone, f.smallPerkId];
          }),
          c: ['TL', 'TR', 'BL', 'BR'].map(function (n) {
            var c = cantos[Mod.EQuarter[n].value];
            return c ? [c.level, Math.round(c.fillPercent * 1000), c.largePerkId] : [0, 0, 0];
          }),
          // vessel por vessel: [liberado, nível (0 lesser, 1 regular, 2 greater), moldura, gema + 1 (0 = vazio),
          // mod 1 + 1, mod 2 + 1, supremo + 1 (0 = sem mod), grau do mod 1, do mod 2, do supremo (0 = I ... 3 = IV)]
          v: listaDe(p.getVesselParameters()).map(function (b, i) {
            return [b.isUnlocked ? 1 : 0, b.vesselLevel, b.socketBezelImgId, b.hasGem ? b.gemImgId + 1 : 0,
              b.keyBasicMod1 + 1, b.keyBasicMod2 + 1, b.keySupremeMod + 1, grauDe(i, 0), grauDe(i, 1), grauDe(i, 2)];
          })
        };
      } finally { p.delete(); }
    }).catch(function () { return null; });
  }
  window.addEventListener('message', function (e) {
    var d = e.data;
    if (!d || d.tipo !== 'iniciar') return;
    try {
      var vocs = '';
      ['knight', 'druid', 'sorcerer', 'paladin', 'monk'].forEach(function (v) {
        vocs += '<label for="wod-vocation_' + v + '"><input id="wod-vocation_' + v + '" type="radio" name="wod-vocation" value="' + v + '">' + v + '</label>';
      });
      document.getElementById('vocacoes').innerHTML = vocs;
      document.getElementById('wod-selection-box').innerHTML = montarPainel('wod-selection-box', true);
      document.getElementById('wod-information-box').innerHTML = montarPainel('wod-information-box', false);
      if (!d.editavel) document.body.classList.add('leitura');   // só ver: esconde a vocação e a Seleção (botões, gemas)
      if (d.soRoda) document.body.classList.add('so-roda');
      try { STR = JSON.parse(d.strings); } catch (e) { STR = null; }
      injetar(d.jquery); injetar(d.skillgrid);
      if (STR && STR.BasicModConfig && STR.SupremeModInfos) envolverMotor();   // sem a tabela de graus fica tudo no IV, como no tibia.com
      injetar(d.planner);
      var textos = 'data:application/json;charset=utf-8;base64,' + btoa(unescape(encodeURIComponent(d.strings)));
      runWodPlanner(textos, { warning: 'wod-warning', wrapper: 'wod-wrapper', vocationRadio: 'wod-vocation', reqPoints: 'wod-reqpoints', limitPoints: 'wod-limitpoints',
        code: 'wod-code', codeCopy: 'wod-code-copy', codeUrl: 'wod-code-url', codeImport: 'wod-code-import', codeReset: 'wod-code-reset', codeInput: 'wod-code-input',
        codeInvalid: 'wod-code-invalid', codeMobile: 'wod-code-mobile', codeCopyMobile: 'wod-code-copy-mobile', codeUrlMobile: 'wod-code-url-mobile',
        codeImportMobile: 'wod-code-import-mobile', codeResetMobile: 'wod-code-reset-mobile', codeInputMobile: 'wod-code-input-mobile', codeInvalidMobile: 'wod-code-invalid-mobile',
        vesselsBox: 'wod-vessels-box', selectionBox: 'wod-selection-box', maxMinus: 'wod-maxminus-button', minus: 'wod-minus-button', maxPlus: 'wod-maxplus-button', plus: 'wod-plus-button',
        infoBox: 'wod-information-box', canvas: 'wod-canvas', dedicationPerks: 'wod-dedication-perks', convictionPerks: 'wod-conviction-perks',
        revelationPerks: 'wod-revelation-perks', gemPerks: 'wod-gem-perks', summaryNote: 'wod-summary-note' });
      var tentativas = 0, espera = setInterval(function () {
        tentativas++;
        var pronto = !document.getElementById('wod-wrapper').classList.contains('hide');
        if (pronto) {
          clearInterval(espera);
          ligarGraus();
          if (!d.montar && d.codigo) {   // sem código: o planner começa vazio (o tibia.com converte sozinho um código de antes do update)
            document.getElementById('wod-code-input').value = d.codigo;
            document.getElementById('wod-code-import').click();
          }
          // lê os 4 painéis de resumo do planner (Dedication, Conviction, Revelation e Gems) para o Combat Stats
          var lerResumo = function () {
            return ['dedication', 'conviction', 'revelation', 'gem'].map(function (k) {
              var t = document.getElementById('wod-' + k + '-perks-header'), c = document.getElementById('wod-' + k + '-perks');
              var linhas = [];   // um item por elemento-folha (nome e valor vêm em elementos separados)
              if (c) {
                var folhas = c.querySelectorAll('*');
                for (var i = 0; i < folhas.length; i++) {
                  if (folhas[i].children.length === 0) { var tx = (folhas[i].textContent || '').trim(); if (tx) linhas.push(tx); }
                }
                if (!folhas.length && (c.textContent || '').trim()) linhas.push(c.textContent.trim());
              }
              return { titulo: (t ? t.innerText : k).trim(), linhas: linhas };
            });
          };
          var ultimo = '';   // avisa o app do código atual sempre que ele muda (montar/editar a roda); montando pelos pontos, só depois de montada
          var acompanhar = function () {
            setInterval(function () {
              var c = (document.getElementById('wod-code').textContent || document.getElementById('wod-code-mobile').textContent || '').trim();
              if (c && c !== ultimo) {
                ultimo = c;
                avisar({ tipo: 'codigo', codigo: c });
                setTimeout(function () {
                  var secoes = lerResumo();
                  lerDesenho(c).then(function (desenho) { avisar({ tipo: 'resumo', codigo: c, secoes: secoes, desenho: desenho }); });
                }, 900);
              }
            }, 400);
          };
          if (d.montar) montarPelosPontos(d.montar, acompanhar); else acompanhar();
          setTimeout(function () { avisar({ tipo: 'pronto', codigo: (document.getElementById('wod-code').textContent || '').trim(), altura: alturaConteudo() }); }, 400);
        } else if (tentativas > 80) {
          clearInterval(espera);
          avisar({ tipo: 'erro', msg: 'O planner não terminou de carregar.' });
        }
      }, 150);
    } catch (err) { avisar({ tipo: 'erro', msg: String(err && err.message || err) }); }
  });
  if (window.ResizeObserver) new ResizeObserver(function () { avisar({ tipo: 'altura', altura: alturaConteudo() }); }).observe(document.body);
  avisar({ tipo: 'carregado' });
</script></body></html>`;

// cria o visualizador dentro de `alvo` (um elemento). Resolve true quando a roda aparece, false se caiu no plano B.
// montar = {vocacao, pontos: [36, pela fatia oficial]}: a roda é montada pelos pontos (a do Optimizer), não por um código; um código
// "W26." também vira pontos. soRoda: só o desenho e a informação da fatia (sem vocação, seleção, vessels e resumos).
async function mostrarRoda(alvo, codigo, { editavel = false, aoMudar = null, aoResumo = null, soRoda = false, montar = null } = {}) {
  // por padrão guarda o resumo do planner e mostra embaixo da roda as revelações, augments e gemas com as bolinhas
  if (!aoResumo) aoResumo = (c, s, desenho) => { guardarResumoRoda(c, s, desenho); mostrarPontosRoda(alvo, s); };
  const original = !montar && ehRodaNova(codigo) ? codigo : null;   // W26: o resumo também fica guardado com o código antigo
  if (original) {
    montar = pontosDoW26(codigo);
    if (!montar) { alvo.innerHTML = planoBRoda(codigo, 'Não consegui ler esse código da roda.'); return false; }
  }
  alvo.innerHTML = '<div class="dica">Carregando a roda...</div>';
  if (!RODA_ARQ) {
    const r = await api.roda_arquivos();
    if (!r.ok) { alvo.innerHTML = planoBRoda(codigo, r.erro); return false; }
    RODA_ARQ = r.arquivos;
  }
  let convertido = null;   // o primeiro código que o planner deu para a roda W26
  return new Promise((resolve) => {
    const frame = document.createElement('iframe');
    frame.className = 'roda-frame';
    frame.setAttribute('sandbox', 'allow-scripts');   // sem allow-same-origin: o código de fora não alcança o app
    frame.srcdoc = RODA_IFRAME_HTML;
    let terminou = false;
    const fim = (ok, msg) => {
      if (terminou) return;
      terminou = true;
      clearTimeout(limite);
      if (!ok) { frame.remove(); window.removeEventListener('message', ouvir); alvo.innerHTML = planoBRoda(codigo, msg); }
      resolve(ok);
    };
    const ouvir = (e) => {
      if (!frame.isConnected) { window.removeEventListener('message', ouvir); return; }   // a roda foi trocada ou fechada
      if (e.source !== frame.contentWindow || !e.data || e.data.fonte !== 'roda') return;
      const d = e.data;
      if (d.tipo === 'carregado') {
        frame.contentWindow.postMessage({ tipo: 'iniciar', codigo: montar ? '' : codigo, montar, soRoda, editavel, jquery: RODA_ARQ['jquery.js'], skillgrid: RODA_ARQ['skillgrid.js'],
          planner: RODA_ARQ['planner.js'], strings: RODA_ARQ['strings.json'] }, '*');
      } else if (d.tipo === 'pronto') { if (d.altura) frame.style.height = (d.altura + 8) + 'px'; fim(true); }
      else if (d.tipo === 'altura') frame.style.height = (d.altura + 8) + 'px';
      else if (d.tipo === 'codigo') { if (original && !convertido) convertido = d.codigo; if (aoMudar) aoMudar(d.codigo); }
      else if (d.tipo === 'resumo') {
        if (aoResumo) { aoResumo(d.codigo, d.secoes, d.desenho); if (original && d.codigo === convertido) aoResumo(original, d.secoes, d.desenho); }
      }
      else if (d.tipo === 'copiar') copiarDaRoda(String(d.texto || ''));
      else if (d.tipo === 'aviso') toast(String(d.texto || '').slice(0, 300));
      else if (d.tipo === 'rolar') frame.scrollIntoView({ behavior: 'smooth', block: 'start' });
      else if (d.tipo === 'erro') { console.warn('roda:', d.msg); fim(false, 'O planner da Tibia não abriu aqui (' + d.msg + ').'); }
    };
    window.addEventListener('message', ouvir);
    const limite = setTimeout(() => fim(false, 'O planner demorou demais para abrir.'), 20000);
    alvo.innerHTML = '';
    alvo.appendChild(frame);
  });
}

// o foco fica dentro da caixa da roda, então o navigator.clipboard do app recusa: copia pelo Windows (api.copiar)
async function copiarDaRoda(texto) {
  if (await api.copiar(texto)) toast(/^https?:/.test(texto) ? 'Link da roda copiado.' : 'Código da roda copiado.');
  else toast('Não consegui copiar sozinho: clique no código do quadro Code e use Ctrl+A e Ctrl+C.', true);
}

// o resumo que o planner calcula (perks de cada seção) fica guardado por código, para o Combat Stats e o comparativo;
// o desenho (pontos e ícones de cada fatia) vai junto, para a extensão da Twitch desenhar a roda
const RODA_RESUMO = {};
function guardarResumoRoda(codigo, secoes, desenho) {
  if (!codigo || !Array.isArray(secoes)) return;
  RODA_RESUMO[codigo] = secoes;
  api.roda_guardar_resumo(codigo, secoes, desenho || null);
}

// bolinhas das revelações (●), augments e gemas (◆) embaixo da roda: o que o planner já liberou com os pontos escolhidos
const bolinhas = (p) => (p.tipo === 'revelacao' ? '●' : '◆').repeat(p.n) + (p.tipo === 'revelacao' ? '○' : '◇').repeat(Math.max(0, p.de - p.n));
function htmlPontosRoda(pontos) {
  if (!pontos || !pontos.length) return '';
  const grupo = (titulo, tipos) => {
    const l = pontos.filter((p) => tipos.includes(p.tipo));
    return l.length ? `<div class="pt-grupo"><h5>${titulo}</h5>${l.map((p) => `<div class="pt-lin ${p.n ? '' : 'zero'}"><span>${esc(p.rotulo)}</span><b class="pt-bol ${p.tipo}" title="${esc(p.texto)}">${bolinhas(p)}</b></div>`).join('')}</div>` : '';
  };
  return `<div class="pt-box"><h4>Revelações e gemas</h4><div class="pt-grade">${grupo('Revelações (estágios)', ['revelacao'])}${grupo('Augments', ['aumento'])}${grupo('Gemas (ressonância)', ['gema'])}</div>
    <p class="dica" style="margin:6px 0 0">● estágio liberado de uma revelação · ◆ nível de um augment ou da ressonância das gemas · ○ ◇ ainda não liberado</p></div>`;
}
async function mostrarPontosRoda(alvo, secoes) {
  if (!alvo || !alvo.isConnected) return;
  const pontos = await api.roda_pontos(secoes);
  let caixa = alvo.querySelector('.roda-pontos');
  if (!caixa) { caixa = document.createElement('div'); caixa.className = 'roda-pontos'; alvo.appendChild(caixa); }
  caixa.innerHTML = htmlPontosRoda(pontos);
}

// plano B: sem visualização, mas com o código e o link do planner oficial
function planoBRoda(codigo, motivo) {
  return `<div class="dica">${esc(motivo || 'Não consegui mostrar a roda.')}</div>
    <div class="roda-planob"><code>${esc(codigo)}</code>${codigo && !ehRodaNova(codigo)
      ? `<a class="btn btn-sm" href="${esc(linkRoda(codigo))}" target="_blank" rel="noopener noreferrer">Abrir no planner do tibia.com</a>` : ''}</div>`;
}

// ---------- cadastro das rodas (Wheel of Destiny › Minhas rodas) ----------
let RODAS = [];   // rodas cadastradas: [{id, titulo, codigo, vocacao}]
async function carregarRodas() { RODAS = (await api.roda_listar()) || []; return RODAS; }
// roda da última hunt desse personagem (valor inicial de uma hunt nova); {} = sem roda
const rodaInicial = async (personagem) => (await api.hunt_ultima_roda(personagem || '')) || {};
const codigoCurto = (c) => (c.length > 16 ? c.slice(0, 16) + '…' : c);

const linhaRodaCfg = (r) => `<div class="roda-nome"><b>${esc(r.titulo)}</b> <span class="chip chip-neutro">${esc(r.vocacao)}</span>${ehRodaNova(r.codigo) ? ' <span class="chip chip-neutro" title="Código no formato antigo do Optimizer: abre convertido na roda oficial. No 🛠 Editar, clique em Salvar alterações para guardar no formato do tibia.com">❄ Optimizer</span>' : ''} <code class="dim" title="${esc(r.codigo)}">${esc(codigoCurto(r.codigo))}</code></div>
      <div class="acoes"><button class="btn btn-sm" data-roda-ver="${esc(r.id)}">👁 Ver</button><button class="btn btn-sm" data-roda-editar="${esc(r.id)}" title="Abrir a roda para editar">🛠 Editar</button><button class="btn btn-sm" data-roda-twitch="${esc(r.id)}" title="Copia um código para colar na configuração da extensão da Twitch: quem assiste à live passa o mouse e vê os bônus da sua roda">📺 Copiar para a Twitch</button><button class="btn btn-sm" data-roda-live="${esc(r.id)}" title="Troca a roda na extensão da sua live na hora, sem colar código (ligue antes em 📺 Live na Twitch)">📤 Mandar para a live</button><button class="btn btn-sm" data-roda-renomear="${esc(r.id)}" title="Renomear">✎</button>
        <button class="btn btn-sm btn-danger" data-roda-apagar="${esc(r.id)}" title="Apagar">✕</button></div>`;
function desenharRodasConfig() {
  const minhas = doPers(RODAS, MEUS.atual);
  $('rodas-lista').innerHTML = htmlDonoDaLista(RODAS, MEUS.atual, 'as rodas')
    + (minhas.length ? minhas.map((r) => `<div class="roda-item">${linhaRodaCfg(r)}</div>`).join('') : '<div class="dica">Nenhuma roda cadastrada para este personagem ainda.</div>')
    + htmlAntigos(semDono(RODAS), 'roda', (r) => `<div class="roda-nome"><b>${esc(r.titulo)}</b> <span class="chip chip-neutro">${esc(r.vocacao)}</span></div>`, 'as rodas');
}
async function montarRodasConfig() { await carregarRodas(); desenharRodasConfig(); }

async function adicionarRoda() {
  const r = await api.roda_adicionar($('roda-titulo').value, $('roda-codigo').value, MEUS.atual || '');
  if (!r.ok) { $('roda-msg').textContent = r.erro; return; }
  $('roda-titulo').value = ''; $('roda-codigo').value = '';
  $('roda-msg').textContent = `✔ "${r.roda.titulo}" adicionada (${r.roda.vocacao}).`;
  await montarRodasConfig();
}
$('roda-add').addEventListener('click', adicionarRoda);
$('roda-codigo').addEventListener('keydown', (e) => { if (e.key === 'Enter') adicionarRoda(); });
$('cfg-rodas').addEventListener('click', async (e) => {
  const b = e.target.closest('[data-roda-ver],[data-roda-editar],[data-roda-twitch],[data-roda-live],[data-roda-renomear],[data-roda-apagar]');
  if (!b) return;
  const d = b.dataset, roda = RODAS.find((r) => r.id === (d.rodaVer || d.rodaEditar || d.rodaTwitch || d.rodaLive || d.rodaRenomear || d.rodaApagar));
  if (!roda) return;
  if (d.rodaVer) {
    rodaEdicao = null;
    $('roda-editor-barra').style.display = 'none';
    $('roda-view-titulo').textContent = `${roda.titulo} (${roda.vocacao})`;
    $('roda-view-box').style.display = '';
    await mostrarRoda($('roda-view'), roda.codigo);
    $('roda-view-box').scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  } else if (d.rodaEditar) {
    abrirEditorRoda(roda);
  } else if (d.rodaTwitch || d.rodaLive) {
    // os bônus vêm do resumo do planner oficial; sem resumo guardado, o planner abre escondido uma vez para calcular
    b.disabled = true;
    toast('Lendo os bônus da roda…');
    try {
      const arq = await api.roda_arquivos();   // se a cópia do planner foi trocada, os bônus guardados são calculados de novo
      if (arq && arq.ok) {
        RODA_ARQ = arq.arquivos;
        if (arq.mudou) Object.keys(RODA_RESUMO).forEach((c) => { delete RODA_RESUMO[c]; });
      }
      await garantirResumoRoda(roda.codigo);
      if (d.rodaLive) {
        toast('Mandando a roda para a live…');
        twLiveResultado(await api.roda_mandar_live(roda.id));
      } else {
        const r = await api.roda_copiar_twitch(roda.id);
        if (r && r.ok) toast('Código da roda copiado! Cole na configuração da extensão da Twitch e clique em "Usar este código".');
        else toast((r && r.erro) || 'Não consegui copiar o código.', true);
      }
    } finally {
      b.disabled = false;
    }
  } else if (d.rodaRenomear) {
    const novo = prompt('Novo nome da roda:', roda.titulo);
    if (novo === null) return;
    await api.roda_renomear(roda.id, novo);
    await montarRodasConfig();
  } else if (d.rodaApagar) {
    if (!confirm(`Apagar a roda "${roda.titulo}"? As hunts que já usaram essa roda continuam com o nome e o código dela.`)) return;
    await api.roda_remover(roda.id);
    await montarRodasConfig();
  }
});
$('roda-view-fechar').addEventListener('click', () => { rodaEdicao = null; $('roda-view').innerHTML = ''; $('roda-view-box').style.display = 'none'; });

// ---------- montar / editar uma roda: o planner com os controles liberados; o app acompanha o código que ele gera ----------
let rodaEdicao = null;   // {id: da roda sendo editada (ou null = roda nova), codigo: o código atual no planner}
// abre no planner oficial do tibia.com (um código antigo, do tibia.com ou "W26.", chega convertido: salvar guarda o código novo)
async function abrirEditorRoda(roda) {
  rodaEdicao = { id: roda ? roda.id : null, codigo: roda ? roda.codigo : '' };
  $('roda-view-titulo').textContent = !roda ? 'Montar uma roda nova' : `Editando: ${roda.titulo}`;
  $('roda-ed-nome').value = roda ? roda.titulo : '';
  $('roda-ed-atualizar').style.display = roda ? '' : 'none';
  $('roda-ed-salvar').textContent = roda ? 'Salvar como nova' : 'Salvar roda';
  $('roda-ed-status').textContent = 'Monte a roda abaixo (clique na fatia e use os botões, ou botão direito para preencher); as gemas ficam em "Vessels e gemas". O código é acompanhado sozinho.';
  $('roda-editor-barra').style.display = '';
  $('roda-view-box').style.display = '';
  $('roda-view-box').scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  await mostrarRoda($('roda-view'), rodaEdicao.codigo, { editavel: true, aoMudar: (c) => {
    if (!rodaEdicao) return;
    rodaEdicao.codigo = c;
    $('roda-ed-status').textContent = `Código atual: ${codigoCurto(c)}`;
  } });
}
$('roda-montar').addEventListener('click', () => abrirEditorRoda(null));
$('roda-ed-salvar').addEventListener('click', async () => {
  if (!rodaEdicao) return;
  if (!rodaEdicao.codigo) { $('roda-ed-status').textContent = 'Espere a roda carregar.'; return; }
  const r = await api.roda_adicionar($('roda-ed-nome').value, rodaEdicao.codigo, MEUS.atual || '');
  if (!r.ok) { $('roda-ed-status').textContent = r.erro; return; }
  $('roda-msg').textContent = `✔ "${r.roda.titulo}" salva (${r.roda.vocacao}).`;
  $('roda-ed-status').textContent = `✔ Salva como "${r.roda.titulo}".`;
  await montarRodasConfig();
});
$('roda-ed-atualizar').addEventListener('click', async () => {
  if (!rodaEdicao || !rodaEdicao.id) return;
  const r = await api.roda_atualizar(rodaEdicao.id, rodaEdicao.codigo, $('roda-ed-nome').value);
  if (!r.ok) { $('roda-ed-status').textContent = r.erro; return; }
  $('roda-msg').textContent = `✔ "${r.roda.titulo}" atualizada.`;
  $('roda-ed-status').textContent = `✔ Alterações salvas em "${r.roda.titulo}".`;
  await montarRodasConfig();
});

// ---------- menu Wheel of Destiny: o planner oficial do tibia.com inteiro, com "Salvar nas minhas rodas" ----------
// a caixa isolada não guarda nada; o último código fica no localStorage do app para a roda voltar como estava
let WOD_CODIGO = '';
async function abrirWod() {
  if ($('wod-view').querySelector('iframe')) return;   // já aberto: mantém o que está sendo montado
  let ultimo = '';
  try { ultimo = localStorage.getItem('zt-wod-ultimo') || ''; } catch (e) { /* sem localStorage: começa vazia */ }
  await mostrarRoda($('wod-view'), ultimo, { editavel: true, aoMudar: (c) => {
    WOD_CODIGO = c;
    try { localStorage.setItem('zt-wod-ultimo', c); } catch (e) { /* só conveniência */ }
  } });
}
// abre um código (ex.: a roda calculada pelo Optimizer) no planner do menu, no lugar da roda que estava aberta
function abrirRodaNoPlanner(codigo) {
  try { localStorage.setItem('zt-wod-ultimo', codigo); } catch (e) { /* abre assim mesmo, só não lembra */ }
  WOD_CODIGO = '';
  $('wod-view').innerHTML = '';
  mostrarRoda($('wod-view'), codigo, { editavel: true, aoMudar: (c) => {
    WOD_CODIGO = c;
    try { localStorage.setItem('zt-wod-ultimo', c); } catch (e) { /* só conveniência */ }
  } });
}
$('wod-salvar').addEventListener('click', async () => {
  if (!WOD_CODIGO) { $('wod-status').textContent = 'Espere a roda carregar.'; return; }
  const r = await api.roda_adicionar($('wod-nome').value, WOD_CODIGO, MEUS.atual || '');
  if (!r.ok) { $('wod-status').textContent = r.erro; return; }
  $('wod-status').textContent = `✔ Salva como "${r.roda.titulo}" (${r.roda.vocacao})${MEUS.atual ? ' nas rodas de ' + MEUS.atual : ''}.`;
  await carregarRodas();
});

// ---------- a roda dentro da hunt (seção "Seu personagem nesta hunt") ----------
// H.entrada.roda: {titulo, codigo} = escolhida; {} = sem roda; null = hunt antiga com roda não informada (não é enviada ao salvar)
function resumoRoda() {
  const r = H.entrada.roda;
  return r == null ? 'roda não informada' : !r.codigo ? 'sem roda' : `Roda: ${r.titulo}`;
}
function htmlRodaHunt() {
  const r = H.entrada.roda;
  const dono = H.entrada.personagem || MEUS.atual, minhas = doPers(RODAS, dono);
  const sel = r && r.codigo ? minhas.find((x) => x.codigo === r.codigo) : null;
  const opcoes = minhas.map((x) => `<option value="${esc(x.id)}" ${sel && sel.id === x.id ? 'selected' : ''}>${esc(x.titulo)} (${esc(x.vocacao)})</option>`).join('');
  const guardada = r && r.codigo && !sel ? `<option value="__hunt" selected>${esc(r.titulo)} (guardada nesta hunt)</option>` : '';
  return `<h3 class="sub3" style="margin-top:18px">Roda (Wheel of Destiny)</h3>
    <div class="dica perso-desc">Escolha a roda que você usou nesta hunt. Cadastre as suas em Wheel of Destiny › Minhas rodas.</div>
    ${r == null ? '<div class="dica" style="margin:0 0 8px">Roda não informada nesta hunt: escolha para marcar, ou <button class="btn btn-sm" data-marcar-vazio="roda">Marcar sem roda</button></div>' : ''}
    <div class="roda-linha"><select id="h-roda-sel">${r == null ? '<option value="" selected disabled>Escolher a roda...</option>' : ''}
      <option value="__nenhuma" ${r && !r.codigo ? 'selected' : ''}>Sem roda</option>${opcoes}${guardada}</select>
      ${r && r.codigo ? '<button class="btn btn-sm" data-roda-hunt-ver>👁 Ver a roda</button>' : ''}
      ${minhas.length ? '' : `<span class="dica">Nenhuma roda de ${esc(dono || 'personagem')}: cadastre em Wheel of Destiny › Minhas rodas${semDono(RODAS).length ? ' ou vincule as antigas a ele' : ''}.</span>`}</div>
    <div id="h-roda-view" style="margin-top:10px"></div>`;
}
$('h-res').addEventListener('change', (e) => {
  if (e.target.id !== 'h-roda-sel') return;
  const v = e.target.value;
  if (v === '__hunt') return;                       // a roda guardada na hunt já é a escolhida
  if (v === '__nenhuma') H.entrada.roda = {};
  else { const x = RODAS.find((r) => r.id === v); if (x) H.entrada.roda = { titulo: x.titulo, codigo: x.codigo }; }
  redesenharPerso();
});
$('h-res').addEventListener('click', (e) => {
  if (!e.target.closest('[data-roda-hunt-ver]') || !H.entrada.roda || !H.entrada.roda.codigo) return;
  mostrarRoda($('h-roda-view'), H.entrada.roda.codigo);
});
