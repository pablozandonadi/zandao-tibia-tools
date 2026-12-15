"""Timers "Ler do OBS": olha um ícone da barra de magias na Captura de jogo do OBS e lê o cooldown dele.

Só conversa com o OBS (obs-websocket 5, pedido GetSourceScreenshot = a mesma imagem da prévia/live). Não lê a
memória do Tibia, não injeta nada nele e não aperta tecla: o app só olha a imagem e avisa.

Como lê um ícone (32x32 px, do jeito que aparece na imagem do OBS):
- em cooldown o Tibia escurece o ícone e escreve o tempo que falta no meio (ex.: "39", "5.7"), em branco com
  contorno preto. Cada caractere é comparado com o desenho dele (GLIFOS): pixel branco onde o desenho tem traço e
  escuro logo em volta. Assim o número sai igual ao do jogo, já com o cooldown reduzido (ex.: pela bin);
- sem número: igual à foto do ícone pronto (guardada ao marcar) = pronta; bem mais escuro = em cooldown sem número
  legível; diferente = não confere (mouse em cima, barra mudou de lugar, outra tela).
"""
import base64
import io
import re
import threading
import time

from PIL import Image, ImageChops, ImageStat

import obs_live

TAMANHO = 32            # lado do ícone da barra de magias, em pixels da imagem do OBS
INTERVALO = 0.25        # leituras por segundo: 4
CLARO, ESCURO = 150, 100
NOTA_MINIMA = 0.9       # fração dos pixels de um caractere que precisa bater
LIMIAR_PRONTA = 10      # diferença média (0-255) para a foto do ícone pronto, comparando em 8x8 (some o ruído do JPEG)
LIMIAR_ESCURA = 0.85    # brilho em relação ao ícone pronto abaixo do qual é cooldown
TOPO_TEXTO = 12         # linha de cima do traço do número, num ícone de 32 px
CUSTO_MAXIMO = 45       # moldura em volta do ícone: acima disso não é um espaço da barra de magias

# Desenho dos caracteres do número de cooldown (8 linhas, '#' = traço branco), tirados de quadros reais do OBS
# (cada um apareceu igual de 19 a 138 vezes nas gravações de cooldown de um knight e de um sorcerer).
GLIFOS = {
    '0': ('.####.', '##..##', '##..##', '##..##', '##..##', '##..##', '##..##', '.####.'),
    '1': ('.##.', '###.', '.##.', '.##.', '.##.', '.##.', '.##.', '####'),
    '2': ('.####.', '##..##', '....##', '...##.', '..##..', '.##...', '##....', '######'),
    '3': ('.####.', '##..##', '....##', '..###.', '....##', '....##', '##..##', '.####.'),
    '4': ('....#.', '...##.', '..###.', '...##.', '#..##.', '######', '...##.', '...##.'),
    '5': ('.#####', '.##...', '.##...', '.####.', '....##', '....##', '##..##', '.####.'),
    '6': ('..###.', '.##...', '##....', '#####.', '##..##', '##..##', '##..##', '.####.'),
    '7': ('######', '....##', '...##.', '...##.', '..##..', '..##..', '.##...', '.##...'),
    '8': ('.####.', '##..##', '##..##', '.####.', '##..##', '##..##', '##..##', '.####.'),
    '9': ('.####.', '##..##', '##..##', '##..##', '.#####', '....##', '...##.', '.###..'),
    '.': ('..', '..', '..', '..', '..', '..', '##', '##'),
}


def _mascara(desenho):
    """Desenho -> (traço por linha, anel escuro por linha, nº de pixels, largura), em bits; o anel (1 px em volta do
    traço) faz o desenho começar 1 linha acima e 1 coluna à esquerda do traço."""
    pontos = {(x + 1, y + 1) for y, linha in enumerate(desenho) for x, c in enumerate(linha) if c == '#'}
    anel = {(x + dx, y + dy) for x, y in pontos for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))} - pontos
    altura = len(desenho) + 2
    traco = [sum(1 << x for x, y in pontos if y == linha) for linha in range(altura)]
    volta = [sum(1 << x for x, y in anel if y == linha) for linha in range(altura)]
    return traco, volta, len(pontos) + len(anel), max(len(linha) for linha in desenho) + 2


