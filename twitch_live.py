"""Envio automático do set/roda para a extensão da Twitch ("📤 Mandar para a live").

Uma vez só, o streamer liga o Tibia Tudo à live: entra com a conta da Twitch (login por código, sem permissão
nenhuma: só prova qual é o canal) e a função "twitch" do Supabase (projeto tibia-tudo) devolve um código de ligação,
guardado aqui no PC (twitch_live.json, fora do backup). Depois, cada "Mandar para a live" manda o código do set/roda
(o mesmo do "Copiar para a Twitch") e a função troca na configuração da extensão e avisa quem está assistindo.
A chave da extensão fica só na função; o app não guarda senha nem token da Twitch.
"""
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser

from app_paths import data_dir

FUNCAO = "https://djuqwcwkhgpytxphcuuw.supabase.co/functions/v1/twitch"
APP_ID = "frtigmjmtber9vemu92s0qtvn0sbf1"  # client id do app "Tibia Tudo Live" na Twitch (cliente público: não tem segredo)
TWITCH_ID = "https://id.twitch.tv/oauth2/"
ARQUIVO = os.path.join(data_dir(), "twitch_live.json")
PREFIXO = "TTL1."

_pendente = {}  # login em andamento: device_code, intervalo, expira


def _pedir(url, dados=None, json_corpo=None, timeout=20):
    """POST e devolve (status, corpo em dict). Erro de rede vira (0, {})."""
    if json_corpo is not None:
        corpo, tipo = json.dumps(json_corpo).encode("utf-8"), "application/json"
    else:
        corpo, tipo = urllib.parse.urlencode(dados or {}).encode("utf-8"), "application/x-www-form-urlencoded"
    req = urllib.request.Request(url, data=corpo, method="POST",
                                 headers={"Content-Type": tipo, "User-Agent": "TibiaTudo"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            status, bruto = r.status, r.read()
    except urllib.error.HTTPError as e:
        status, bruto = e.code, e.read()
    except (urllib.error.URLError, OSError):
        return 0, {}
    try:
        lido = json.loads(bruto.decode("utf-8") or "{}")
    except ValueError:
        lido = {}
    return status, lido if isinstance(lido, dict) else {}


def _ler():
    try:
        with open(ARQUIVO, encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        return {}
    if not isinstance(d, dict) or not str(d.get("codigo", "")).startswith(PREFIXO):
        return {}
    return d


def _gravar(d):
    tmp = ARQUIVO + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False)
    os.replace(tmp, ARQUIVO)


def estado():
    d = _ler()
    return {"ok": True, "ligado": bool(d), "login": d.get("login", "")}


def iniciar():
    """Começa o login na Twitch: abre a página de ativação com o código já preenchido."""
    if not APP_ID:
        return {"ok": False, "erro": "O envio para a live ainda não está pronto nesta versão."}
    status, r = _pedir(TWITCH_ID + "device", {"client_id": APP_ID, "scopes": ""})
    if status != 200 or not r.get("device_code"):
        return {"ok": False, "erro": "Não consegui falar com a Twitch. Confira a internet e tente de novo."}
    _pendente.clear()
    _pendente.update(device_code=r["device_code"], intervalo=max(1, int(r.get("interval") or 5)),
                     expira=time.time() + int(r.get("expires_in") or 1800))
    endereco = r.get("verification_uri") or "https://www.twitch.tv/activate"
    try:
        webbrowser.open(endereco)
    except Exception:
        pass
    return {"ok": True, "codigo_usuario": r.get("user_code", ""), "endereco": endereco, "intervalo": _pendente["intervalo"]}


def conferir():
    """Vê se o streamer já autorizou na Twitch; se sim, liga e guarda o código de ligação."""
    if not _pendente:
        return {"ok": False, "erro": "Clique em Ligar com a Twitch de novo."}
    if time.time() > _pendente["expira"]:
        _pendente.clear()
        return {"ok": False, "erro": "O código venceu. Clique em Ligar com a Twitch de novo."}
    status, r = _pedir(TWITCH_ID + "token", {
        "client_id": APP_ID, "scopes": "", "device_code": _pendente["device_code"],
        "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
    })
    if status == 0:
        return {"ok": True, "esperando": True}  # rede caiu um instante: tenta de novo na próxima
    token = r.get("access_token")
    if not token:
        if r.get("message") in ("authorization_pending", "slow_down"):
            return {"ok": True, "esperando": True}
        _pendente.clear()
        return {"ok": False, "erro": "A Twitch não autorizou. Clique em Ligar com a Twitch de novo."}
    _pendente.clear()
    status, lig = _pedir(FUNCAO, json_corpo={"acao": "ligar", "token": token})
    _pedir(TWITCH_ID + "revoke", {"client_id": APP_ID, "token": token}, timeout=8)  # o token só servia para ligar
    codigo = lig.get("codigo", "")
    if status != 200 or not lig.get("ok") or not str(codigo).startswith(PREFIXO):
        return {"ok": False, "erro": lig.get("erro") or "Não consegui ligar. Tente de novo."}
    login = str(lig.get("login", ""))[:40]
    _gravar({"codigo": codigo, "login": login, "ligado_em": time.strftime("%Y-%m-%d %H:%M")})
    return {"ok": True, "ligado": True, "login": login}


def desligar():
    d = _ler()
    if d:
        _pedir(FUNCAO, json_corpo={"acao": "desligar", "codigo": d["codigo"]}, timeout=10)
    try:
        os.remove(ARQUIVO)
    except OSError:
        pass
    return {"ok": True, "ligado": False}


def enviar(set_codigo="", roda_codigo=""):
    """Manda o set e/ou a roda para a extensão da live. Devolve {ok, set, roda} ou {ok: False, erro}."""
    d = _ler()
    if not d:
        return {"ok": False, "erro": "Ligue o Tibia Tudo à sua live primeiro (Configurações › 📺 Live na Twitch).",
                "desligado": True}
    status, r = _pedir(FUNCAO, json_corpo={"acao": "enviar", "codigo": d["codigo"],
                                           "set": set_codigo or None, "roda": roda_codigo or None})
    if status == 0:
        return {"ok": False, "erro": "Sem internet (ou o servidor não respondeu). Tente de novo."}
    if status == 401:
        return {"ok": False, "erro": r.get("erro") or "A ligação com a live foi trocada. Ligue de novo.", "desligado": True}
    if status != 200 or not r.get("ok"):
        return {"ok": False, "erro": r.get("erro") or "Não consegui mandar para a live."}
    return {"ok": True, "set": r.get("set"), "roda": r.get("roda"), "avisou": bool(r.get("avisou"))}
