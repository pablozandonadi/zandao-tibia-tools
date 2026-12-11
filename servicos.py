"""Serviceiro: quem faz service de hunt organiza clientes, chars, dias, horários, valores e as hunts de cada serviço.

servicos.json (pasta de dados do app):
{"formato": "tibia-tudo-servicos", "versao": 1,
 "perfil":   {"nome", "pix", "pix_nome", "pix_cidade", "tc_bloco": 250, "horas_bloco": 3, "reais_bloco": 50},
 "clientes": [{"id", "nome", "contato", "pix", "obs", "tc_bloco", "reais_bloco", "chars": [{"id", "nome", "vocacao", "level", "mundo"}]}],
 "servicos": [{"id", "cliente", "char", "data": "AAAA-MM-DD", "inicio": "HH:MM", "fim": "HH:MM", "horas", "tc", "reais",
               "status": "agendado|feito|cancelado", "pago", "obs",
               "hunts": [{"id", "origem": "historico|manual", "hunt_id", "nome", "data", "minutos", "xp", "balance",
                          "detalhe": {...painel da hunt, só nas do Histórico: ver detalhe_hunt}}]}]}

Preço: um "bloco" (padrão 3 h = 250 TC = R$ 50); o cliente pode ter preço próprio (0 = usa o padrão).
Código do cliente: "TTS1." + base64url(zlib(JSON)). Abre no HTML do cliente (web/servico_cliente.html, sem o app)
ou na aba Serviceiro de quem tem o Tibia Tudo. Observações e contato NÃO vão no código (são só do serviceiro).
"""

import base64
import csv
import io
import json
import os
import re
import threading
import uuid
import zlib
from datetime import datetime

from app_paths import data_dir, resource_dir

ARQUIVO = os.path.join(data_dir(), "servicos.json")
MODELO_CLIENTE = os.path.join(resource_dir(), "web", "servico_cliente.html")
FORMATO = "tibia-tudo-servicos"
PREFIXO_CODIGO = "TTS1."
STATUS = ("agendado", "feito", "cancelado")
PERFIL_PADRAO = {"nome": "", "pix": "", "pix_tipo": "", "pix_nome": "", "pix_cidade": "", "tc_bloco": 250, "horas_bloco": 3, "reais_bloco": 50}
TIPOS_PIX = ("", "celular", "cpf", "cnpj", "email", "aleatoria")   # "" = descobrir pelo formato
SCRIPT_PIX_QR = os.path.join(resource_dir(), "web", "pix_qr.js")
_DATA = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_HORA = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
_trava = threading.Lock()


# ---------------------------------------------------------------------------
# normalização: tudo que chega da tela passa por aqui antes de ir para o arquivo
# ---------------------------------------------------------------------------
def _texto(v, tam):
    return v.strip()[:tam] if isinstance(v, str) else ""


def _numero(v, minimo, maximo, casas=2):
    if isinstance(v, bool):
        return 0
    if isinstance(v, str):
        v = v.strip().replace(",", ".")
    try:
        n = float(v)
    except (TypeError, ValueError):
        return 0
    if n != n or n < minimo:   # NaN ou negativo
        return minimo
    return round(min(n, maximo), casas)


def _inteiro(v, minimo, maximo):
    return int(_numero(v, minimo, maximo, 0))


def _id(v):
    v = _texto(v, 40)
    return v if re.fullmatch(r"[A-Za-z0-9_-]{1,40}", v) else uuid.uuid4().hex


def minutos_entre(inicio, fim):
    """Duração em minutos; fim menor que o início = passou da meia-noite. Hora inválida = None."""
    if not (_HORA.match(inicio or "") and _HORA.match(fim or "")):
        return None
    a = int(inicio[:2]) * 60 + int(inicio[3:])
    b = int(fim[:2]) * 60 + int(fim[3:])
    return (b - a) % (24 * 60)


def preco_do_cliente(perfil, cliente):
    """(tc_bloco, horas_bloco, reais_bloco) valendo para esse cliente."""
    cliente = cliente or {}
    tc = cliente.get("tc_bloco") or perfil["tc_bloco"]
    reais = cliente.get("reais_bloco") or perfil["reais_bloco"]
    return tc, perfil["horas_bloco"] or 3, reais


def valor_sugerido(perfil, cliente, horas):
    """Quanto cobrar por N horas: proporcional ao bloco (3 h = 250 TC = R$ 50 → 1 h = 83 TC = R$ 16,67)."""
    tc, horas_bloco, reais = preco_do_cliente(perfil, cliente)
    fator = (horas or 0) / horas_bloco
    return round(tc * fator), round(reais * fator, 2)


