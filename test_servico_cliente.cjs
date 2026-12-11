// Testa o JavaScript do HTML do cliente (web/servico_cliente.html): Pix copia e cola e leitura do código TTS1.
// Uso: node test_servico_cliente.cjs <código gerado pelo servicos.py>   (chamado por test_servicos.py)
const fs = require('fs');
const path = require('path');
const assert = require('assert');

const html = fs.readFileSync(path.join(__dirname, 'web', 'servico_cliente.html'), 'utf8');
const pixQr = fs.readFileSync(path.join(__dirname, 'web', 'pix_qr.js'), 'utf8');
const ini = html.indexOf('// ===== CODIGO-INICIO');
const fim = html.indexOf('// ===== CODIGO-FIM =====');
assert(ini > 0 && fim > ini, 'marcadores CODIGO-INICIO / CODIGO-FIM não encontrados');
assert(html.includes('<script src="pix_qr.js"></script>'), 'a página carrega o pix_qr.js');
const lib = new Function(pixQr + '\n' + html.slice(ini, fim)
  + '\nreturn { pixCopiaECola, pixCrc16, qrGerar, qrSvg, lerCodigoServico, inflarZlib, conferirDadosServico };')();
const zlib = require('zlib');

// ---------- QR code: lido de volta por um leitor independente (tabelas da norma ISO/IEC 18004, nível M) ----------
const FORMATO_M = ['101010000010010', '101000100100101', '101111001111100', '101101101001011',
  '100010111111001', '100000011001110', '100111110010111', '100101010100000'].map((b) => parseInt(b, 2));
const VERSAO = { 7: 0x07C94, 8: 0x085BC, 9: 0x09A99, 10: 0x0A4D3, 11: 0x0BBF6, 12: 0x0C762, 13: 0x0D847, 14: 0x0E60D, 15: 0x0F928 };
const ALINH = { 2: [6, 18], 3: [6, 22], 4: [6, 26], 5: [6, 30], 6: [6, 34], 7: [6, 22, 38], 8: [6, 24, 42], 9: [6, 26, 46],
  10: [6, 28, 50], 11: [6, 30, 54], 12: [6, 32, 58], 13: [6, 34, 62], 14: [6, 26, 46, 66], 15: [6, 26, 48, 70] };
const BLOCOS = { 1: [[1, 26, 16]], 2: [[1, 44, 28]], 3: [[1, 70, 44]], 4: [[2, 50, 32]], 5: [[2, 67, 43]], 6: [[4, 43, 27]],
  7: [[4, 49, 31]], 8: [[2, 60, 38], [2, 61, 39]], 9: [[3, 58, 36], [2, 59, 37]], 10: [[4, 69, 43], [1, 70, 44]],
  11: [[1, 80, 50], [4, 81, 51]], 12: [[6, 58, 36], [2, 59, 37]], 13: [[8, 59, 37], [1, 60, 38]], 14: [[4, 64, 40], [5, 65, 41]],
  15: [[5, 65, 41], [5, 66, 42]] };