_MASCARAS = {}


def _mascaras():
    if len(_MASCARAS) != len(GLIFOS):
        _MASCARAS.clear()
        _MASCARAS.update({c: _mascara(d) for c, d in GLIFOS.items()})
    return _MASCARAS


def ler_numero(icone):
    """O número escrito no ícone, como texto ("38", "5.7"), ou None se não há número legível. icone: Image 32x32.
    O texto (e não um float) diz também a precisão: acima de 10 s o Tibia mostra só os segundos inteiros."""
    im = icone.convert('RGB')
    if im.size != (TAMANHO, TAMANHO):
        im = im.resize((TAMANHO, TAMANHO), Image.NEAREST)
    px = im.load()
    claro = [sum(1 << x for x in range(TAMANHO) if min(px[x, y]) > CLARO) for y in range(TAMANHO)]
    escuro = [sum(1 << x for x in range(TAMANHO) if max(px[x, y]) < ESCURO) for y in range(TAMANHO)]

    candidatos = []
    for c, (traco, volta, total, largura) in _mascaras().items():
        for y0 in range(TOPO_TEXTO - 2, TOPO_TEXTO + 1):      # o número fica numa altura fixa (±1 px)
            linhas = range(len(traco))
            if y0 + len(traco) > TAMANHO:
                continue
            for x0 in range(0, TAMANHO - largura + 1):
                ok = sum(((claro[y0 + i] >> x0) & traco[i]).bit_count() + ((escuro[y0 + i] >> x0) & volta[i]).bit_count()
                         for i in linhas)
                if ok >= NOTA_MINIMA * total:
                    candidatos.append((ok / total, total, x0, y0, c, largura))
    # os melhores primeiro (em empate, o desenho maior: um "8" bom vale mais que um "3" dentro dele)
    candidatos.sort(key=lambda k: (-k[0], -k[1]))
    escolhidos = []
    for nota, _, x0, y0, c, largura in candidatos:
        if escolhidos and y0 != escolhidos[0][2]:
            continue   # o número inteiro fica na mesma linha
        if any(x0 + 1 < x + w - 1 and x + 1 < x0 + largura - 1 for _, x, _, w in escolhidos):
            continue   # traços não se sobrepõem (o anel de um pode encostar no do outro)
        escolhidos.append((c, x0, y0, largura))
    escolhidos.sort(key=lambda k: k[1])
    # o número é um bloco só (até 4 colunas vazias entre caracteres, caso de "11"): um pedaço solto do desenho do
    # ícone fica de fora. E o Tibia escreve o número centralizado: bloco fora do centro é número tapado pela
    # setinha do mouse (ex.: só o "3" de "39"), e vale como não lido.
    grupos = []
    for c, x0, _, largura in escolhidos:
        esq, dir_ = x0 + 1, x0 + largura - 2          # colunas do traço
        if not grupos or esq - grupos[-1][-1][2] > 5:
            grupos.append([])
        grupos[-1].append((c, esq, dir_))
    for g in grupos:
        while g and g[0][0] == '.':
            g.pop(0)
        while g and g[-1][0] == '.':
            g.pop()
    for g in sorted(grupos, key=len, reverse=True):
        texto = ''.join(c for c, _, _ in g)
        if re.fullmatch(r'\d{1,3}(\.\d)?', texto) and abs((g[0][1] + g[-1][2]) / 2 - (TAMANHO - 1) / 2) <= 2:
            return texto
    return None


def _brilho(im):
    return ImageStat.Stat(im.convert('L')).mean[0]