def _perfil(p):
    p = p if isinstance(p, dict) else {}
    return {
        "nome": _texto(p.get("nome"), 40),
        "pix": _texto(p.get("pix"), 77),            # chave Pix tem no máximo 77 caracteres
        "pix_tipo": p.get("pix_tipo") if p.get("pix_tipo") in TIPOS_PIX else "",
        "pix_nome": _texto(p.get("pix_nome"), 25),  # o Pix copia e cola aceita até 25 no nome
        "pix_cidade": _texto(p.get("pix_cidade"), 15),
        "tc_bloco": _inteiro(p.get("tc_bloco"), 0, 100000) or PERFIL_PADRAO["tc_bloco"],
        "horas_bloco": _numero(p.get("horas_bloco"), 0, 24) or PERFIL_PADRAO["horas_bloco"],
        "reais_bloco": _numero(p.get("reais_bloco"), 0, 100000) or PERFIL_PADRAO["reais_bloco"],
    }


def _char(c):
    if not isinstance(c, dict) or not _texto(c.get("nome"), 30):
        return None
    return {"id": _id(c.get("id")), "nome": _texto(c.get("nome"), 30), "vocacao": _texto(c.get("vocacao"), 20),
            "level": _inteiro(c.get("level"), 0, 5000), "mundo": _texto(c.get("mundo"), 20)}


def _cliente(c):
    if not isinstance(c, dict) or not _texto(c.get("nome"), 40):
        return None
    chars = [x for x in map(_char, c.get("chars") if isinstance(c.get("chars"), list) else []) if x]
    return {"id": _id(c.get("id")), "nome": _texto(c.get("nome"), 40), "contato": _texto(c.get("contato"), 80),
            "pix": _texto(c.get("pix"), 77), "obs": _texto(c.get("obs"), 500),
            "tc_bloco": _inteiro(c.get("tc_bloco"), 0, 100000), "reais_bloco": _numero(c.get("reais_bloco"), 0, 100000),
            "chars": chars[:50]}


def _hunt(h):
    if not isinstance(h, dict):
        return None
    out = {"id": _id(h.get("id")), "origem": "historico" if h.get("origem") == "historico" else "manual",
           "nome": _texto(h.get("nome"), 80), "data": _texto(h.get("data"), 16),
           "minutos": _inteiro(h.get("minutos"), 0, 24 * 60), "xp": _inteiro(h.get("xp"), 0, 10 ** 12),
           "balance": _inteiro(h.get("balance"), -10 ** 12, 10 ** 12)}
    if out["origem"] == "historico":
        out["hunt_id"] = _texto(h.get("hunt_id"), 60)
        detalhe = _detalhe(h.get("detalhe"))
        if detalhe:
            out["detalhe"] = detalhe
    if not (out["nome"] or out["minutos"] or out["xp"] or out["balance"]):
        return None
    return out


def _servico(s, clientes):
    if not isinstance(s, dict):
        return None
    cliente = next((c for c in clientes if c["id"] == s.get("cliente")), None)
    if not cliente:
        return None   # serviço sem cliente não tem para quem cobrar
    char = s.get("char") if any(c["id"] == s.get("char") for c in cliente["chars"]) else ""
    data = _texto(s.get("data"), 10)
    if not _DATA.match(data):
        return None
    inicio, fim = _texto(s.get("inicio"), 5), _texto(s.get("fim"), 5)
    inicio, fim = (inicio if _HORA.match(inicio) else ""), (fim if _HORA.match(fim) else "")
    minutos = minutos_entre(inicio, fim)
    horas = round(minutos / 60, 2) if minutos else _numero(s.get("horas"), 0, 24)
    hunts = [x for x in map(_hunt, s.get("hunts") if isinstance(s.get("hunts"), list) else []) if x]
    return {"id": _id(s.get("id")), "cliente": cliente["id"], "char": char, "data": data, "inicio": inicio, "fim": fim,
            "horas": horas, "tc": _inteiro(s.get("tc"), 0, 1000000), "reais": _numero(s.get("reais"), 0, 1000000),
            "status": s.get("status") if s.get("status") in STATUS else "agendado", "pago": s.get("pago") is True,
            "obs": _texto(s.get("obs"), 500), "hunts": hunts[:30]}


