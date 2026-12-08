"""Rodas (Wheel of Destiny): o usuário cadastra as rodas dele (título + código do planner do tibia.com) em Configurações
e escolhe qual usou em cada hunt.

- rodas.json: {"formato": "zandao-tibia-tools-rodas", "rodas": [{"id", "titulo", "codigo", "vocacao"}]}
- Na hunt salva: "roda": {"titulo", "codigo"} (cópia, para a hunt não mudar se a roda for apagada/renomeada);
  {} = sem roda; sem o campo = não informada (hunts antigas).
- O código do planner: 1ª letra = vocação (K, P, S, D, M) e o resto é o conteúdo da roda (formato do próprio planner).
- A visualização usa o planner do próprio tibia.com: cada PC baixa os arquivos dele (static.tibia.com) na primeira vez e
  guarda em cache_roda/. Nada disso vai para o GitHub nem para o instalador.
- O app pode pôr "~G" + 3 dígitos por vessel (grau de cada mod de gema: 0 = I ... 3 = IV) no fim do código: o planner do
  tibia.com só calcula o grau IV, e a tela (web/roda.js) refaz os números com os graus escolhidos. O link para o tibia.com
  vai sem esse final.
- Código "W26." + JSON em base64url ({"vocation", "points", ...}): o formato que o Optimizer gerava (pontos de cada fatia, na
  ordem da prévia da comunidade). Continua aceito; a tela converte para o planner oficial ao abrir (web/roda.js).
"""

import base64
import json
import os
import re
import sys
import threading
import time
import urllib.request
import uuid
import zlib

from app_paths import data_dir, install_dir, resource_dir
BASE_DIR = data_dir()

RODAS_PATH = os.path.join(BASE_DIR, "rodas.json")
PASTA_CACHE = os.path.join(BASE_DIR, "cache_roda")
RESUMO_PATH = os.path.join(BASE_DIR, "cache_roda_resumo.json")
VERSAO_RESUMO = 5   # 2: uma linha por elemento do planner; 3: tudo refeito no planner oficial; 4: com o desenho da roda (Twitch);
                    # 5: o desenho leva as gemas (vessels) e o resumo vem com os graus de verdade dos mods
FORMATO = "zandao-tibia-tools-rodas"

STATIC = "https://static.tibia.com/"
HEADERS = {"User-Agent": "ZandaoTibiaTools/1.0 (+desktop app)"}
# Versão dos arquivos do planner que o app usa. A cópia de cada PC só é baixada de novo quando este valor muda: quando o
# tibia.com trocar a roda, o usuário avisa e a versão sobe aqui (sem checagem automática). 2026-12-08: roda do update
# de inverno (vessels), o planner passou a exigir a caixa dos vessels.
VERSAO_PLANNER = "2026-12-08"
# nome local -> endereço no static.tibia.com
ARQUIVOS = {
    "skillgrid.js": "javascripts/wheelofdestiny/skillgrid.js",
    "planner.js": "javascripts/wheelofdestiny/wheelofdestinyplanner.min.js",
    "strings.json": "javascripts/wheelofdestiny/SkillwheelStringsJsonLibrary.json",
    "jquery.js": "javascripts/jquery.min.js",
}
# o que cada arquivo precisa conter (para não guardar uma página de erro ou de verificação no lugar do script)
MARCADORES = {"skillgrid.js": "createModule", "planner.js": "runWodPlanner", "strings.json": "SmallPerkInfos", "jquery.js": "jQuery"}

VOCACOES = {"K": "Knight", "P": "Paladin", "S": "Sorcerer", "D": "Druid", "M": "Monk"}
_CODIGO_NA_URL = re.compile(r"code=([-_.~a-zA-Z0-9]+)")
_CODIGO = re.compile(r"^[-_.~a-zA-Z0-9]{8,256}$")
_W26_NA_URL = re.compile(r"build=(W26\.[-_a-zA-Z0-9]+)")
_W26 = re.compile(r"^W26\.[-_a-zA-Z0-9]{16,20000}$")
_trava = threading.Lock()


