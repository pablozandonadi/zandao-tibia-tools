// Testa o JavaScript do HTML do cliente (web/servico_cliente.html): Pix copia e cola e leitura do código TTS1.
// Uso: node test_servico_cliente.cjs <código gerado pelo servicos.py>   (chamado por test_servicos.py)
const fs = require('fs');
const path = require('path');
const assert = require('assert');

const html = fs.readFileSync(path.join(__dirname, 'web', 'servico_cliente.html'), 'utf8');
const ini = html.indexOf('// ===== PIX-INICIO');
const fim = html.indexOf('// ===== CODIGO-FIM =====');
assert(ini > 0 && fim > ini, 'marcadores PIX-INICIO / CODIGO-FIM não encontrados');
const lib = new Function(html.slice(ini, fim) + '\nreturn { pixCopiaECola, pixCrc16, lerCodigoServico };')();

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

(async () => {
  const codigo = process.argv[2];
  if (codigo) {
    const d = await lib.lerCodigoServico(codigo.slice(0, 30) + '\n ' + codigo.slice(30));
    assert.strictEqual(d.cliente, 'Fulano');
    assert.strictEqual(d.servicos.length, 3);
    assert.strictEqual(d.servicos[0].hunts[0].nome, 'Falcon');
  }
  await assert.rejects(lib.lerCodigoServico('abc'), /TTS1/);
  await assert.rejects(lib.lerCodigoServico('TTS1.AAAA'), /corrompido/);
  console.log('ok');
})().catch((e) => { console.error(e); process.exit(1); });
