/* Configurações › Live (Twitch e OBS): liga o servidor local (obs_live.py) e monta o endereço da Fonte de navegador.
   A senha do WebSocket a página pede ao app, que lê do próprio OBS. Só quando o app não acha o OBS (ex.: OBS portátil)
   aparece o campo da senha: ela entra no endereço copiado, depois do # (nenhum servidor recebe), e não é salva.
   Só para o administrador: para os outros o app responde {liberado: false} e nada do OBS aparece (classe so-obs do layout.css). */
(function () {
  'use strict';
  const raiz = () => document.getElementById('obs-live');
  const api = () => window.pywebview && window.pywebview.api;
  let est = null;

  const wsTexto = () => (est.obs && est.obs.ativo ? '✓ Está ativado.' : 'Ainda está desligado.');
  const tamanho = () => (est && est.tibia ? `${est.tibia.w} × ${est.tibia.h}` : 'abra o Tibia para ver');
  function liberar(sim) {
    document.querySelector('.app').classList.toggle('com-obs', sim);
    if (!sim) return;
    const n = document.querySelector('.nav-item[data-secao="live"]');
    n.querySelector('.txt').textContent = 'Live (Twitch e OBS)'; n.title = 'Extensão da Twitch e barras no OBS';
    n.dataset.antes = 'Configurações › Live na Twitch e Mirror › Live no OBS';
  }
  function desenhar() {
    const r = raiz();
    if (!r || !est) return;
    r.innerHTML = `<h2 class="sub">OBS</h2>
      <p class="dica" style="margin:0 0 8px">Mostra na live tudo o que o app desenha no Tibia: barras de UE e utamo, avisos, brilho e nome dos Mirrors.
        O item de cada Mirror o OBS recorta sozinho da sua Captura de jogo (o Tibia protege a imagem dele de qualquer outra captura).</p>
      <div class="acoes" style="align-items:center"><button class="btn ${est.ligado ? '' : 'btn-primary'}" data-obs="ligar">${est.ligado ? 'Desligar' : 'Ligar a Live no OBS'}</button>
        <span class="dica">${est.ligado ? 'Ligada' : 'Desligada'}</span></div>
      ${est.erro ? `<p class="dica" style="color:var(--bad)">${esc(est.erro)}</p>` : ''}
      ${est.ligado ? `<ol style="margin:10px 0 6px;padding-left:20px;line-height:1.6">
        ${est.obs ? `<li>No OBS: <b>Ferramentas › Configurações do servidor WebSocket</b>, marque <b>Ativar servidor WebSocket</b> e clique em <b>OK</b>.
          <b id="obs-ws">${wsTexto()}</b> A senha o app pega sozinho do OBS.</li>
        <li><button class="btn btn-sm" data-obs="copiar">Copiar endereço para o OBS</button></li>`
        : `<li>No OBS: <b>Ferramentas › Configurações do servidor WebSocket</b>, marque <b>Ativar servidor WebSocket</b>, clique em <b>Mostrar informações de conexão</b> e copie a senha.</li>
        <li>Cole a senha aqui: <input type="password" id="obs-senha" autocomplete="off" placeholder="senha do WebSocket" style="width:200px">
          <button class="btn btn-sm" data-obs="copiar">Copiar endereço para o OBS</button></li>`}
        <li>No OBS, na cena da live: <b>+ › Navegador</b> e cole o endereço em <b>URL</b>. O tamanho (<b id="obs-tamanho">${esc(tamanho())}</b>) a página ajusta sozinha.</li>
        <li>Botão direito na sua <b>Captura de jogo do Tibia › Transformar › Copiar transformação</b>; botão direito na fonte nova <b>› Transformar › Colar transformação</b>.</li>
      </ol>
      <p class="dica" style="margin:0">Página no OBS: <b id="obs-status">${esc(est.status || 'ainda não abriu no OBS')}</b></p>` : ''}`;
  }
  async function carregar() {
    if (!api() || !raiz()) return;
    const antes = est && est.ligado;
    try { est = await api().obs_estado(); } catch (e) { return; }
    liberar(est.liberado === true);
    if (!est.liberado) { raiz().innerHTML = ''; return; }
    const achouObs = !document.getElementById('obs-senha');
    if (antes === est.ligado && document.getElementById('obs-status') && achouObs === Boolean(est.obs)) {   // só atualiza os textos: não apaga a senha que está sendo digitada
      document.getElementById('obs-status').textContent = est.status || 'ainda não abriu no OBS';
      document.getElementById('obs-tamanho').textContent = tamanho();
      if (est.obs) document.getElementById('obs-ws').textContent = wsTexto();
    } else desenhar();
  }
  document.addEventListener('click', async (e) => {
    const b = e.target.closest('[data-obs]');
    if (!b || !raiz() || !raiz().contains(b)) return;
    if (b.dataset.obs === 'ligar') { b.disabled = true; est = await api().obs_ligar(!est.ligado); desenhar(); return; }
    const campo = document.getElementById('obs-senha'), senha = campo ? campo.value.trim() : '';
    const endereco = est.endereco + (senha ? '#senha=' + encodeURIComponent(senha) : '');
    (await api().copiar(endereco)) ? toast('Endereço copiado: cole na URL da Fonte de navegador do OBS.') : toast('Não consegui copiar.', true);
  });
  window.obsLiveCarregar = carregar;   // ativar o código de acesso chama de novo
  window.addEventListener('pywebviewready', carregar);
  setInterval(() => { if (raiz() && raiz().offsetParent) carregar(); }, 3000);   // só com a página da Live aberta
})();