def ler(icone, pronto):
    """Situação do ícone agora: ('cd', "38") | ('pronta', None) | ('escura', None) | ('nao_confere', None).
    pronto: foto do mesmo ícone sem cooldown (Image)."""
    numero = ler_numero(icone)
    if numero:
        return 'cd', numero
    icone, pronto = icone.convert('RGB'), pronto.convert('RGB')
    if pronto.size != icone.size:
        pronto = pronto.resize(icone.size)
    pequeno = (8, 8)   # média de blocos 4x4: ruído de compressão some, um cursor em cima do ícone não
    diferenca = ImageStat.Stat(ImageChops.difference(icone.resize(pequeno, Image.BOX), pronto.resize(pequeno, Image.BOX))
                               .convert('L')).mean[0]
    if diferenca <= LIMIAR_PRONTA:
        return 'pronta', None
    if _brilho(icone) < LIMIAR_ESCURA * max(1.0, _brilho(pronto)):
        return 'escura', None
    return 'nao_confere', None


# ---------------------------------------------------------------------------
# Item no slot (colar, anel): cargas ("348") ou tempo ("56m") escritos embaixo do item
# ---------------------------------------------------------------------------
SLOT_TOPO = 23          # linha de cima do número, num slot de 32 px (o número fica no canto de baixo, à direita)
SLOT_NOTA = 0.9         # fração mínima dos pixels de um dígito que precisam bater
# Dígitos do número do slot (fonte diferente da do cooldown das magias): 8 linhas, # = pixel cinza-claro.
# Tirados de 660 fotos do OBS do slot do colar (cargas) e do anel (minutos).
GLIFOS_SLOT = {
    '0': ('.####.', '##..##', '##..##', '##..##', '##..##', '##..##', '##..##', '.####.'),
    '1': ('.##.', '###.', '.##.', '.##.', '.##.', '.##.', '.##.', '####'),
    '2': ('.####.', '##..##', '....##', '...##.', '..##..', '.##...', '##....', '######'),
    '3': ('.####.', '##..##', '....##', '..###.', '....##', '....##', '##..##', '.####.'),
    '4': ('....#.', '...##.', '..###.', '.#.##.', '#..##.', '######', '...##.', '...##.'),
    '5': ('.#####', '.##...', '.##...', '.####.', '....##', '....##', '##..##', '.####.'),
    '6': ('..###.', '.##...', '##....', '#####.', '##..##', '##..##', '##..##', '.####.'),
    '7': ('######', '....##', '...##.', '...##.', '..##..', '..##..', '.##...', '.##...'),
    '8': ('.####.', '##..##', '##..##', '.####.', '##..##', '##..##', '##..##', '.####.'),
    '9': ('.####.', '##..##', '##..##', '##..##', '.#####', '....##', '...##.', '.###..'),
    'm': ('..........', '..........', '#####.###.', '##..##..##', '##..##..##', '##..##..##', '##..##..##', '##..##..##'),
}


def _cinza_claro(p):
    """Pixel do número: claro e sem cor. O desenho do item quase sempre tem cor (o dente do colar é bege)."""
    return min(p) > 140 and max(p) - min(p) < 25


def _linhas_slot(icone):
    im = icone.convert('RGB')
    if im.size != (TAMANHO, TAMANHO):
        im = im.resize((TAMANHO, TAMANHO), Image.NEAREST)
    px = im.load()
    return [[_cinza_claro(px[x, y]) for x in range(TAMANHO)] for y in range(TAMANHO)]


def _glifo_slot(claro, y0, x1):
    """O dígito que melhor termina na coluna x1: (nota, caractere, largura) ou None."""
    melhor = None
    for c, linhas in GLIFOS_SLOT.items():
        w = len(linhas[0])
        x0 = x1 - w + 1
        if x0 < 0:
            continue
        ok = sum((linhas[i][j] == '#') == claro[y0 + i][x0 + j] for i in range(8) for j in range(w))
        nota = ok / (8 * w)
        if nota >= SLOT_NOTA and (melhor is None or (nota, w) > (melhor[0], melhor[2])):
            melhor = (nota, c, w)
    return melhor