const EXP = new Array(512), LOG = new Array(256);
for (let i = 0, x = 1; i < 255; i++) { EXP[i] = x; LOG[x] = i; x <<= 1; if (x & 0x100) x ^= 0x11D; }
for (let i = 255; i < 512; i++) EXP[i] = EXP[i - 255];
function lerQr(m) {
  const tam = m.length, ver = (tam - 17) / 4;
  assert(Number.isInteger(ver) && ver >= 1 && ver <= 15, 'tamanho de QR inválido');
  m.forEach((l) => assert.strictEqual(l.length, tam));
  for (const [cx, cy] of [[3, 3], [tam - 4, 3], [3, tam - 4]]) {   // os 3 quadrados dos cantos
    for (let dy = -3; dy <= 3; dy++) for (let dx = -3; dx <= 3; dx++) {
      const d = Math.max(Math.abs(dx), Math.abs(dy));
      assert.strictEqual(m[cy + dy][cx + dx], d !== 2, 'padrão do canto');
    }
  }
  for (let i = 8; i < tam - 8; i++) { assert.strictEqual(m[6][i], i % 2 === 0, 'linha de tempo'); assert.strictEqual(m[i][6], i % 2 === 0, 'coluna de tempo'); }
  assert.strictEqual(m[tam - 8][8], true, 'módulo escuro fixo');
  const fixo = Array.from({ length: tam }, (_, y) => Array.from({ length: tam }, (_, x) =>
    (x < 9 && y < 9) || (x >= tam - 8 && y < 9) || (x < 9 && y >= tam - 8) || x === 6 || y === 6
    || (ver >= 7 && ((x >= tam - 11 && x < tam - 8 && y < 6) || (y >= tam - 11 && y < tam - 8 && x < 6)))));
  const al = ALINH[ver] || [];
  for (const ay of al) for (const ax of al) {
    if ((ax === 6 && ay === 6) || (ax === 6 && ay === al[al.length - 1]) || (ax === al[al.length - 1] && ay === 6)) continue;
    for (let dy = -2; dy <= 2; dy++) for (let dx = -2; dx <= 2; dx++) {
      assert.strictEqual(m[ay + dy][ax + dx], Math.max(Math.abs(dx), Math.abs(dy)) !== 1, 'padrão de alinhamento');
      fixo[ay + dy][ax + dx] = true;
    }
  }
  // formato: as duas cópias iguais e uma das 8 do nível M
  const c1 = [[8, 0], [8, 1], [8, 2], [8, 3], [8, 4], [8, 5], [8, 7], [8, 8], [7, 8], [5, 8], [4, 8], [3, 8], [2, 8], [1, 8], [0, 8]];
  const c2 = [];
  for (let i = 0; i < 8; i++) c2.push([tam - 1 - i, 8]);
  for (let i = 8; i < 15; i++) c2.push([8, tam - 15 + i]);
  const bits = (pos) => pos.reduce((v, [x, y], i) => v | ((m[y][x] ? 1 : 0) << i), 0);
  assert.strictEqual(bits(c1), bits(c2), 'as duas cópias do formato batem');
  const mascara = FORMATO_M.indexOf(bits(c1));
  assert(mascara >= 0, 'formato de nível M válido');
  if (ver >= 7) {
    let v1 = 0, v2 = 0;
    for (let i = 0; i < 18; i++) { const a = tam - 11 + i % 3, b = Math.floor(i / 3); v1 |= (m[b][a] ? 1 : 0) << i; v2 |= (m[a][b] ? 1 : 0) << i; }
    assert.strictEqual(v1, VERSAO[ver], 'informação de versão (em cima)'); assert.strictEqual(v2, VERSAO[ver], 'informação de versão (embaixo)');
  }
  const mask = [(y, x) => (y + x) % 2 === 0, (y) => y % 2 === 0, (y, x) => x % 3 === 0, (y, x) => (y + x) % 3 === 0,
    (y, x) => (Math.floor(y / 2) + Math.floor(x / 3)) % 2 === 0, (y, x) => (y * x) % 2 + (y * x) % 3 === 0,
    (y, x) => ((y * x) % 2 + (y * x) % 3) % 2 === 0, (y, x) => ((y * x) % 3 + (y + x) % 2) % 2 === 0][mascara];
  const lidos = [];
  let subindo = true;
  for (let col = tam - 1; col > 0; col -= 2) {
    if (col === 6) col--;
    for (let k = 0; k < tam; k++) {
      const y = subindo ? tam - 1 - k : k;
      for (const x of [col, col - 1]) if (!fixo[y][x]) lidos.push(m[y][x] !== mask(y, x));
    }
    subindo = !subindo;
  }
  const cw = [];
  for (let i = 0; i + 8 <= lidos.length; i += 8) cw.push(lidos.slice(i, i + 8).reduce((a, b) => (a << 1) | (b ? 1 : 0), 0));
  const blocos = [];
  BLOCOS[ver].forEach(([n, total, dados]) => { for (let i = 0; i < n; i++) blocos.push({ total, dados, cw: [] }); });
  const maxDados = Math.max(...blocos.map((b) => b.dados)), ecc = blocos[0].total - blocos[0].dados;
  let p = 0;
  for (let i = 0; i < maxDados; i++) blocos.forEach((b) => { if (i < b.dados) b.cw.push(cw[p++]); });
  for (let i = 0; i < ecc; i++) blocos.forEach((b) => b.cw.push(cw[p++]));
  for (const b of blocos) {   // síndromes do Reed-Solomon: todas zero = bloco íntegro
    for (let j = 0; j < ecc; j++) {
      let s = 0;
      b.cw.forEach((c, k) => { if (c) s ^= EXP[(LOG[c] + j * (b.cw.length - 1 - k)) % 255]; });
      assert.strictEqual(s, 0, `Reed-Solomon (versão ${ver})`);
    }
  }
  const dados = blocos.flatMap((b) => b.cw.slice(0, b.dados));
  const bitsDados = dados.flatMap((c) => Array.from({ length: 8 }, (_, i) => (c >> (7 - i)) & 1));
  let q = 0;
  const pega = (n) => { let v = 0; for (let i = 0; i < n; i++) v = (v << 1) | bitsDados[q++]; return v; };
  assert.strictEqual(pega(4), 4, 'modo byte');
  const n = pega(ver < 10 ? 8 : 16);
  return { ver, mascara, texto: new TextDecoder().decode(Uint8Array.from({ length: n }, () => pega(8))) };
}
const textosQr = ['', 'A', 'Tibia Tudo', 'João ç ★ 🐉 Lumbriga Loiro',
  lib.pixCopiaECola({ chave: '+5565999998888', nome: 'Zandao Teste', cidade: 'Cuiaba', valor: 50 }),
  lib.pixCopiaECola({ chave: '123e4567-e12b-12d1-a456-426655440000', nome: 'Fulano de Tal', cidade: 'BRASILIA' })];