def normalizar(dados):
    dados = dados if isinstance(dados, dict) else {}
    clientes, vistos = [], set()
    for c in dados.get("clientes") if isinstance(dados.get("clientes"), list) else []:
        c = _cliente(c)
        if c and c["id"] not in vistos:
            vistos.add(c["id"])
            clientes.append(c)
    servicos = [x for x in (_servico(s, clientes) for s in (dados.get("servicos") if isinstance(dados.get("servicos"), list) else [])) if x]
    servicos.sort(key=lambda s: (s["data"], s["inicio"]))
    return {"formato": FORMATO, "versao": 1, "perfil": _perfil(dados.get("perfil")), "clientes": clientes, "servicos": servicos}


# ---------------------------------------------------------------------------
# arquivo
# ---------------------------------------------------------------------------
def carregar(caminho=None):
    caminho = caminho or ARQUIVO
    try:
        with open(caminho, "r", encoding="utf-8") as f:
            bruto = json.load(f)
    except FileNotFoundError:
        return normalizar({})
    except (OSError, json.JSONDecodeError) as e:
        # arquivo ilegível: NÃO devolver vazio (o próximo Salvar apagaria tudo); a tela mostra o erro
        raise ValueError("Não consegui ler o arquivo do Serviceiro (servicos.json).") from e
    return normalizar(bruto)


def salvar(dados, caminho=None):
    caminho = caminho or ARQUIVO
    limpo = normalizar(dados)
    with _trava:
        os.makedirs(os.path.dirname(caminho) or ".", exist_ok=True)
        tmp = caminho + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(limpo, f, ensure_ascii=False, indent=1)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, caminho)
    return limpo


# ---------------------------------------------------------------------------
# hunts do Histórico para ligar a um serviço
# ---------------------------------------------------------------------------
def hunt_do_historico(h):
    """Resumo de uma hunt salva no Histórico do app, no formato de hunt do serviço."""
    r = h.get("resumo") or {}
    data = h.get("data_hunt") or (h.get("criado_em") or "")[:16].replace("T", " ")
    return {"origem": "historico", "hunt_id": str(h.get("id") or ""), "nome": _texto(h.get("nome"), 80) or "Hunt",
            "data": _texto(data, 16), "minutos": _inteiro(r.get("minutos"), 0, 24 * 60), "xp": _inteiro(r.get("xp"), 0, 10 ** 12),
            "balance": _inteiro(r.get("balance", r.get("lucro")), -10 ** 12, 10 ** 12),
            "personagem": _texto(h.get("personagem"), 30)}


# ---------------------------------------------------------------------------
# chave Pix: o QR code precisa dela no formato do Banco Central (celular = +55DDDNÚMERO)
# ---------------------------------------------------------------------------
_UUID = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")


def _cpf_valido(d):
    if len(d) != 11 or len(set(d)) == 1:
        return False
    for n in (9, 10):
        soma = sum(int(d[i]) * (n + 1 - i) for i in range(n))
        if (soma * 10) % 11 % 10 != int(d[n]):
            return False
    return True


def chave_pix(chave, tipo=""):
    """(chave como vai no QR code, tipo). Celular vira +55DDDNÚMERO; CPF/CNPJ só números; e-mail minúsculo.
    tipo "" descobre pelo formato: 11 números que formam um CPF válido são CPF, senão celular."""
    chave = (chave or "").strip()
    digitos = re.sub(r"\D", "", chave)
    if not tipo:
        if "@" in chave:
            tipo = "email"
        elif _UUID.match(chave):
            tipo = "aleatoria"
        elif chave.startswith("+") or len(digitos) in (10, 12, 13):
            tipo = "celular"
        elif len(digitos) == 14:
            tipo = "cnpj"
        elif len(digitos) == 11:
            tipo = "cpf" if _cpf_valido(digitos) else "celular"
        else:
            tipo = "aleatoria" if chave else ""
    if tipo == "celular":
        if digitos.startswith("55") and len(digitos) in (12, 13):
            return "+" + digitos, tipo
        return ("+55" + digitos if len(digitos) in (10, 11) else "+" + digitos), tipo
    if tipo in ("cpf", "cnpj"):
        return digitos, tipo
    if tipo == "email":
        return chave.lower(), tipo
    if tipo == "aleatoria" and _UUID.match(chave):
        return chave.lower(), tipo
    return chave, tipo


