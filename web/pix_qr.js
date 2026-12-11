// Pix copia e cola (BR Code do Banco Central) e QR code, sem nenhuma biblioteca de fora.
// Usado na aba Serviceiro do app e no HTML do cliente (no arquivo exportado este script vai embutido).

// ===== PIX =====
function pixCampo(id, valor) { const v = String(valor); return id + String(v.length).padStart(2, '0') + v; }
function pixCrc16(texto) {
  let crc = 0xFFFF;
  for (const b of new TextEncoder().encode(texto)) {
    crc ^= b << 8;
    for (let i = 0; i < 8; i++) crc = (crc & 0x8000) ? ((crc << 1) ^ 0x1021) & 0xFFFF : (crc << 1) & 0xFFFF;
  }
  return crc.toString(16).toUpperCase().padStart(4, '0');
}
function pixLimpo(s, tam, padrao) {
  const t = String(s || '').normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/[^A-Za-z0-9 .\-]/g, '').trim().slice(0, tam);
  return t || padrao;
}
function pixCopiaECola({ chave, nome, cidade, valor }) {
  const conta = pixCampo('00', 'br.gov.bcb.pix') + pixCampo('01', String(chave || '').trim());
  const p = pixCampo('00', '01') + pixCampo('26', conta) + pixCampo('52', '0000') + pixCampo('53', '986')
    + (valor > 0 ? pixCampo('54', Number(valor).toFixed(2)) : '') + pixCampo('58', 'BR')
    + pixCampo('59', pixLimpo(nome, 25, 'RECEBEDOR')) + pixCampo('60', pixLimpo(cidade, 15, 'BRASIL'))
    + pixCampo('62', pixCampo('05', '***')) + '6304';
  return p + pixCrc16(p);
}

// ===== QR CODE =====
// Modo byte, correção de erro nível M (aguenta ~15% do código estragado), versões 1 a 15 (até 412 bytes).
// Mesmo algoritmo do "QR Code generator" do Project Nayuki (MIT): tabelas da norma ISO/IEC 18004.
const QR_ECC_M = [-1, 10, 16, 26, 18, 24, 16, 18, 22, 22, 26, 30, 22, 22, 24, 24];   // códigos de correção por bloco
const QR_BLOCOS_M = [-1, 1, 1, 1, 2, 2, 4, 4, 4, 5, 5, 5, 8, 9, 9, 10];            // quantos blocos
function qrModulosDados(ver) {   // quantos módulos sobram para dados + correção
  let r = (16 * ver + 128) * ver + 64;
  if (ver >= 2) {
    const na = Math.floor(ver / 7) + 2;
    r -= (25 * na - 10) * na - 55;
    if (ver >= 7) r -= 36;
  }
  return r;
}
function qrCodewordsDados(ver) { return Math.floor(qrModulosDados(ver) / 8) - QR_ECC_M[ver] * QR_BLOCOS_M[ver]; }
function qrMul(x, y) {   // multiplicação no corpo de Galois GF(2^8), polinômio 0x11D
  let z = 0;
  for (let i = 7; i >= 0; i--) { z = (z << 1) ^ ((z >>> 7) * 0x11D); z ^= ((y >>> i) & 1) * x; }
  return z;
}
function qrDivisor(grau) {   // polinômio gerador do Reed-Solomon
  const r = new Array(grau).fill(0);
  r[grau - 1] = 1;
  let raiz = 1;
  for (let i = 0; i < grau; i++) {
    for (let j = 0; j < r.length; j++) { r[j] = qrMul(r[j], raiz); if (j + 1 < r.length) r[j] ^= r[j + 1]; }
    raiz = qrMul(raiz, 0x02);
  }
  return r;
}
function qrResto(dados, divisor) {
  const r = divisor.map(() => 0);
  for (const b of dados) {
    const f = b ^ r.shift();
    r.push(0);
    divisor.forEach((c, i) => { r[i] ^= qrMul(c, f); });
  }
  return r;
}
function qrAlinhamento(ver) {
  if (ver === 1) return [];
  const na = Math.floor(ver / 7) + 2, tam = ver * 4 + 17;
  const passo = Math.floor((ver * 8 + na * 3 + 5) / (na * 4 - 4)) * 2;
  const r = [6];
  for (let p = tam - 7; r.length < na; p -= passo) r.splice(1, 0, p);
  return r;
}
const QR_MASCARAS = [
  (x, y) => (x + y) % 2 === 0, (x, y) => y % 2 === 0, (x) => x % 3 === 0, (x, y) => (x + y) % 3 === 0,
  (x, y) => (Math.floor(x / 3) + Math.floor(y / 2)) % 2 === 0, (x, y) => x * y % 2 + x * y % 3 === 0,
  (x, y) => (x * y % 2 + x * y % 3) % 2 === 0, (x, y) => ((x + y) % 2 + x * y % 3) % 2 === 0,
];