# ---------------------------------------------------------------------------
# código
# ---------------------------------------------------------------------------
def _vocacao_w26(codigo):
    """Vocação de um código "W26." (JSON em base64url), ou None se o código não abrir."""
    try:
        b64 = codigo[4:].replace("-", "+").replace("_", "/")
        dados = json.loads(base64.b64decode(b64 + "=" * (-len(b64) % 4), validate=True).decode("utf-8"))
        voc = dados.get("vocation") if isinstance(dados, dict) else None
    except (ValueError, UnicodeDecodeError):
        return None
    return voc.title() if isinstance(voc, str) and voc.title() in VOCACOES.values() else None


def validar_codigo(txt):
    """Aceita o código puro ou o link do planner (o do tibia.com ou o da roda nova, "#build=W26..."); devolve o código ou None."""
    if not isinstance(txt, str):
        return None
    t = txt.strip()
    m = _W26_NA_URL.search(t) or _CODIGO_NA_URL.search(t)
    if m:
        t = m.group(1)
    if t.startswith("W26."):
        return t if _W26.match(t) and _vocacao_w26(t) else None
    if not _CODIGO.match(t) or t[0] not in VOCACOES:
        return None
    return t


def vocacao_do_codigo(codigo):
    if (codigo or "").startswith("W26."):
        return _vocacao_w26(codigo)
    return VOCACOES.get((codigo or "")[:1])


# ---------------------------------------------------------------------------
# cadastro (rodas.json)
# ---------------------------------------------------------------------------
def _ler(caminho=None):
    try:
        with open(caminho or RODAS_PATH, "r", encoding="utf-8") as f:
            d = json.load(f)
        rodas = d.get("rodas", []) if isinstance(d, dict) else []
    except (OSError, json.JSONDecodeError):
        rodas = []
    return [r for r in rodas if isinstance(r, dict) and r.get("id") and validar_codigo(r.get("codigo"))]


def _gravar(rodas, caminho=None):
    caminho = caminho or RODAS_PATH
    tmp = caminho + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"formato": FORMATO, "rodas": rodas}, f, ensure_ascii=False, indent=1)
    os.replace(tmp, caminho)


def listar(caminho=None):
    return _ler(caminho)


def obter(id_, caminho=None):
    return next((r for r in _ler(caminho) if r["id"] == id_), None)


def adicionar(titulo, codigo, caminho=None, personagem=""):
    """Cadastra uma roda (vinculada ao personagem, se vier). Levanta ValueError se o código não for válido. Título vazio vira "Roda <vocação>"."""
    cod = validar_codigo(codigo)
    if not cod:
        raise ValueError("Esse código não parece ser de uma roda: cole o código do planner (ex.: K0Y2AgDP4jAQA) ou o link dele.")
    voc = vocacao_do_codigo(cod)
    r = {"id": uuid.uuid4().hex, "titulo": (titulo or "").strip()[:60] or f"Roda {voc}", "codigo": cod, "vocacao": voc,
         "personagem": (personagem or "").strip()[:40]}
    with _trava:
        rodas = _ler(caminho)
        rodas.append(r)
        _gravar(rodas, caminho)
    return r


def atualizar_codigo(id_, codigo, caminho=None):
    """Troca o código de uma roda já cadastrada (depois de editá-la no planner). Devolve a roda nova, None se não existir,
    e levanta ValueError se o código não for válido (a roda fica como estava)."""
    cod = validar_codigo(codigo)
    if not cod:
        raise ValueError("Esse código não parece ser de uma roda.")
    with _trava:
        rodas = _ler(caminho)
        r = next((x for x in rodas if x["id"] == id_), None)
        if not r:
            return None
        r["codigo"], r["vocacao"] = cod, vocacao_do_codigo(cod)
        _gravar(rodas, caminho)
        return r


