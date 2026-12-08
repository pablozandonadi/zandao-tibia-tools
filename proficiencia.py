"""Proficiência de arma (Weapon Proficiency) e Perk Shaping Options, da TibiaWiki em português (tibiawiki.com.br).

Os ícones vêm da TibiaWiki em inglês (Fandom): as imagens do tibiawiki.com.br ficaram atrás da tela "Just a moment"
da Cloudflare e não carregam nem no navegador. O nome do ícone de lá ("Type_Skill_Axe") vira o da Fandom ("Axe Skill
Bonus") por regra, e a Fandom devolve o recorte pronto de cada ícone (folha de sprites, endereço "window-crop").

- Cada arma tem 7 níveis (colunas) de perks, com 1 a 3 opções por coluna: o jogador usa UMA por coluna (a 1ª é o padrão).
- Perk Shaping (Summer Update 2026): troca o perk de uma coluna por uma das ~184 opções, com rank de 0 a 10.
  Troca 1 exige ao menos 1 nível de proficiência; a Troca 2 exige Maestria. Valor no rank r = reta entre o rank 0 e o rank 10.
- Na arma do set: item["perks"] (colunas lidas da wiki) e item["prof"] = {"nivel": 0..7, "maestria": bool,
  "escolhas": [índice da opção por coluna], "trocas": [{"coluna", "opcao", "rank"}]}.
Quem usa: stats_set.somar (soma no Combat Stats), web_api (set_perks / set_shaping), web/sets.js (editor da arma).
"""

import json
import os
import re
import sys
import threading
import time
import urllib.parse
import urllib.request

import monstros

from app_paths import data_dir, install_dir, resource_dir
BASE_DIR = data_dir()

CACHE_PATH = os.path.join(BASE_DIR, "cache_proficiencia.json")
VALIDADE = 30 * 86400
VERSAO_CACHE = 3   # 2: perks com "aug", opções com "modifier" e os endereços dos ícones; 3: ícones da Fandom
WIKI = "https://www.tibiawiki.com.br/api.php"
HEADERS = {"User-Agent": "ZandaoTibiaTools/1.0 (+desktop app)"}
WIKI_EN = "https://tibia.fandom.com/api.php"
NIVEIS = 7
MAX_RANK = 10
_PERK = re.compile(r"\{\{Weapon Perk\|([^|{}]*)\|([^|{}]*)\|(.*?)\}\}", re.S)
_NUMERO = re.compile(r"^\s*([+-]?\d+(?:[.,]\d+)?)(%?)\s*(.*)$", re.S)
_trava = threading.Lock()


# ---------------------------------------------------------------------------
# leitura do texto da wiki
# ---------------------------------------------------------------------------
def perks_da_wikitext(wikitext):
    """Colunas de perks de uma arma: [[{"tipo", "texto"}, ...], ...] (uma lista por nível); [] se a página não tem proficiência."""
    campos = monstros._campos_infobox(wikitext, "Infobox_Item") or monstros._campos_infobox(wikitext, "Infobox Item")
    colunas = []
    for k in range(1, NIVEIS + 1):
        opcoes = []
        for tipo, aug, texto in _PERK.findall(campos.get(f"perk{k}", "")):
            o = {"tipo": tipo.strip(), "texto": monstros._sem_links(texto).strip()}
            if aug.strip():
                o = {"tipo": o["tipo"], "aug": aug.strip(), "texto": o["texto"]}      # "aug" = selo pequeno do ícone (ex.: Critical_Chance)
            opcoes.append(o)
        colunas.append(opcoes)
    while colunas and not colunas[-1]:
        colunas.pop()
    return colunas if any(colunas) else []


def _numero(txt):
    v = float(txt.replace(",", "."))
    return int(v) if v.is_integer() else v


def valor_e_rotulo(texto):
    """"+7.50% critical extra damage para Death spells e runes" -> (7.5, "%", "critical extra damage para Death spells e runes"); None se não começar por número."""
    m = _NUMERO.match(texto or "")
    return (_numero(m.group(1)), m.group(2), m.group(3).strip()) if m else None