# ---------------------------------------------------------------------------
# painel da hunt (cópia do Histórico): o cliente clica na hunt no HTML e vê os detalhes
# ---------------------------------------------------------------------------
_RESUMO = ("duracao", "minutos", "xp", "xp_raw", "xp_h", "balance", "balance_h", "loot", "supplies", "lucro", "lucro_h", "loot_type")
_SOLO = ("dano", "dano_h", "cura", "cura_h", "loot", "supplies", "balance", "xp", "xp_raw", "kills_total", "itens_total")
_MEMBRO = ("dano", "dano_pct", "cura", "cura_pct", "loot", "supplies", "balance")


def _valor(v):
    """Número do painel: inteiro (ou 1 casa se tiver fração); texto curto; o resto some."""
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, (int, float)):
        if v != v or abs(v) > 10 ** 13:
            return None
        return int(v) if float(v).is_integer() else round(float(v), 1)
    return None


def _campos(d, chaves, textos=()):
    d = d if isinstance(d, dict) else {}
    out = {}
    for k in chaves:
        if k in textos:
            if _texto(d.get(k), 40):
                out[k] = _texto(d.get(k), 40)
        elif _valor(d.get(k)) is not None:
            out[k] = _valor(d.get(k))
    return out


def _imagem(v):
    v = _texto(v, 300)
    return v if v.startswith("https://") else ""


def _lista(v, maximo):
    return [x for x in (v if isinstance(v, list) else []) if isinstance(x, dict)][:maximo]


def _detalhe(d):
    """Limpa o painel da hunt (vem do arquivo ou da tela): só os campos conhecidos, com limites."""
    if not isinstance(d, dict):
        return None
    out = {"char": _texto(d.get("char"), 30), "pt": _inteiro(d.get("pt"), 0, 50),
           "resumo": _campos(d.get("resumo"), _RESUMO, textos=("duracao", "loot_type")),
           "membros": [{"nome": _texto(m.get("nome"), 30), "lider": m.get("lider") is True, **_campos(m, _MEMBRO)}
                       for m in _lista(d.get("membros"), 12) if _texto(m.get("nome"), 30)],
           "solo": _campos(d.get("solo"), _SOLO),
           "kills": [{"nome": _texto(k.get("nome"), 50), "kills": _inteiro(k.get("kills"), 0, 10 ** 7), "imagem": _imagem(k.get("imagem"))}
                     for k in _lista(d.get("kills"), 40) if _texto(k.get("nome"), 50)],
           "itens": [{"nome": _texto(i.get("nome"), 60), "qtd": _inteiro(i.get("qtd"), 0, 10 ** 7)}
                     for i in _lista(d.get("itens"), 80) if _texto(i.get("nome"), 60)],
           "elementos": [{"rotulo": _texto(e.get("rotulo"), 20), "pct": _numero(e.get("pct"), 0, 100, 1)}
                         for e in _lista(d.get("elementos"), 12) if _texto(e.get("rotulo"), 20)],
           "protecoes": [_texto(x, 20) for x in (d.get("protecoes") if isinstance(d.get("protecoes"), list) else [])[:8] if _texto(x, 20)],
           "setup": [_texto(x, 60) for x in (d.get("setup") if isinstance(d.get("setup"), list) else [])[:6] if _texto(x, 60)]}
    if not (out["resumo"] or out["membros"] or out["solo"] or out["kills"]):
        return None
    return out