for (let n = 1; n <= 412; n += 13) textosQr.push('x'.repeat(n));
for (let n = 20; n <= 400; n += 37) textosQr.push(Array.from({ length: n }, (_, i) => String.fromCharCode(33 + (i * 7919) % 90)).join(''));
const versoes = new Set();
for (const t of textosQr) {
  const r = lerQr(lib.qrGerar(t));
  assert.strictEqual(r.texto, t, 'o QR lido de volta dá o mesmo texto');
  versoes.add(r.ver);
  for (let k = 0; k < 8; k += 3) assert.strictEqual(lerQr(lib.qrGerar(t, k)).mascara, k, 'máscara escolhida');
}
for (let v = 1; v <= 15; v++) assert(versoes.has(v), `testou a versão ${v}`);
assert.throws(() => lib.qrGerar('x'.repeat(413)), /grande/);
assert(lib.qrSvg('teste', 'Pix <x>').startsWith('<svg') && lib.qrSvg('teste', 'Pix <x>').includes('Pix &lt;x&gt;'));


// Exemplo do manual do BR Code (Banco Central): mesma chave, nome e cidade → mesmo texto e CRC 1D3D
assert.strictEqual(
  lib.pixCopiaECola({ chave: '123e4567-e12b-12d1-a456-426655440000', nome: 'Fulano de Tal', cidade: 'BRASILIA' }),
  '00020126580014br.gov.bcb.pix0136123e4567-e12b-12d1-a456-4266554400005204000053039865802BR5913Fulano de Tal6008BRASILIA62070503***63041D3D');
// com valor, acentos e nome comprido
const cola = lib.pixCopiaECola({ chave: 'zandao@exemplo.com', nome: 'João da Silva Zandonadi Júnior', cidade: 'Cuiabá', valor: 50 });
assert(cola.includes('540550.00'), 'valor 50.00 no campo 54');
assert(cola.includes('5925Joao da Silva Zandonadi J'), 'nome sem acento e cortado em 25');
assert(cola.includes('6006Cuiaba'), 'cidade sem acento');
assert.strictEqual(lib.pixCrc16(cola.slice(0, -4)), cola.slice(-4), 'CRC confere');

// descompactador próprio (celular sem DecompressionStream): tem que dar o mesmo que o zlib oficial
let semente = 7;
const aleatorio = () => (semente = (semente * 1103515245 + 12345) % 2147483648) / 2147483648;
const amostras = [Buffer.alloc(0), Buffer.from('a'), Buffer.from('João ç ★ 🐉'.repeat(300)),
  Buffer.from(JSON.stringify({ servicos: Array.from({ length: 200 }, (_, i) => ({ data: '2026-12-' + (i % 28 + 1), horas: i / 7, hunts: [] })) })),
  Buffer.from(Array.from({ length: 70000 }, () => Math.floor(aleatorio() * 256))),            // sem padrão: blocos guardados
  Buffer.from(Array.from({ length: 50000 }, () => 65 + Math.floor(aleatorio() * 4)))];       // pouco alfabeto: dinâmico
for (const a of amostras) {
  for (const nivel of [0, 1, 6, 9]) {
    const z = zlib.deflateSync(a, { level: nivel });
    assert(Buffer.from(lib.inflarZlib(new Uint8Array(z))).equals(a), `inflarZlib errou (nível ${nivel}, ${a.length} bytes)`);
  }
  const fixo = zlib.deflateSync(a, { strategy: zlib.constants.Z_FIXED });
  assert(Buffer.from(lib.inflarZlib(new Uint8Array(fixo))).equals(a), 'inflarZlib errou com códigos fixos');
}
assert.throws(() => lib.inflarZlib(new Uint8Array([1, 2, 3])), /zlib/);
assert.throws(() => lib.inflarZlib(new Uint8Array(zlib.deflateSync(amostras[3]).subarray(0, 40))));   // cortado no meio
assert.throws(() => lib.conferirDadosServico({ cliente: 'x' }), /corrompido/);

(async () => {
  const codigo = process.argv[2];
  if (codigo) {
    const d = await lib.lerCodigoServico(codigo.slice(0, 30) + '\n ' + codigo.slice(30));
    assert.strictEqual(d.cliente, 'Fulano');
    assert.strictEqual(d.servicos.length, 3);
    assert.strictEqual(d.servicos[0].hunts[0].nome, 'Falcon');
    const nativo = globalThis.DecompressionStream;
    delete globalThis.DecompressionStream;   // finge ser o iPhone antigo
    try {
      const d2 = await lib.lerCodigoServico(codigo);
      assert.deepStrictEqual(d2, d, 'sem DecompressionStream o código abre igual');
    } finally { globalThis.DecompressionStream = nativo; }
  }
  await assert.rejects(lib.lerCodigoServico('abc'), /TTS1/);
  await assert.rejects(lib.lerCodigoServico('TTS1.AAAA'), /corrompido/);
  console.log('ok');
})().catch((e) => { console.error(e); process.exit(1); });