def opcao_do_wikitext(titulo, wikitext):
    """Opção do Perk Shaping: {"nome", "perk", "voc", "descricao", "rank0", "rank10"}; None se a página não for uma."""
    f = monstros._campos_infobox(wikitext, "Infobox Perk Option")
    if not f or not f.get("rank0") or not f.get("rank10"):
        return None
    return {"nome": f.get("name") or titulo, "perk": f.get("perk", ""), "modifier": f.get("modifier", ""), "voc": (f.get("voc") or "").strip().lower(),
            "descricao": monstros._sem_links(f.get("description", "")), "rank0": monstros._sem_links(f["rank0"]), "rank10": monstros._sem_links(f["rank10"])}


def _fmt(v):
    s = f"{v:.2f}".rstrip("0").rstrip(".")
    return s or "0"


def texto_no_rank(opcao, rank):
    """Texto da opção no rank pedido (0 a 10): reta entre o rank 0 e o rank 10 da wiki."""
    a, b = valor_e_rotulo(opcao["rank0"]), valor_e_rotulo(opcao["rank10"])
    if not a or not b:
        return opcao["rank0"] if not rank else opcao["rank10"]
    rank = max(0, min(MAX_RANK, int(rank)))
    v = a[0] + (b[0] - a[0]) * rank / MAX_RANK
    return f"{'-' if v < 0 else '+'}{_fmt(abs(v))}{a[1]} {a[2]}".strip()


# ---------------------------------------------------------------------------
# efeitos da arma (o que entra no Combat Stats)
# ---------------------------------------------------------------------------
def _trocas_validas(prof, opcoes, nivel):
    por_nome = {o["nome"]: o for o in opcoes}
    saida = {}
    for i, t in enumerate((prof.get("trocas") or [])[:2]):
        if not isinstance(t, dict) or nivel < 1 or (i == 1 and not prof.get("maestria")):
            continue                                   # Troca 1: 1 nível de proficiência; Troca 2: Maestria
        coluna, op = t.get("coluna"), por_nome.get(t.get("opcao"))
        indice = t.get("indice")                      # qual opção da coluna foi trocada; sem índice (formato antigo) = a opção em uso
        if isinstance(coluna, int) and 1 <= coluna <= nivel and op:
            saida[(coluna, indice if isinstance(indice, int) else None)] = texto_no_rank(op, t.get("rank") or 0)
    return saida


def escolhidos(arma, opcoes=()):
    """O perk em uso em cada coluna da arma: [{"texto", "tipo", "aug", "livre"}] (uma por coluna; livre = nível já liberado).
    Usa a opção escolhida (padrão: a primeira) e as trocas do Perk Shaping (a opção trocada vira a nova)."""
    prof = arma.get("prof") or {}
    colunas = arma.get("perks") or []
    nivel = prof.get("nivel", NIVEIS)
    nivel = max(0, min(NIVEIS, nivel if isinstance(nivel, int) else NIVEIS))
    escolhas = prof.get("escolhas") or []
    trocas = _trocas_validas(prof, opcoes, nivel)
    por_nome = {o["nome"]: o for o in opcoes}
    saida = []
    for c in range(1, len(colunas) + 1):
        col = colunas[c - 1]
        if not col:
            saida.append(None)
            continue
        i = escolhas[c - 1] if c - 1 < len(escolhas) and isinstance(escolhas[c - 1], int) and 0 <= escolhas[c - 1] < len(col) else 0
        o = col[i]
        perk = {"texto": o["texto"], "tipo": o.get("tipo", ""), "aug": o.get("aug", ""), "livre": c <= nivel}
        chave = (c, i) if (c, i) in trocas else (c, None) if (c, None) in trocas else None
        if chave:                                            # a opção em uso foi trocada pelo reshape
            t = next((t for t in prof.get("trocas") or [] if isinstance(t, dict) and t.get("coluna") == c
                      and (t.get("indice") == i or chave[1] is None)), {})
            op = por_nome.get(t.get("opcao"), {})
            perk = {"texto": trocas[chave], "tipo": op.get("perk", ""), "aug": op.get("modifier", ""), "livre": True}
        saida.append(perk)
    return saida