def detalhe_hunt(h):
    """O painel de uma hunt salva no Histórico (o mesmo cálculo do Hunt Analyser do app, refeito a partir dos textos
    do Tibia guardados nela) + monstros com imagem, dano recebido e prey/charms/roda/set/postura."""
    import historico
    import hunt
    import posturas
    import preys_charms
    import roda
    import sets

    h = h if isinstance(h, dict) else {}
    entrada = dict(h.get("entrada") or {})
    entrada["personagem"] = h.get("personagem") or ""
    try:
        a = hunt.montar(entrada)
    except Exception:   # texto antigo que o analisador de hoje não lê: fica o resumo que foi salvo
        a = {}
    if a.get("vazio"):
        a = {}
    resumo = a.get("resumo") or h.get("resumo") or {}
    membros = [m for m in a.get("membros") or [] if not m.get("excluido")]
    solo = a.get("solo") or {}
    kills = h.get("monstros") or a.get("kills") or []   # os do Histórico já vêm com o nome certo e a imagem
    itens = sorted(solo.get("itens") or [], key=lambda i: -(i.get("qtd") or 0))
    dano = h.get("dano") or {}
    setup = []
    if "prey" in h:
        setup.append(historico.rotulo_prey(historico.normalizar_prey(h.get("prey"))))
    if "charms" in h:
        setup.append(preys_charms.rotulo_charms(preys_charms.normalizar_charms(h.get("charms"))))
    if "roda" in h:
        setup.append(roda.rotulo_roda(roda.normalizar_roda(h.get("roda"))))
    if "set" in h:
        setup.append(sets.rotulo_set(sets.normalizar_set(h.get("set"))))
    if "postura" in h:
        setup.append(posturas.rotulo_postura(posturas.normalizar_postura(h.get("postura"))))
    return _detalhe({
        "char": h.get("personagem"), "pt": len(membros) or (1 if solo else 0),
        "resumo": resumo, "membros": membros, "solo": solo, "kills": kills, "itens": itens,
        "elementos": [{"rotulo": e.get("rotulo"), "pct": (e.get("parte") or 0) * 100} for e in dano.get("elementos") or [] if isinstance(e, dict)],
        "protecoes": [p.get("rotulo") for p in dano.get("protecoes") or [] if isinstance(p, dict)],
        "setup": setup,
    })


def completar_detalhes(dados, obter_hunt):
    """Hunts do Histórico ligadas a um serviço e ainda sem o painel ganham a cópia dele.
    obter_hunt(id) -> registro do Histórico ou None (apagada: fica só o resumo)."""
    for s in (dados or {}).get("servicos") or []:
        for hu in (s.get("hunts") if isinstance(s, dict) and isinstance(s.get("hunts"), list) else []):
            if isinstance(hu, dict) and hu.get("origem") == "historico" and hu.get("hunt_id") and not hu.get("detalhe"):
                h = obter_hunt(str(hu["hunt_id"]))
                if h:
                    hu["detalhe"] = detalhe_hunt(h)
    return dados


# ---------------------------------------------------------------------------
# o que o cliente vê (código + HTML)
# ---------------------------------------------------------------------------
def dados_cliente(dados, cliente_id, de="", ate="", hunts=True, pix=True):
    dados = normalizar(dados)
    cliente = next((c for c in dados["clientes"] if c["id"] == cliente_id), None)
    if not cliente:
        raise ValueError("Escolha um cliente.")
    de = de if _DATA.match(de or "") else ""
    ate = ate if _DATA.match(ate or "") else ""
    chars = {c["id"]: c for c in cliente["chars"]}
    lista = [s for s in dados["servicos"] if s["cliente"] == cliente_id and s["status"] != "cancelado"
             and (not de or s["data"] >= de) and (not ate or s["data"] <= ate)]
    if not lista:
        raise ValueError("Esse cliente não tem serviços nesse período.")
    perfil = dados["perfil"]
    serviceiro = {"nome": perfil["nome"]}
    if pix and perfil["pix"]:
        serviceiro.update(pix=chave_pix(perfil["pix"], perfil["pix_tipo"])[0], pix_nome=perfil["pix_nome"], pix_cidade=perfil["pix_cidade"])
    usados = []
    for s in lista:
        if s["char"] and s["char"] not in usados:
            usados.append(s["char"])
    return {
        "v": 1, "gerado": datetime.now().isoformat(timespec="minutes"),
        "serviceiro": serviceiro, "cliente": cliente["nome"], "periodo": {"de": de, "ate": ate},
        "chars": [{k: chars[i][k] for k in ("nome", "vocacao", "level", "mundo")} for i in usados],
        "servicos": [{
            "data": s["data"], "inicio": s["inicio"], "fim": s["fim"], "horas": s["horas"], "tc": s["tc"], "reais": s["reais"],
            "status": s["status"], "pago": s["pago"], "char": chars[s["char"]]["nome"] if s["char"] else "",
            "hunts": [{**{k: h[k] for k in ("nome", "data", "minutos", "xp", "balance")},
                       **({"detalhe": h["detalhe"]} if h.get("detalhe") else {})} for h in s["hunts"]] if hunts else [],
        } for s in lista],
    }


def dados_hunt(registro):
    """O que vai no HTML/PDF de uma hunt do Histórico: o mesmo painel que o cliente vê num service."""
    h = hunt_do_historico(registro or {})
    detalhe = detalhe_hunt(registro or {})
    if not detalhe:
        raise ValueError("Essa hunt não tem dados para exportar.")
    return {"v": 1, "tipo": "hunt", "gerado": datetime.now().isoformat(timespec="minutes"),
            "hunt": {"nome": h["nome"], "data": h["data"], "minutos": h["minutos"], "xp": h["xp"], "balance": h["balance"],
                     "detalhe": detalhe}}