def vincular(id_, personagem, caminho=None):
    """Liga a roda a um personagem ("" = sem personagem, fica entre as antigas). False se a roda não existe."""
    with _trava:
        rodas = _ler(caminho)
        r = next((x for x in rodas if x["id"] == id_), None)
        if not r:
            return False
        r["personagem"] = (personagem or "").strip()[:40]
        _gravar(rodas, caminho)
        return True


def renomear(id_, titulo, caminho=None):
    with _trava:
        rodas = _ler(caminho)
        r = next((x for x in rodas if x["id"] == id_), None)
        if not r:
            return False
        r["titulo"] = (titulo or "").strip()[:60] or f"Roda {r.get('vocacao') or ''}".strip()
        _gravar(rodas, caminho)
        return True


def remover(id_, caminho=None):
    with _trava:
        rodas = _ler(caminho)
        resto = [r for r in rodas if r["id"] != id_]
        if len(resto) == len(rodas):
            return False
        _gravar(resto, caminho)
        return True


# ---------------------------------------------------------------------------
# resumo da roda (os perks que o planner oficial calcula), guardado por código para o Combat Stats
# ---------------------------------------------------------------------------
def limpar_desenho(desenho):
    """O desenho da roda que o planner manda, conferido: {"f": 36 fatias [pontos, máximo, liberada, ícone do meio, ícone
    pequeno] (QTL0..QTL8, QTR, QBL, QBR), "c": 4 cantos [nível, preenchimento em milésimos, ícone grande] (TL, TR, BL, BR),
    "v" (opcional): até 12 vessels [liberado, nível, moldura, gema + 1, mod 1 + 1, mod 2 + 1, supremo + 1, grau do mod 1,
    do mod 2, do supremo] (0 = sem gema / sem mod; grau 0 = I ... 3 = IV)}.
    None se não prestar ("v" torto só fica de fora). A extensão da Twitch (js/codec.js) confere do mesmo jeito; mudou aqui, muda lá."""
    if not isinstance(desenho, dict):
        return None
    f, c = desenho.get("f"), desenho.get("c")
    if not isinstance(f, list) or len(f) != 36 or not isinstance(c, list) or len(c) != 4:
        return None

    def numeros(lista, tam, tetos):
        if not isinstance(lista, list) or len(lista) != tam:
            return None
        if not all(isinstance(x, int) and not isinstance(x, bool) and 0 <= x <= t for x, t in zip(lista, tetos)):
            return None
        return list(lista)

    fatias = [numeros(x, 5, (1000, 1000, 1, 255, 255)) for x in f]
    cantos = [numeros(x, 3, (9, 1000, 255)) for x in c]
    if None in fatias or None in cantos:
        return None
    saida = {"f": fatias, "c": cantos}
    v = desenho.get("v")
    if isinstance(v, list) and 0 < len(v) <= 12:
        vessels = [numeros(x, 10, (1, 2, 255, 255, 255, 255, 255, 3, 3, 3)) for x in v]
        if None not in vessels:
            saida["v"] = vessels
    return saida


def resumo_guardar(codigo, secoes, caminho=None, desenho=None):
    """Guarda as seções do resumo ([{"titulo", "linhas"}]) do código, com o desenho da roda (se veio e presta).
    False se o código ou o resumo não prestar."""
    cod = validar_codigo(codigo)
    if not cod or not isinstance(secoes, list):
        return False
    limpas = []
    for s in secoes[:8]:
        if not isinstance(s, dict) or not isinstance(s.get("linhas"), list):
            continue
        linhas = [x.strip()[:200] for x in s["linhas"][:60] if isinstance(x, str) and x.strip()]
        limpas.append({"titulo": (s.get("titulo") or "").strip()[:80] if isinstance(s.get("titulo"), str) else "", "linhas": linhas})
    if not limpas:
        return False
    caminho = caminho or RESUMO_PATH
    with _trava:
        try:
            with open(caminho, "r", encoding="utf-8") as f:
                dados = json.load(f)
        except (OSError, json.JSONDecodeError):
            dados = {}
        if not isinstance(dados, dict):
            dados = {}
        dados[cod] = {"v": VERSAO_RESUMO, "secoes": limpas, "t": time.time()}
        d = limpar_desenho(desenho)
        if d:
            dados[cod]["d"] = d
        tmp = caminho + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(dados, f, ensure_ascii=False)
        os.replace(tmp, caminho)
    return True