def efeitos(arma, opcoes=()):
    """Perks ativos da arma: {"lista": [{"rotulo", "valor", "unidade"}]} com os iguais somados.
    Usa o nível (padrão 7), a opção escolhida em cada coluna (padrão: a primeira) e as trocas do Perk Shaping."""
    textos = [p["texto"] for p in escolhidos(arma, opcoes) if p and p["livre"]]
    soma, sem_numero = {}, []
    for t in textos:
        vr = valor_e_rotulo(t)
        if vr:
            valor, unidade, rotulo = vr
            rotulo = re.sub(r"^de ", "", rotulo)           # as opções do Perk Shaping vêm como "+4% de penetração de armadura"
            soma[(rotulo, unidade)] = soma.get((rotulo, unidade), 0) + valor
        elif t not in sem_numero:
            sem_numero.append(t)       # perk só em texto (sem número para somar)
    return {"lista": [{"rotulo": r, "valor": round(v, 4), "unidade": u} for (r, u), v in soma.items()], "textos": sem_numero}


# ---------------------------------------------------------------------------
# código para a extensão da Twitch (a janelinha da proficiência na live)
# ---------------------------------------------------------------------------
_RECORTE = re.compile(r"/tibia/images/([0-9a-f]/[0-9a-f]{2}/[^/?#]+)/revision/latest/window-crop/width/(\d+)/x-offset/(\d+)/")


def icone_curto(url):
    """Recorte da Fandom -> "c/c2/Arquivo.png:32:224" (arquivo, lado, deslocamento); "" se não for um recorte."""
    m = _RECORTE.search(url or "")
    return f"{m.group(1)}:{m.group(2)}:{m.group(3)}" if m else ""


def _opcoes_da_coluna(arma, c, opcoes):
    """Todas as opções da coluna c (1..7) como estão na janela do jogo: [(tipo, aug, rank)] (rank -1 = sem reshape)
    e o índice da escolhida. A opção trocada pelo Perk Shaping vira a nova, com o rank."""
    prof = arma.get("prof") or {}
    col = (arma.get("perks") or [])[c - 1] or []
    escolhas = prof.get("escolhas") or []
    sel = escolhas[c - 1] if c - 1 < len(escolhas) and isinstance(escolhas[c - 1], int) and 0 <= escolhas[c - 1] < len(col) else 0
    nivel = prof.get("nivel", NIVEIS)
    trocas = _trocas_validas(prof, opcoes, max(0, min(NIVEIS, nivel if isinstance(nivel, int) else NIVEIS)))
    por_nome = {o["nome"]: o for o in opcoes}
    saida = []
    for i, o in enumerate(col):
        chave = (c, i) if (c, i) in trocas else (c, None) if (c, None) in trocas and i == sel else None
        if chave:
            t = next((t for t in prof.get("trocas") or [] if isinstance(t, dict) and t.get("coluna") == c
                      and (t.get("indice") == i or chave[1] is None)), {})
            op = por_nome.get(t.get("opcao"), {})
            saida.append((op.get("perk", ""), op.get("modifier", ""), max(0, min(MAX_RANK, int(t.get("rank") or 0)))))
        else:
            saida.append((o.get("tipo") or "", o.get("aug") or "", -1))
    return saida, sel