// Devolve a matriz do QR: array de linhas, true = módulo escuro. Lança erro se o texto não couber.
function qrGerar(texto, mascaraFixa = -1) {
  const bytes = Array.from(new TextEncoder().encode(String(texto)));
  let ver = 1;
  for (; ver <= 15; ver++) if (4 + (ver < 10 ? 8 : 16) + bytes.length * 8 <= qrCodewordsDados(ver) * 8) break;
  if (ver > 15) throw new Error('Texto grande demais para o QR code.');
  const cap = qrCodewordsDados(ver) * 8;
  // ---- bits: modo byte (0100) + tamanho + bytes + terminador + preenchimento
  const bits = [];
  const por = (v, n) => { for (let i = n - 1; i >= 0; i--) bits.push((v >>> i) & 1); };
  por(4, 4); por(bytes.length, ver < 10 ? 8 : 16); bytes.forEach((b) => por(b, 8));
  por(0, Math.min(4, cap - bits.length));
  por(0, (8 - bits.length % 8) % 8);
  for (let p = 0xEC; bits.length < cap; p ^= 0xEC ^ 0x11) por(p, 8);
  const dados = [];
  for (let i = 0; i < bits.length; i += 8) dados.push(bits.slice(i, i + 8).reduce((a, b) => (a << 1) | b, 0));
  // ---- blocos com correção de erro, intercalados
  const nb = QR_BLOCOS_M[ver], ecc = QR_ECC_M[ver], total = Math.floor(qrModulosDados(ver) / 8);
  const curtos = nb - total % nb, tamCurto = Math.floor(total / nb), div = qrDivisor(ecc), blocos = [];
  for (let i = 0, k = 0; i < nb; i++) {
    const d = dados.slice(k, k + tamCurto - ecc + (i < curtos ? 0 : 1));
    k += d.length;
    const e = qrResto(d, div);
    if (i < curtos) d.push(0);
    blocos.push(d.concat(e));
  }
  const final = [];
  for (let i = 0; i < blocos[0].length; i++) blocos.forEach((b, j) => { if (i !== tamCurto - ecc || j >= curtos) final.push(b[i]); });
  // ---- desenho
  const tam = ver * 4 + 17;
  const m = Array.from({ length: tam }, () => new Array(tam).fill(false));
  const fixo = Array.from({ length: tam }, () => new Array(tam).fill(false));
  const pf = (x, y, escuro) => { m[y][x] = escuro; fixo[y][x] = true; };
  for (let i = 0; i < tam; i++) { pf(6, i, i % 2 === 0); pf(i, 6, i % 2 === 0); }
  for (const [cx, cy] of [[3, 3], [tam - 4, 3], [3, tam - 4]]) {
    for (let dy = -4; dy <= 4; dy++) for (let dx = -4; dx <= 4; dx++) {
      const x = cx + dx, y = cy + dy, dist = Math.max(Math.abs(dx), Math.abs(dy));
      if (x >= 0 && x < tam && y >= 0 && y < tam) pf(x, y, dist !== 2 && dist !== 4);
    }
  }
  const al = qrAlinhamento(ver);
  al.forEach((ax, i) => al.forEach((ay, j) => {
    if ((i === 0 && j === 0) || (i === 0 && j === al.length - 1) || (i === al.length - 1 && j === 0)) return;
    for (let dy = -2; dy <= 2; dy++) for (let dx = -2; dx <= 2; dx++) pf(ax + dx, ay + dy, Math.max(Math.abs(dx), Math.abs(dy)) !== 1);
  }));
  const formato = (mask) => {   // nível M = 00, máscara, BCH(15,5), xor 0x5412
    const d = (0 << 3) | mask;
    let r = d;
    for (let i = 0; i < 10; i++) r = (r << 1) ^ ((r >>> 9) * 0x537);
    const b = ((d << 10) | r) ^ 0x5412, bit = (i) => ((b >>> i) & 1) === 1;
    for (let i = 0; i <= 5; i++) pf(8, i, bit(i));
    pf(8, 7, bit(6)); pf(8, 8, bit(7)); pf(7, 8, bit(8));
    for (let i = 9; i < 15; i++) pf(14 - i, 8, bit(i));
    for (let i = 0; i < 8; i++) pf(tam - 1 - i, 8, bit(i));
    for (let i = 8; i < 15; i++) pf(8, tam - 15 + i, bit(i));
    pf(8, tam - 8, true);
  };
  formato(0);
  if (ver >= 7) {
    let r = ver;
    for (let i = 0; i < 12; i++) r = (r << 1) ^ ((r >>> 11) * 0x1F25);
    const b = (ver << 12) | r;
    for (let i = 0; i < 18; i++) {
      const escuro = ((b >>> i) & 1) === 1, a = tam - 11 + i % 3, c = Math.floor(i / 3);
      pf(a, c, escuro); pf(c, a, escuro);
    }
  }
  let i = 0;   // dados em zigue-zague, de baixo para cima, duas colunas por vez
  for (let dir = tam - 1; dir >= 1; dir -= 2) {
    if (dir === 6) dir = 5;
    for (let v = 0; v < tam; v++) for (let j = 0; j < 2; j++) {
      const x = dir - j, sobe = ((dir + 1) & 2) === 0, y = sobe ? tam - 1 - v : v;
      if (!fixo[y][x] && i < final.length * 8) { m[y][x] = ((final[i >>> 3] >>> (7 - (i & 7))) & 1) === 1; i++; }
    }
  }
  const mascarar = (k) => { for (let y = 0; y < tam; y++) for (let x = 0; x < tam; x++) if (!fixo[y][x] && QR_MASCARAS[k](x, y)) m[y][x] = !m[y][x]; };
  let melhor = mascaraFixa, menor = Infinity;
  if (melhor < 0) {
    for (let k = 0; k < 8; k++) {
      mascarar(k); formato(k);
      const p = qrPenalidade(m);
      if (p < menor) { menor = p; melhor = k; }
      mascarar(k);   // desfaz (xor)
    }
  }
  mascarar(melhor); formato(melhor);
  return m;
}