def _resumo_item(codigo, caminho=None):
    try:
        with open(caminho or RESUMO_PATH, "r", encoding="utf-8") as f:
            item = json.load(f).get(validar_codigo(codigo) or "") or {}
        return item if isinstance(item, dict) and item.get("v") == VERSAO_RESUMO else {}
    except (OSError, json.JSONDecodeError, AttributeError):
        return {}


def resumo_obter(codigo, caminho=None):
    return _resumo_item(codigo, caminho).get("secoes")


def desenho_obter(codigo, caminho=None):
    """O desenho da roda guardado com o resumo (None se o planner ainda não mandou)."""
    return limpar_desenho(_resumo_item(codigo, caminho).get("d"))


# ---------------------------------------------------------------------------
# código para a extensão da Twitch (hover na live)
# ---------------------------------------------------------------------------
_VALOR_TWITCH = re.compile(r"^(?:[+-]?[0-9][0-9,]*(?:[.][0-9]+)?%?|Locked|Stage [0-9]+|[IVX]+)$")
_ZERO_TWITCH = re.compile(r"^(?:[+-]?0+(?:[.,]0+)?%?|Locked|Stage 0)$")


def _pares_resumo(linhas):
    """[[nome, valor]] de uma seção do resumo (nome e valor vêm seguidos); zero e "Locked" ficam de fora."""
    itens = [x.strip() for x in linhas if isinstance(x, str) and x.strip() and x.strip().lower() != "none"]
    pares, i = [], 0
    while i < len(itens):
        nome = itens[i]
        val = itens[i + 1] if i + 1 < len(itens) else None
        if val is not None and _VALOR_TWITCH.match(val) and not _VALOR_TWITCH.match(nome):
            pares.append([nome, val])
            i += 2
            continue
        if not _VALOR_TWITCH.match(nome):
            pares.append([nome, ""])   # texto sem valor (ex.: "Spell X: efeito")
        i += 1
    return [p for p in pares if not _ZERO_TWITCH.match(p[1])]


def codigo_twitch(roda, secoes, desenho=None):
    """"TTR1." + base64url(deflate cru do JSON compacto): a roda para colar na configuração da extensão da Twitch.

    {"t": título, "v": vocação (minúsculas), "s": [[título da seção, [[nome, valor], ...]], ...], "d": desenho (opcional,
    ver limpar_desenho: a extensão desenha a roda como no planner)}, só com o que a roda
    dá de verdade (sem zeros nem "Locked"), porque a Twitch guarda no máximo 5 KB por canal (junto com o set e as magias).
    "" = sem resumo (o planner ainda não calculou) ou roda vazia.
    A extensão (projeto twitch-tibia-overlay, js/codec.js) lê esse formato; mudou aqui, muda lá."""
    roda = roda if isinstance(roda, dict) else {}
    secs = []
    for s in (secoes or [])[:8]:
        if not isinstance(s, dict) or not isinstance(s.get("linhas"), list):
            continue
        pares = _pares_resumo(s["linhas"])[:40]
        if pares:
            titulo = s.get("titulo") if isinstance(s.get("titulo"), str) else ""
            secs.append([titulo.strip()[:40], [[n[:60], v[:24]] for n, v in pares]])
    if not secs:
        return ""
    voc = vocacao_do_codigo(roda.get("codigo"))
    compacto = {"t": (roda.get("titulo") or "Roda")[:60], "s": secs, **({"v": voc.lower()} if voc else {})}
    d = limpar_desenho(desenho)
    if d:
        compacto["d"] = d
    comp = zlib.compressobj(9, zlib.DEFLATED, -15)   # -15 = deflate cru, o "deflate-raw" do navegador
    dados = comp.compress(json.dumps(compacto, ensure_ascii=False, separators=(",", ":")).encode("utf-8")) + comp.flush()
    return "TTR1." + base64.urlsafe_b64encode(dados).decode("ascii").rstrip("=")


