const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const source = fs.readFileSync('web/radio.js', 'utf8').split('(function () {')[0];
const context = {globalThis: {}, Promise, Date}; vm.createContext(context);
vm.runInContext(source + '\nglobalThis.Player = BrasilHitsPlayer; globalThis.fontesRadio = fontesRadio;', context);
const Player = context.globalThis.Player, fontesRadio = context.globalThis.fontesRadio;
function setup() {
  let next = 1; const pending = new Map(), audios = [];
  const timers = {setTimeout(fn) {const id = next++; pending.set(id, fn); return id;}, clearTimeout(id) {pending.delete(id);}};
  const factory = () => {
    const events = {};
    const audio = {currentTime:0, paused:false, addEventListener(e,fn) {events[e]=fn;}, play() {return Promise.resolve();}, pause() {this.paused=true;}, removeAttribute() {this.src='';}, load() {}, fire(e) {events[e]();},
      set src(v) {this._src=v; if (v) this.primeiro = this.primeiro || v;}, get src() {return this._src;}};
    audios.push(audio); return audio;
  };
  return {player:new Player({audioFactory:factory,timers}),pending,audios};
}
{
  const {player,audios,pending} = setup();
  player.play('one'); assert.equal(player.state,'conectando');
  audios[0].fire('playing'); assert.equal(player.state,'tocando');
  audios[0].fire('error'); assert.equal(player.state,'reconectando');
  const retry = [...pending.values()][0];
  player.stop(); retry(); assert.equal(audios.length,1); assert.equal(player.state,'parado'); assert.equal(pending.size,0);
}
{
  const {player,audios} = setup();
  player.play('one'); player.play('two');
  audios[0].fire('playing'); audios[0].fire('error');
  assert.equal(player.state,'conectando'); assert.equal(audios[0].paused,true); assert.equal(audios[0].src,'');
  audios[1].fire('playing'); player.setVolume(.2); assert.equal(audios[1].volume,.2);
  assert.equal(player.state,'tocando');
}
{
  const {player,audios,pending} = setup(); player.play('one');
  for (let i=0;i<5;i++) {audios.at(-1).fire('error'); if (i<4) {const retry=[...pending.values()][0];pending.clear();retry();}}
  assert.equal(player.state,'indisponível'); assert.equal(player.wanted,false); assert.equal(audios.length,5);
}
{
  // Alta fora do ar (play.brasilhits.com, dez/2026): passa na hora para a próxima, sem esperar as 4 tentativas
  const {player,audios,pending} = setup();
  player.play([{url:'alta',label:'Alta'},{url:'media',label:'Média'},{url:'baixa',label:'Baixa'}]);
  assert.equal(audios[0].primeiro,'alta');
  audios[0].fire('error');
  assert.equal(audios.length,2); assert.equal(audios[1].primeiro,'media'); assert.equal(pending.size,1);   // só o vigia, nenhuma espera
  assert.equal(player.state,'conectando'); assert.deepEqual([...player.foraDoAr],['Alta']);
  audios[1].fire('playing'); assert.equal(player.state,'tocando'); assert.equal(player.label,'Média');
  // depois de tocar, uma queda tenta de novo a mesma (pode ser só a internet)
  audios[1].fire('error'); assert.equal(player.state,'reconectando');
  [...pending.values()].at(-1)(); assert.equal(audios[2].primeiro,'media');
}
{
  // a que tocava cai de vez (4 tentativas): vai para a reserva em vez de desistir
  const {player,audios,pending} = setup();
  player.play([{url:'media',label:'Média'},{url:'baixa',label:'Baixa'}]);
  audios[0].fire('playing');
  for (let i=0;i<4;i++) {audios.at(-1).fire('error'); const retry=[...pending.values()].at(-1); pending.clear(); retry();}
  audios.at(-1).fire('error');
  assert.equal(audios.at(-1).primeiro,'baixa'); assert.equal(player.state,'conectando'); assert.equal(player.wanted,true);
}
{
  // ordem das reservas: a escolhida, a principal da estação, depois da melhor para a pior; sem repetir endereço
  const rock = {url:'live/acc', qualities:[{id:'baixa',label:'Baixa',url:'live/lofi'},{id:'media',label:'Média',url:'live/acc'},{id:'alta',label:'Alta',url:'play/hifi'}]};
  assert.deepEqual([...fontesRadio(rock,'alta')].map(f=>f.label), ['Alta','Média','Baixa']);
  assert.deepEqual([...fontesRadio(rock,'baixa')].map(f=>f.label), ['Baixa','Média','Alta']);
  assert.deepEqual([...fontesRadio(rock,'')].map(f=>f.label), ['Média','Alta','Baixa']);
  assert.deepEqual([...fontesRadio({url:'x', qualities:[]},'')].map(f=>f.label), ['Padrão']);
  assert.deepEqual([...fontesRadio(undefined,'')], []);
}
console.log('Rádio: parada cancela reconexão; eventos antigos ignorados; volume e limite de tentativas OK; qualidade fora do ar troca sozinha.');