def codigo(payload):
    bruto = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return PREFIXO_CODIGO + base64.urlsafe_b64encode(zlib.compress(bruto, 9)).decode("ascii").rstrip("=")


def ler_codigo(texto):
    texto = re.sub(r"\s+", "", texto or "")
    if not texto.startswith(PREFIXO_CODIGO):
        raise ValueError("Esse não é um código de serviço do Tibia Tudo.")
    corpo = texto[len(PREFIXO_CODIGO):]
    try:
        bruto = zlib.decompress(base64.urlsafe_b64decode(corpo + "=" * (-len(corpo) % 4)))
        dados = json.loads(bruto.decode("utf-8"))
    except (ValueError, zlib.error) as e:
        raise ValueError("Código incompleto ou corrompido: copie de novo.") from e
    if not isinstance(dados, dict):
        raise ValueError("Código incompleto ou corrompido: copie de novo.")
    ok = isinstance(dados.get("hunt"), dict) if dados.get("tipo") == "hunt" else isinstance(dados.get("servicos"), list)
    if not ok:   # hunt sozinha (Exportar do Hunt Analyser) ou um service
        raise ValueError("Código incompleto ou corrompido: copie de novo.")
    return dados


def html_cliente(codigo_txt, modelo=None, pdf=False):
    """O HTML do cliente com o código embutido: ele só dá dois cliques no arquivo.
    Leva também os dados já abertos (SERVICO_DADOS): o celular não precisa descompactar o código
    (iPhone com iOS antigo e o visualizador do WhatsApp não têm o DecompressionStream)."""
    with open(modelo or MODELO_CLIENTE, "r", encoding="utf-8") as f:
        html = f.read()
    dados = json.dumps(ler_codigo(codigo_txt), ensure_ascii=True, separators=(",", ":"))
    dados = dados.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")   # nada fecha o <script>
    tag = ("<script>window.SERVICO_DADOS = " + dados + ";\n"
           "window.SERVICO_CODIGO = " + json.dumps(codigo_txt) + ";\n"
           + ("window.SERVICO_PDF = true;\n" if pdf else "") + "</script>\n")
    if "</head>" not in html:
        raise ValueError("Modelo do HTML do cliente sem </head>.")
    externo = '<script src="pix_qr.js"></script>'
    if externo in html:   # o arquivo vai sozinho para o cliente: o Pix/QR entra dentro dele
        with open(SCRIPT_PIX_QR, "r", encoding="utf-8") as f:
            js = f.read()
        if "</script" in js.lower():
            raise ValueError("pix_qr.js não pode ter </script>.")
        html = html.replace(externo, "<script>\n" + js + "</script>", 1)
    return html.replace("</head>", tag + "</head>", 1)


def nome_arquivo(texto):
    limpo = re.sub(r"[^A-Za-z0-9_-]+", "-", texto or "").strip("-")
    return limpo[:40] or "cliente"


# ---------------------------------------------------------------------------
# planilha (CSV) para abrir no Excel / Google Sheets
# ---------------------------------------------------------------------------
def _br(n, casas=2):
    return f"{n:.{casas}f}".replace(".", ",")


def csv_planilha(dados):
    dados = normalizar(dados)
    clientes = {c["id"]: c for c in dados["clientes"]}
    saida = io.StringIO()
    w = csv.writer(saida, delimiter=";", lineterminator="\r\n")   # ";" e vírgula decimal = Excel em português
    w.writerow(["Data", "Início", "Fim", "Horas", "Cliente", "Char", "TC", "R$", "Status", "Pago", "Hunts", "XP", "Balance", "Observações"])
    for s in dados["servicos"]:
        c = clientes.get(s["cliente"], {})
        char = next((x["nome"] for x in c.get("chars", []) if x["id"] == s["char"]), "")
        w.writerow([s["data"], s["inicio"], s["fim"], _br(s["horas"]), c.get("nome", ""), char, s["tc"], _br(s["reais"]),
                    s["status"], "sim" if s["pago"] else "não", len(s["hunts"]), sum(h["xp"] for h in s["hunts"]),
                    sum(h["balance"] for h in s["hunts"]), s["obs"]])
    return "﻿" + saida.getvalue()   # BOM: o Excel reconhece os acentos