def codigo_twitch(arma, dados):
    """Proficiência da arma para o código da Twitch: {"n": nível, "m": 1 se Maestria,
    "c": [[texto, ícone, selo, liberada, opções, escolhida]]} (uma por coluna, como a janela do jogo).
    texto/ícone/selo = o perk em uso; ícone = icone_curto; selo = deslocamento do selo pequeno na folha (ou -1);
    opções = todas da coluna [[ícone, selo, rank]] (rank -1 = sem reshape); escolhida = índice da em uso.
    None se a arma não tem proficiência."""
    if not (arma.get("perks") and arma.get("prof")):
        return None
    icones = (dados or {}).get("icones") or {}
    opcoes = (dados or {}).get("opcoes") or []

    def icone(tipo):
        return icone_curto(icones.get("Proficiency_" + tipo, "")) if tipo else ""

    def selo(aug):
        s = icone_curto(icones.get("Proficiency_Augment_" + aug, "")) if aug else ""
        return int(s.rsplit(":", 1)[1]) if s else -1

    colunas = []
    for c, p in enumerate(escolhidos(arma, opcoes), 1):
        if not p:
            colunas.append(["", "", -1, 0])
            continue
        todas, sel = _opcoes_da_coluna(arma, c, opcoes)
        colunas.append([p["texto"], icone(p["tipo"]), selo(p["aug"]), 1 if p["livre"] else 0,
                        [[icone(t), selo(a), r] for t, a, r in todas], sel])
    prof = arma["prof"]
    nivel = prof.get("nivel", NIVEIS)
    saida = {"n": nivel if isinstance(nivel, int) else NIVEIS, "c": colunas}
    if prof.get("maestria"):
        saida["m"] = 1
    return saida


# ---------------------------------------------------------------------------
# download (TibiaWiki em português) e cache
# ---------------------------------------------------------------------------
def _get(params):
    url = WIKI + "?" + urllib.parse.urlencode({**params, "format": "json"})
    with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=30) as r:
        return json.load(r)


def _paginas(categoria):
    titulos, cont = [], {}
    while True:
        r = _get({"action": "query", "list": "categorymembers", "cmtitle": "Category:" + categoria, "cmlimit": "500", **cont})
        titulos += [m["title"] for m in r["query"]["categorymembers"]]
        if "continue" not in r:
            break
        cont = r["continue"]
    for i in range(0, len(titulos), 50):
        r = _get({"action": "query", "prop": "revisions", "rvprop": "content", "rvslots": "main", "titles": "|".join(titulos[i:i + 50])})
        for p in r["query"]["pages"].values():
            try:
                yield p["title"], p["revisions"][0]["slots"]["main"]["*"]
            except (KeyError, IndexError):
                continue


def nomes_de_icones(armas, opcoes):
    """Nomes (sem .gif) dos ícones da proficiência usados pelas armas e pelas opções do Perk Shaping."""
    nomes = {"Proficiency_Border"}
    for colunas in armas.values():
        for coluna in colunas:
            for o in coluna:
                if o.get("tipo"):
                    nomes.add("Proficiency_" + o["tipo"])
                if o.get("aug"):
                    nomes.add("Proficiency_Augment_" + o["aug"])
    for op in opcoes:
        if op.get("perk"):
            nomes.add("Proficiency_" + op["perk"])
        if op.get("modifier"):
            nomes.add("Proficiency_Augment_" + op["modifier"])
    return nomes