def _ler_linha_slot(claro, y0):
    """Lê da direita para a esquerda. Cada dígito pode terminar até 5 colunas antes de onde o anterior começa
    (espaço entre dígitos; o "1" é estreito e fica no meio do espaço de um dígito; a última coluna quase vazia
    do "4"; um pixel solto do item). Devolve (texto, nota, [(dígito, coluna onde ele começa), ...])."""
    colunas = [sum(claro[y0 + i][x] for i in range(8)) for x in range(TAMANHO)]
    x1 = next((x for x in range(TAMANHO - 1, TAMANHO // 3, -1) if colunas[x]), None)
    texto, notas, pecas = '', [], []
    while x1 is not None and x1 > 0:
        achados = [(g, x) for x in range(x1, max(-1, x1 - 6), -1) if (g := _glifo_slot(claro, y0, x))]
        if not achados:
            break
        (nota, c, w), x = max(achados, key=lambda k: (k[0][0], k[1]))
        texto, x1 = c + texto, x - w
        pecas.insert(0, (c, x - w + 1))
        notas.append(nota)
    return texto, (sum(notas) / len(notas) if notas else 0), pecas


def _contorno_slot(claro, y0, pecas):
    """O número do Tibia tem contorno escuro: logo acima e logo abaixo de cada coluna de cada dígito não pode ter
    nada claro. Isso acerta a altura do número mesmo com o desenho do item encostado nele (a caveira branca de um
    colar, o pingente do Garlic Necklace entre o "1" e o "2", uma pedra clara ao lado)."""
    for c, x0 in pecas:
        linhas = GLIFOS_SLOT[c]
        for j in range(len(linhas[0])):
            coluna = [linhas[i][j] == '#' for i in range(8)]
            if not any(coluna):
                continue
            topo, fundo = coluna.index(True), 7 - coluna[::-1].index(True)
            if claro[y0 + topo - 1][x0 + j] or (y0 + fundo + 1 < len(claro) and claro[y0 + fundo + 1][x0 + j]):
                return False
    return True


def ler_contagem(icone):
    """Cargas ou tempo embaixo do item do slot: "348" (cargas), "56m" (minutos), ou None se não há número legível."""
    claro = _linhas_slot(icone)
    melhor = ('', 0)
    for y0 in (SLOT_TOPO - 1, SLOT_TOPO, SLOT_TOPO + 1):
        texto, nota, _ = _ler_linha_slot(claro, y0)
        if texto and (len(texto), nota) > (len(melhor[0]), melhor[1]):
            melhor = (texto, nota)
    texto = melhor[0]
    if not texto or not texto[0].isdigit() or 'm' in texto[:-1]:
        return None
    return texto


def tem_texto_slot(icone):
    """Há um número embaixo do item, mesmo que num formato que o leitor não conhece (ex.: horas)."""
    claro = _linhas_slot(icone)
    return sum(claro[y][x] for y in range(SLOT_TOPO - 1, min(TAMANHO, SLOT_TOPO + 9)) for x in range(TAMANHO // 3, TAMANHO)) >= 12


SLOT_TROCA = 0.15      # fração do desenho que mudou bastante: acima disso é outra coisa no slot (o anel animado muda até 9%)


def _desenho_slot(icone):
    """Só o desenho do item (sem a faixa do número), em RGB e 32 px."""
    im = icone.convert('RGB')
    if im.size != (TAMANHO, TAMANHO):
        im = im.resize((TAMANHO, TAMANHO), Image.NEAREST)
    return im.crop((0, 0, TAMANHO, SLOT_TOPO))


def _vivos(desenho):
    """Pixels com cor ou claros. O slot vazio é só o fundo cinza e a silhueta apagada: 0. Um item: dezenas."""
    b = desenho.tobytes()
    return sum((max(p) - min(p) > 40) or (sum(p) > 390) for p in zip(b[0::3], b[1::3], b[2::3]))


def ler_slot(icone, item):
    """Situação do slot agora: ('conta', "348") com o número; ('conta', None) com um número que não sei ler;
    ('vazio', None) sem número e sem o item (o slot vazio, ou outra coisa no lugar: acabou, sumiu ou descarregou);
    ('nao_confere', None) sem número mas com o mesmo item (um cursor tapando o número, por exemplo).
    item: foto do slot com o item equipado (Image)."""
    texto = ler_contagem(icone)
    if texto or tem_texto_slot(icone):
        return 'conta', texto
    a, b = _desenho_slot(icone), _desenho_slot(item)
    if _vivos(a) < max(8, _vivos(b) // 4):
        return 'vazio', None
    mudou = sum(p > 40 for p in ImageChops.difference(a, b).convert('L').tobytes()) / (a.width * a.height)
    return ('vazio' if mudou > SLOT_TROCA else 'nao_confere'), None


SLOT_DIREITA = 30       # última coluna do número, num slot de 32 px


def encaixar_slot(imagem, x, y):
    """O quadrado do slot (colar, anel) em volta do clique, alinhado pelo número embaixo do item: ele fica sempre
    nas linhas SLOT_TOPO..+7 e termina na coluna SLOT_DIREITA. None se não há um número legível ali perto."""
    base = encaixar(imagem, x, y) or (int(x) - TAMANHO // 2, int(y) - TAMANHO // 2)
    folga = 10
    rx, ry = base[0] - folga, base[1] - folga
    lado = TAMANHO + 2 * folga
    regiao = imagem.convert('RGB').crop((rx, ry, rx + lado, ry + lado))
    px = regiao.load()
    claro = [[_cinza_claro(px[i, j]) for i in range(lado)] for j in range(lado)]
    melhor = None
    for dy in range(2 * folga + 1):
        for dx in range(2 * folga + 1):
            x0, y0 = rx + dx, ry + dy
            if x0 < 0 or y0 < 0 or x0 + TAMANHO > imagem.width or y0 + TAMANHO > imagem.height:
                continue
            linhas = [claro[dy + j][dx:dx + TAMANHO] for j in range(TAMANHO)]
            faixa = range(SLOT_TOPO, SLOT_TOPO + 8)
            # teste rápido: o número termina na coluna certa
            if not any(linhas[j][SLOT_DIREITA] for j in faixa) or any(linhas[j][SLOT_DIREITA + 1] for j in faixa):
                continue
            texto, nota, pecas = _ler_linha_slot(linhas, SLOT_TOPO)
            if not _contorno_slot(linhas, SLOT_TOPO, pecas):
                continue
            if texto and texto[0].isdigit() and (melhor is None or (len(texto), nota) > melhor[0]):
                melhor = ((len(texto), nota), (x0, y0, x0 + TAMANHO, y0 + TAMANHO))
    return melhor[1] if melhor else None


def encaixar(imagem, x, y, tamanho=TAMANHO):
    """O quadrado do ícone em volta do ponto clicado: (x0, y0, x1, y1). As 4 linhas logo fora do ícone são a moldura
    do espaço da barra, quase lisas, enquanto o desenho do ícone varia muito: fica o quadrado de moldura mais lisa."""
    cinza = imagem.convert('L')
    w, h = cinza.size
    px = cinza.load()
    x, y = int(x), int(y)
    melhor = None
    for x0 in range(max(1, x - tamanho + 1), min(w - tamanho - 1, x) + 1):
        for y0 in range(max(1, y - tamanho + 1), min(h - tamanho - 1, y) + 1):
            custo = 0.0
            for linha in ([px[i, y0 - 1] for i in range(x0, x0 + tamanho)],
                          [px[i, y0 + tamanho] for i in range(x0, x0 + tamanho)],
                          [px[x0 - 1, j] for j in range(y0, y0 + tamanho)],
                          [px[x0 + tamanho, j] for j in range(y0, y0 + tamanho)]):
                media = sum(linha) / tamanho
                custo += sum(abs(v - media) for v in linha) / tamanho
            if melhor is None or custo < melhor[0]:
                melhor = (custo, (x0, y0, x0 + tamanho, y0 + tamanho))
    if not melhor or melhor[0] > CUSTO_MAXIMO:   # nenhuma moldura em volta (ex.: ícones menores e colados)
        return None
    return melhor[1]


def mirrors_na_foto(recortes, largura, altura):
    """Onde os Mirrors aparecem na foto do OBS. O Mirror é uma janela por cima do Tibia: a Captura de jogo do OBS
    não pega ela, só o ícone original. Para cada Mirror visível: nome, retângulo da cópia (x0, y0, x1, y1) e o centro
    do original, tudo em pixels da foto (o Mirror guarda em pixels da janela do Tibia, em 'contexto')."""
    achados = []
    for r in recortes or []:
        try:
            if not r.get('visivel', True):
                continue
            o, d, ctx = r['origem'], r['destino'], r.get('contexto') or {}
            sx = largura / ctx['w'] if ctx.get('w') else 1.0
            sy = altura / ctx['h'] if ctx.get('h') else 1.0
            escala = float(r.get('escala') or 1)
            x0, y0 = d['x'] * sx, d['y'] * sy
            achados.append({'nome': str(r.get('nome') or 'Mirror'),
                            'x0': round(x0), 'y0': round(y0),
                            'x1': round(x0 + o['w'] * escala * sx), 'y1': round(y0 + o['h'] * escala * sy),
                            'cx': round((o['x'] + o['w'] / 2) * sx), 'cy': round((o['y'] + o['h'] / 2) * sy)})
        except (AttributeError, KeyError, TypeError, ValueError, ZeroDivisionError):
            continue
    return achados


def png_b64(imagem):
    buf = io.BytesIO()
    imagem.save(buf, 'PNG')
    return base64.b64encode(buf.getvalue()).decode()


def de_b64(texto):
    return Image.open(io.BytesIO(base64.b64decode(texto))).convert('RGB')


# ---------------------------------------------------------------------------
# Conversa com o OBS
# ---------------------------------------------------------------------------
class ErroObs(Exception):
    """Motivo para a pessoa (em português), ex.: OBS fechado, WebSocket desligado, sem Captura de jogo."""


def conectar():
    c = obs_live.conexao_obs()
    if c is None:
        raise ErroObs('Não achei a configuração do OBS neste PC (o OBS está instalado?).')
    if not c['ativo']:
        raise ErroObs('Ligue o WebSocket do OBS: Ferramentas › Configurações do servidor WebSocket › Ativar.')
    try:
        return obs_live._ObsWs(c['porta'], c['senha'], timeout=4)
    except ConnectionError as e:
        if '4009' in str(e):
            raise ErroObs('O OBS recusou a senha: abra Ferramentas › Configurações do servidor WebSocket e clique em OK.') from e
        raise ErroObs('Sem conexão com o OBS: ele está aberto?') from e
    except OSError as e:
        raise ErroObs('Sem conexão com o OBS: ele está aberto?') from e


def achar_fonte(ws):
    """Nome da Captura de jogo do Tibia no OBS (a que aponta para o client.exe), ou None."""
    capturas = [i['inputName'] for i in ws.pedir('GetInputList', {}).get('inputs', []) if i.get('inputKind') == 'game_capture']
    for nome in capturas:
        try:
            janela = str(ws.pedir('GetInputSettings', {'inputName': nome}).get('inputSettings', {}).get('window', ''))
        except RuntimeError:
            continue
        if 'client.exe' in janela.lower() or 'tibia' in janela.lower():
            return nome
    for nome in capturas:
        if 'tibia' in nome.lower():
            return nome
    return None


def foto(ws, fonte):
    """A imagem da fonte no OBS, no tamanho real (Image RGB)."""
    r = ws.pedir('GetSourceScreenshot', {'sourceName': fonte, 'imageFormat': 'jpg', 'imageCompressionQuality': 92})
    return Image.open(io.BytesIO(base64.b64decode(r['imageData'].split(',', 1)[1]))).convert('RGB')


def foto_agora():
    """Uma foto avulsa (para escolher o ícone): (Image, nome da fonte). Levanta ErroObs com o motivo."""
    ws = conectar()
    try:
        fonte = achar_fonte(ws)
        if not fonte:
            raise ErroObs('Não achei a Captura de jogo do Tibia no OBS (fonte "Captura de jogo" apontando para o Tibia).')
        im = foto(ws, fonte)
    finally:
        ws.fechar()
    if _brilho(im) < 3:
        raise ErroObs('A imagem do Tibia no OBS está preta: deixe a cena com a Captura de jogo aberta e o Tibia na tela.')
    return im, fonte


class Leitor:
    """Lê os ícones marcados enquanto houver timer "Ler do OBS" ligado.
    ao_ler(id, situacao, texto, quando) é chamada a cada leitura; status diz como está a conexão.
    ritmo() diz quantos segundos esperar entre o começo de uma foto e o da próxima (0 = uma atrás da outra,
    ~7 por segundo); sem ritmo, INTERVALO."""

    def __init__(self, ao_ler, ritmo=None):
        self._ao_ler = ao_ler
        self._ritmo = ritmo
        self._icones = {}        # id -> (caixa, Image do ícone pronto)
        self._trava = threading.Lock()
        self._acordar = threading.Event()
        self._thread = None
        self.status = ''         # '' = lendo; senão, o motivo de não estar lendo

    def definir(self, icones):
        """icones: {id: (caixa, Image pronta[, "slot"])}: "slot" lê as cargas/o tempo de um item (ler_slot), senão o
        cooldown de uma magia (ler). Vazio = para de ler (e fecha a conexão)."""
        with self._trava:
            self._icones = dict(icones)
            if self._icones and self._thread is None:
                self._thread = threading.Thread(target=self._rodar, name='leitor-obs', daemon=True)
                self._thread.start()
        self._acordar.set()

    def _rodar(self):
        ws, fonte, espera = None, None, 0.0
        while True:
            with self._trava:
                icones = dict(self._icones)
                if not icones:
                    self._thread = None   # dentro da trava: um definir() logo depois cria outra thread
                    break
            if time.monotonic() < espera:
                self._acordar.wait(0.5)
                self._acordar.clear()
                continue
            try:
                if ws is None:
                    ws = conectar()
                    fonte = achar_fonte(ws)
                    if not fonte:
                        raise ErroObs('Não achei a Captura de jogo do Tibia no OBS.')
                quando = time.monotonic()
                im = foto(ws, fonte)
                self.status = ''
                for tid, (caixa, pronto, *tipo) in icones.items():
                    if caixa[2] > im.width or caixa[3] > im.height:
                        self._ao_ler(tid, 'nao_confere', None, quando)
                        continue
                    situacao, segundos = (ler_slot if tipo == ['slot'] else ler)(im.crop(tuple(caixa)), pronto)
                    self._ao_ler(tid, situacao, segundos, quando)
                resto = (self._ritmo() if self._ritmo else INTERVALO) - (time.monotonic() - quando)
                if resto > 0:
                    self._acordar.wait(resto)   # definir() acorda antes (timer novo, troca de personagem)
                    self._acordar.clear()
            except Exception as e:   # OBS fechou, senha trocou, fonte sumiu: tenta de novo em 5 s
                self.status = str(e) if isinstance(e, ErroObs) else 'Sem conexão com o OBS: ele está aberto?'
                for tid in icones:
                    self._ao_ler(tid, 'sem_obs', None, time.monotonic())
                if ws:
                    try:
                        ws.fechar()
                    except Exception:
                        pass
                ws, espera = None, time.monotonic() + 5
        if ws:
            try:
                ws.fechar()
            except Exception:
                pass
        self.status = ''
