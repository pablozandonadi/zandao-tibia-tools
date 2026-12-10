"""Serviceiro: quem faz service de hunt organiza clientes, chars, dias, horários, valores e as hunts de cada serviço.

servicos.json (pasta de dados do app):
{"formato": "tibia-tudo-servicos", "versao": 1,
 "perfil":   {"nome", "pix", "pix_nome", "pix_cidade", "tc_bloco": 250, "horas_bloco": 3, "reais_bloco": 50},
 "clientes": [{"id", "nome", "contato", "pix", "obs", "tc_bloco", "reais_bloco", "chars": [{"id", "nome", "vocacao", "level", "mundo"}]}],
 "servicos": [{"id", "cliente", "char", "data": "AAAA-MM-DD", "inicio": "HH:MM", "fim": "HH:MM", "horas", "tc", "reais",
               "status": "agendado|feito|cancelado", "pago", "obs",
               "hunts": [{"id", "origem": "historico|manual", "hunt_id", "nome", "data", "minutos", "xp", "balance"}]}]}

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
PERFIL_PADRAO = {"nome": "", "pix": "", "pix_nome": "", "pix_cidade": "", "tc_bloco": 250, "horas_bloco": 3, "reais_bloco": 50}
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
        serviceiro.update(pix=perfil["pix"], pix_nome=perfil["pix_nome"], pix_cidade=perfil["pix_cidade"])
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
            "hunts": [{k: h[k] for k in ("nome", "data", "minutos", "xp", "balance")} for h in s["hunts"]] if hunts else [],
        } for s in lista],
    }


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
    if not isinstance(dados, dict) or not isinstance(dados.get("servicos"), list):
        raise ValueError("Código incompleto ou corrompido: copie de novo.")
    return dados


def html_cliente(codigo_txt, modelo=None):
    """O HTML do cliente com o código embutido: ele só dá dois cliques no arquivo."""
    with open(modelo or MODELO_CLIENTE, "r", encoding="utf-8") as f:
        html = f.read()
    tag = "<script>window.SERVICO_CODIGO = " + json.dumps(codigo_txt) + ";</script>\n"
    if "</head>" not in html:
        raise ValueError("Modelo do HTML do cliente sem </head>.")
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