# nome do ícone no tibiawiki.com.br -> "skill_image" da Fandom (Template:Weapon Proficiency Button)
_ICONE_FIXO = {
    "Type_Alpha_Dmg": "Alpha Strike Extra Damage", "Type_Armor_Penetration": "Armor Penetration", "Type_Attack": "Attack Damage",
    "Type_Auto_Atk_Critical_Chance": "Auto-Attack Critical Hit Chance", "Type_Auto_Atk_Critical_Dmg": "Auto-Attack Critical Extra Damage",
    "Type_Critical_Chance": "Critical Hit Chance", "Type_Critical_Dmg": "Critical Extra Damage", "Type_Defence": "Defence",
    "Type_Life_Leech": "Life Leech", "Type_Life_On_Hit": "Life Gain on Hit", "Type_Life_On_Kill": "Life Gain on Kill",
    "Type_Mana_Leech": "Mana Leech", "Type_Mana_On_Hit": "Mana Gain on Hit", "Type_Mana_On_Kill": "Mana Gain on Kill",
    "Type_Omega_Dmg": "Omega Strike Extra Damage", "Type_Perfect_Shot_Damage": "Perfect Shot Damage", "Type_Powerful_Foe_Bonus": "Powerful Foe Bonus",
    "Type_Range": "Attack Range", "Type_Range_Hit_Chance": "Ranged Hit Chance", "Type_Rune_Critical_Chance": "Rune Critical Hit Chance",
    "Type_Rune_Critical_Dmg": "Rune Critical Extra Damage", "Type_Shield_Mod": "Weapon Shield Mod",
    # a Fandom não tem estes dois: usa o da mesma habilidade no auto-ataque
    "Type_Perc_Spell_Dmg_Highest_Combat": "Highest Skill Extra Damage Auto-Attack", "Type_Perc_Spell_Heal_Highest_Combat": "Highest Skill Extra Damage Auto-Attack",
}
_ICONE_PADRAO = (   # prefixo -> modelo; o resto do nome entra no {} ("Death", "Extra Dimensional", "Shielding"...)
    ("Type_Bestiary_Dmg_", "Extra Damage Against {}"), ("Type_Element_Critical_Chance_", "{} Critical Hit Chance"),
    ("Type_Element_Critical_Dmg_", "{} Critical Extra Damage"), ("Type_Element_Pierce_", "{} Pierce"), ("Type_Homing_Missile_", "{} Homing Missile"),
    ("Type_Magic_Boost_", "{} Magic Level"), ("Type_Perc_Auto_Atk_", "{} Extra Damage Auto-Attack"), ("Type_Perc_Spell_Dmg_", "{} Extra Damage Spell"),
    ("Type_Perc_Spell_Heal_", "{} Percentage Spell Healing"), ("Type_Skill_", "{} Skill Bonus"),
)
_HABILIDADE_EN = {"Shield": "Shielding", "Highest_Combat": "Highest Skill"}
_SELO_EN = {"Cooldown": "Cooldown Reduction Perk Icon", "Critical_Chance": "Extra Critical Perk Icon", "Critical_Dmg": "Extra Critical Perk Icon",
            "Damage": "Spell Damage Perk Icon", "Healing": "Spell Damage Perk Icon", "Life_Leech": "Life Leech Perk Icon", "Mana_Leech": "Mana Perk Icon"}
_BASE_EN = "Critical Extra Damage"   # ícone qualquer, só para a Fandom desenhar a moldura e o selo pedidos


def nome_fandom(tipo):
    """"Type_Skill_Axe" -> "Axe Skill Bonus"; "Spell_Energy_Beam" -> "Energy Beam.gif"; None se não conhece."""
    if tipo.startswith("Spell_"):
        return tipo[len("Spell_"):].replace("_", " ") + ".gif"
    if tipo in _ICONE_FIXO:
        return _ICONE_FIXO[tipo]
    for prefixo, modelo in _ICONE_PADRAO:
        if tipo.startswith(prefixo):
            resto = tipo[len(prefixo):]
            return modelo.format(_HABILIDADE_EN.get(resto, resto.replace("_", " ")))
    return None


_MARCA = re.compile(r"@@(\d+)@@")
_SRC = re.compile(r'<img src="([^"]+)"')
_SRC_PRINCIPAL = re.compile(r'class="img(?:32|38)"><img src="([^"]+)"')


def extrair_icones(html):
    """HTML da Fandom com os botões separados por @@n@@ -> {n: {"borda", "selo", "icone"}} (endereços das imagens)."""
    partes = _MARCA.split(html)
    saida = {}
    for i in range(1, len(partes) - 1, 2):
        trecho = partes[i + 1]
        achados = {}
        for src in _SRC.findall(trecho):
            src = src.replace("&amp;", "&")
            if "Border_Active" in src:
                achados["borda"] = src
            elif "Skillwheel_Small_Perk_Icons" in src:
                achados["selo"] = src
        m = _SRC_PRINCIPAL.search(trecho)
        if m:
            achados["icone"] = m.group(1).replace("&amp;", "&")
        saida[int(partes[i])] = achados
    return saida