// Penalidade da norma (quanto menor, mais fácil de ler): sequências, blocos 2x2, padrões parecidos com o canto, equilíbrio.
function qrPenalidade(m) {
  const tam = m.length;
  let p = 0, escuros = 0;
  const linhas = (get) => {
    for (let a = 0; a < tam; a++) {
      let corrida = 1;
      for (let b = 1; b <= tam; b++) {
        if (b < tam && get(a, b) === get(a, b - 1)) { corrida++; continue; }
        if (corrida >= 5) p += 3 + corrida - 5;
        corrida = 1;
      }
      for (let b = 0; b + 11 <= tam; b++) {
        const s = Array.from({ length: 11 }, (_, k) => (get(a, b + k) ? 1 : 0)).join('');
        if (s === '10111010000' || s === '00001011101') p += 40;
      }
    }
  };
  linhas((y, x) => m[y][x]);
  linhas((x, y) => m[y][x]);
  for (let y = 0; y < tam; y++) for (let x = 0; x < tam; x++) {
    if (m[y][x]) escuros++;
    if (y + 1 < tam && x + 1 < tam && m[y][x] === m[y][x + 1] && m[y][x] === m[y + 1][x] && m[y][x] === m[y + 1][x + 1]) p += 3;
  }
  p += Math.floor(Math.abs(escuros * 20 - tam * tam * 10) / (tam * tam)) * 10;
  return p;
}

// SVG do QR com a margem branca (4 módulos) que os leitores pedem.
function qrSvg(texto, titulo = 'QR code') {
  const m = qrGerar(texto), tam = m.length, borda = 4, total = tam + borda * 2;
  let d = '';
  for (let y = 0; y < tam; y++) for (let x = 0; x < tam; x++) if (m[y][x]) d += `M${x + borda},${y + borda}h1v1h-1z`;
  const t = String(titulo).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${total} ${total}" shape-rendering="crispEdges" role="img" aria-label="${t}">`
    + `<title>${t}</title><rect width="${total}" height="${total}" fill="#fff"/><path d="${d}" fill="#000"/></svg>`;
}
