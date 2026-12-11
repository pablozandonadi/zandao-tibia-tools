// Testa o JavaScript do HTML do cliente (web/servico_cliente.html): Pix copia e cola e leitura do código TTS1.
// Uso: node test_servico_cliente.cjs <código gerado pelo servicos.py>   (chamado por test_servicos.py)
const fs = require('fs');
const path = require('path');
const assert = require('assert');

const html = fs.readFileSync(path.join(__dirname, 'web', 'servico_cliente.html'), 'utf8');
const ini = html.indexOf('// ===== PIX-INICIO');
const fim = html.indexOf('// ===== CODIGO-FIM =====');
assert(ini > 0 && fim > ini, 'marcadores PIX-INICIO / CODIGO-FIM não encontrados');
const lib = new Function(html.slice(ini, fim) + '\nreturn { pixCopiaECola, pixCrc16, lerCodigoServico, inflarZlib, conferirDadosServico };')();
const zlib = require('zlib');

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