def _renderizar(botoes):
    """[wikitext de um botão] -> extrair_icones do HTML que a Fandom devolve (lotes de 60, por POST)."""
    saida = {}
    for ini in range(0, len(botoes), 60):
        texto = "".join(f"@@{ini + k}@@{b}" for k, b in enumerate(botoes[ini:ini + 60])) + f"@@{ini + 60}@@"
        dados = urllib.parse.urlencode({"action": "parse", "text": texto, "contentmodel": "wikitext", "prop": "text",
                                        "disablelimitreport": 1, "format": "json"}).encode()
        with urllib.request.urlopen(urllib.request.Request(WIKI_EN, data=dados, headers=HEADERS), timeout=60) as r:
            saida.update(extrair_icones(json.load(r)["parse"]["text"]["*"]))
    return saida


def _icones(nomes):
    """nome ("Proficiency_Type_Skill_Axe", "Proficiency_Augment_Cooldown", "Proficiency_Border") -> endereço do ícone na Fandom."""
    pedidos = []   # (nome, wikitext do botão, o que pegar do botão desenhado)
    for nome in sorted(nomes):
        if nome == "Proficiency_Border":
            pedidos.append((nome, "{{Weapon Proficiency Button|skill_image=%s|icon=|text=}}" % _BASE_EN, "borda"))
        elif nome.startswith("Proficiency_Augment_"):
            selo = _SELO_EN.get(nome[len("Proficiency_Augment_"):])
            if selo:
                pedidos.append((nome, "{{Weapon Proficiency Button|skill_image=%s|icon=%s|text=}}" % (_BASE_EN, selo), "selo"))
        elif nome.startswith("Proficiency_"):
            skill = nome_fandom(nome[len("Proficiency_"):])
            if skill:
                pedidos.append((nome, "{{Weapon Proficiency Button|skill_image=%s|icon=|text=}}" % skill, "icone"))
    desenhados = _renderizar([b for _, b, _ in pedidos])
    urls = {}
    for k, (nome, _, parte) in enumerate(pedidos):
        url = desenhados.get(k, {}).get(parte)
        if url:
            urls[nome] = url
    return urls


def _baixar():
    armas = {}
    for titulo, texto in _paginas("Arma com Proficiência"):
        colunas = perks_da_wikitext(texto)
        if colunas:
            armas[titulo] = colunas
    opcoes = [o for t, x in _paginas("Perk Shaping Options") if (o := opcao_do_wikitext(t, x))]
    opcoes = sorted(opcoes, key=lambda o: o["nome"])
    return {"armas": armas, "opcoes": opcoes, "icones": _icones(nomes_de_icones(armas, opcoes))}


def carregar(caminho=None, buscar=None):
    """{"armas": {nome: colunas}, "opcoes": [...]} com cache de 30 dias; sem internet usa o cache velho (ou vazio)."""
    caminho = caminho or CACHE_PATH
    with _trava:
        try:
            with open(caminho, "r", encoding="utf-8") as f:
                cache = json.load(f)
        except (OSError, json.JSONDecodeError):
            cache = {}
        if cache.get("v") == VERSAO_CACHE and cache.get("armas") and time.time() - cache.get("t", 0) < VALIDADE:
            return {"armas": cache["armas"], "opcoes": cache.get("opcoes", []), "icones": cache.get("icones", {})}
        try:
            dados = (buscar or _baixar)()
            if dados.get("armas"):
                try:
                    with open(caminho, "w", encoding="utf-8") as f:
                        json.dump({"v": VERSAO_CACHE, "t": time.time(), **dados}, f, ensure_ascii=False)
                except OSError:
                    pass
                return dados
        except Exception:
            pass
        return {"armas": cache.get("armas") or {}, "opcoes": cache.get("opcoes") or [], "icones": cache.get("icones") or {}}
