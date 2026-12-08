// ---------- Live na Twitch: "📤 Mandar para a live" troca o set/roda na extensão sem colar código (twitch_live.py) ----------
let TW_LIVE = { ligado: false, login: '' };
let twLiveEspera = null;   // login na Twitch em andamento (conferindo de tempos em tempos)

function twLiveDesenhar(msg) {
  const box = $('twitch-live');
  if (!box) return;
  box.innerHTML = TW_LIVE.ligado
    ? `<div class="acoes"><span class="chip">✅ Ligado à live de <b>${esc(TW_LIVE.login || 'você')}</b></span>
        <button class="btn btn-sm" id="tw-live-desligar" title="O Tibia Tudo para de mandar para a live (pode ligar de novo quando quiser)">Desligar</button></div>
       <p class="dica" style="margin:8px 0 0">Use o <b>📤 Mandar para a live</b> em Minhas rodas e Meus sets, aqui embaixo.</p>`
    : `<div class="acoes"><button class="btn btn-sm btn-primary" id="tw-live-ligar" ${twLiveEspera ? 'disabled' : ''}>🔗 Ligar com a Twitch</button></div>
       <p class="dica" id="tw-live-msg" style="margin:8px 0 0">${msg || 'Abre a Twitch no navegador para você confirmar. Não pede senha aqui nem permissão nenhuma: só mostra qual é o seu canal.'}</p>`;
}

async function twLiveCarregar() {
  const r = await api.twitch_estado();
  if (r && r.ok) TW_LIVE = { ligado: !!r.ligado, login: r.login || '' };
  twLiveDesenhar();
}

function twLivePararEspera() {
  if (twLiveEspera) clearTimeout(twLiveEspera);
  twLiveEspera = null;
}

async function twLiveLigar() {
  twLivePararEspera();
  const r = await api.twitch_ligar_iniciar();
  if (!r || !r.ok) { twLiveDesenhar(`⚠ ${esc((r && r.erro) || 'Não consegui falar com a Twitch.')}`); return; }
  const passo = Math.max(2, r.intervalo || 5) * 1000;
  const conferir = async () => {
    const c = await api.twitch_ligar_conferir();
    if (c && c.ok && c.esperando) { twLiveEspera = setTimeout(conferir, passo); return; }
    twLiveEspera = null;
    if (c && c.ok && c.ligado) {
      TW_LIVE = { ligado: true, login: c.login || '' };
      twLiveDesenhar();
      toast(`Ligado à live de ${c.login || 'você'}! Agora é só usar o 📤 Mandar para a live.`);
    } else {
      twLiveDesenhar(`⚠ ${esc((c && c.erro) || 'Não deu certo. Tente de novo.')}`);
    }
  };
  twLiveEspera = setTimeout(conferir, passo);
  twLiveDesenhar(`Abri a Twitch no navegador. Confira se o código é <b>${esc(r.codigo_usuario || '')}</b> e clique em <b>Autorizar</b>. Esperando você…`);
}

async function twLiveDesligar() {
  if (!confirm('Desligar o Tibia Tudo da sua live? O 📤 Mandar para a live para de funcionar até você ligar de novo.')) return;
  await api.twitch_desligar();
  TW_LIVE = { ligado: false, login: '' };
  twLiveDesenhar();
}

// resposta do "Mandar para a live" (set ou roda)
function twLiveResultado(r) {
  if (r && r.ok) {
    const nome = r.set || r.roda || '';
    toast(`${r.set ? 'Set' : 'Roda'} ${nome ? `"${nome}" ` : ''}na live! Quem está assistindo já vê o novo.`);
    return;
  }
  if (r && r.desligado) { TW_LIVE = { ligado: false, login: '' }; twLiveDesenhar(); }
  toast((r && r.erro) || 'Não consegui mandar para a live.', true);
}

$('cfg-twitch-live').addEventListener('click', (e) => {
  if (e.target.closest('#tw-live-ligar')) twLiveLigar();
  else if (e.target.closest('#tw-live-desligar')) twLiveDesligar();
});