# ---------------------------------------------------------------------------
# a roda dentro da hunt
# ---------------------------------------------------------------------------
def normalizar_roda(valor):
    """{"titulo", "codigo"} válido; {} = sem roda (informado); None continua None (não informada)."""
    if valor is None:
        return None
    if not isinstance(valor, dict):
        return {}
    cod = validar_codigo(valor.get("codigo"))
    if not cod:
        return {}
    titulo = valor.get("titulo").strip()[:60] if isinstance(valor.get("titulo"), str) else ""
    return {"titulo": titulo or f"Roda {vocacao_do_codigo(cod)}", "codigo": cod}


def rotulo_roda(roda):
    if roda is None:
        return "Roda não informada"
    if not roda:
        return "Sem roda"
    return f"Roda: {roda.get('titulo') or 'sem título'}"


# ---------------------------------------------------------------------------
# arquivos do planner (baixados do tibia.com por cada PC)
# ---------------------------------------------------------------------------
def _baixar(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=30) as r:
        return r.read()


def _esquecer_resumos_do_planner(caminho=None):
    """O planner do tibia.com mudou: os resumos que ele calculou ficaram velhos e saem (ele calcula de novo ao abrir a roda).
    Vale também para um código antigo: o planner converte sozinho para a roda atual."""
    with _trava:
        try:
            os.remove(caminho or RESUMO_PATH)
        except OSError:
            pass


def arquivos_planner(pasta=None, baixar=None, resumos=None):
    """{"ok": True, "arquivos": {nome: texto}, "mudou": bool} com os arquivos do planner oficial.

    Cada PC guarda uma cópia (cache_roda/) e só baixa de novo quando VERSAO_PLANNER muda (versao.txt da cópia é outro).
    Ao trocar de versão, os resumos calculados com o planner velho saem do cache (mudou=True). Se o download falhar,
    usa a cópia velha e tenta de novo na próxima vez. {"ok": False, "erro": ...} se faltar arquivo e não der para baixar."""
    pasta = pasta or PASTA_CACHE
    baixar = baixar or _baixar
    marca = os.path.join(pasta, "versao.txt")
    arquivos, faltando, mudou = {}, [], False
    with _trava:
        os.makedirs(pasta, exist_ok=True)
        try:
            with open(marca, "r", encoding="utf-8") as f:
                versao = f.read().strip()
        except OSError:
            versao = ""
        if versao != VERSAO_PLANNER:
            novos = {}
            try:
                for nome, rel in ARQUIVOS.items():
                    dados = baixar(STATIC + rel)
                    if MARCADORES[nome].encode("utf-8") not in dados:
                        raise ValueError(f"{nome}: conteúdo inesperado")
                    novos[nome] = dados
            except Exception:
                novos = {}   # tudo ou nada: não mistura arquivo novo com velho; fica com a cópia velha, se houver
            if novos:
                for nome, dados in novos.items():
                    tmp = os.path.join(pasta, nome + ".tmp")
                    with open(tmp, "wb") as f:
                        f.write(dados)
                    os.replace(tmp, os.path.join(pasta, nome))
                with open(marca, "w", encoding="utf-8") as f:
                    f.write(VERSAO_PLANNER)
                mudou = True   # versão nova: os resumos guardados eram do planner velho
        for nome in ARQUIVOS:
            caminho = os.path.join(pasta, nome)
            if os.path.isfile(caminho):
                with open(caminho, "r", encoding="utf-8-sig") as f:
                    arquivos[nome] = f.read()
            else:
                faltando.append(nome)
    if mudou:
        _esquecer_resumos_do_planner(resumos)
    if faltando:
        return {"ok": False, "erro": "Não consegui baixar o planner da roda do tibia.com. Confira a internet e tente de novo."}
    return {"ok": True, "arquivos": arquivos, "mudou": mudou}
