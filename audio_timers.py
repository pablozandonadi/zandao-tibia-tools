"""Timers de áudio (igual ao TibiaAudio do TibiaVision): uma tecla apertada no Tibia começa um timer,
e quando ele acaba o app toca um som. Funciona com o app minimizado.

- Teclas: o app só PERGUNTA ao Windows se as teclas cadastradas estão apertadas (GetAsyncKeyState),
  várias vezes por segundo. Não grava o que é digitado, não manda tecla nenhuma, não mexe no jogo.
- Por padrão só conta com o Tibia em foco (client.exe), para "K" num navegador não disparar o timer.
- Som: MCI do Windows (winmm), que toca .wav e .mp3 com volume, sem biblioteca extra.
  Os sons prontos são gerados pelo próprio app (sons/), os do usuário ficam em sons_usuario/.

Modos de um timer:
  "reinicia" - cada aperto (re)começa a contagem, mesmo no meio;
  "ignora"   - apertar enquanto conta não faz nada; ao acabar avisa e espera o próximo aperto;
  "loop"     - um aperto começa a repetir sozinho (avisa a cada volta); outro aperto para.
"antes" (s): o som toca esse tanto antes de acabar (ex.: 3 s antes da poção).
"alerta": também mostra um texto por cima do Tibia na hora do aviso; "barra": uma barra correndo por cima
do Tibia enquanto conta (largura/espessura/posição em cfg["barra"]). Ver overlay.py.

Arquivo audio_timers.json (ao lado do programa, cada pessoa tem o seu):
  {"ligado": true, "volume": 90, "so_tibia": true,
   "timers": [{"id": "a1b2", "nome": "Poção", "tecla": {"vk": 75, "nome": "K", "ctrl": false, "shift": false,
               "alt": false}, "duracao": 120, "modo": "reinicia", "antes": 0, "som": "padrao:Potion.mp3",
               "volume": 100, "ativo": true}]}
"""

import ctypes
import json
import math
import os
import queue
import shutil
import struct
import sys
import threading
import time
import uuid
import wave

import leitor_obs
import overlay

from app_paths import data_dir, install_dir, resource_dir
BASE_DIR = data_dir()

ARQUIVO = os.path.join(BASE_DIR, "audio_timers.json")
PASTA_SONS = os.path.join(BASE_DIR, "sons")
PASTA_SONS_USUARIO = os.path.join(BASE_DIR, "sons_usuario")
# sons que vêm com o app (no .exe ficam dentro do pacote, sys._MEIPASS)
PASTA_SONS_PADRAO = os.path.join(resource_dir(), "sons_padrao")
SOM_PADRAO = "padrao:Potion.mp3"
MODOS = ("reinicia", "ignora", "loop")
PROCESSOS_TIBIA = ("client.exe", "tibia.exe")

# ---------------------------------------------------------------------------
# Configuração
# ---------------------------------------------------------------------------
PADRAO = {"ligado": True, "volume": 90, "so_tibia": True, "barra": dict(overlay.BARRA_PADRAO),
          "alerta": dict(overlay.ALERTA_PADRAO), "timers": []}


def carregar(caminho=None):
    try:
        with open(caminho or ARQUIVO, "r", encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, json.JSONDecodeError):
        d = {}
    cfg = {**PADRAO, **{k: v for k, v in d.items() if k in PADRAO}}
    cfg["timers"] = [normalizar({**t, "pos_alerta": t.get("pos_alerta") or cfg["alerta"], "cfg_barra": t.get("cfg_barra") or cfg["barra"]}) for t in cfg.get("timers") or [] if isinstance(t, dict)]
    cfg["barra"] = overlay.normalizar_barra(cfg.get("barra"))
    cfg["alerta"] = overlay.normalizar_alerta(cfg.get("alerta"))
    return cfg


def salvar(cfg, caminho=None):
    caminho = caminho or ARQUIVO
    tmp = caminho + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=1)
    os.replace(tmp, caminho)


def _duracao(v):
    """Segundos (com milissegundos) entre 0,1 s e 24 h; vazio, zero ou inválido vira o padrão (60 s)."""
    try:
        d = float(v or 0)
    except (TypeError, ValueError):
        d = 0
    return 60.0 if d <= 0 else round(max(0.1, min(24 * 3600.0, d)), 3)


def normalizar(t):
    """Garante todos os campos e valores válidos num timer vindo da tela ou do arquivo."""
    tecla = t.get("tecla") or {}
    return {
        "id": t.get("id") or uuid.uuid4().hex[:8],
        "nome": (t.get("nome") or "Timer").strip()[:40] or "Timer",
        "tecla": {"vk": int(tecla.get("vk") or 0), "nome": str(tecla.get("nome") or ""),
                  "ctrl": bool(tecla.get("ctrl")), "shift": bool(tecla.get("shift")), "alt": bool(tecla.get("alt"))},
        "duracao": _duracao(t.get("duracao")),
        "modo": t.get("modo") if t.get("modo") in MODOS else "reinicia",
        "antes": round(max(0.0, min(24 * 3600.0, float(t.get("antes") or 0))), 3),
        "som": str(t.get("som") or SOM_PADRAO),
        "sem_som": bool(t.get("sem_som", False)),
        "volume": max(0, min(100, int(t.get("volume") if t.get("volume") is not None else 100))),
        "ativo": bool(t.get("ativo", True)),
        "alerta": bool(t.get("alerta", False)),   # texto na tela do Tibia na hora do aviso
        "barra": bool(t.get("barra", False)),     # barra correndo na tela do Tibia enquanto conta
        "cor": _cor(t.get("cor")),  # compatibilidade com os timers antigos
        "cor_texto": _cor(t.get("cor_texto", t.get("cor"))),
        "cor_barra": _cor(t.get("cor_barra", t.get("cor"))),
        "texto_cor_tempo": bool(t.get("texto_cor_tempo", False)),
        "barra_cor_tempo": None if t.get("barra_cor_tempo") is None else bool(t["barra_cor_tempo"]),
        "mensagem": str(t.get("mensagem") or "").strip()[:60],   # texto do alerta (vazio = automático)
        "fonte": max(14, min(96, int(t.get("fonte") or 34))),    # tamanho da letra do alerta
        "visual": overlay.timer_visual.aparencia(t.get("visual")),
        "pos_alerta": overlay.normalizar_alerta(t.get("pos_alerta")),
        "cfg_barra": overlay.normalizar_barra(t.get("cfg_barra")),
        "fixo": bool(t.get("fixo", False)),                      # alerta fica na tela até apertar a tecla de novo
        "piscar_apos_finalizar": bool(t.get("piscar_apos_finalizar", False)),
        "piscar": _piscar(t.get("piscar")),                       # alerta pisca nos últimos N segundos (0 = não)
        "personagem": str(t.get("personagem") or "").strip()[:40],   # só dispara quando este personagem está em uso ("" = antigo, sem vínculo: parado)
        # "obs": quem conta é o número no ícone da magia; "slot": as cargas/o tempo embaixo do colar ou anel (leitor_obs)
        "gatilho": t.get("gatilho") if t.get("gatilho") in ("obs", "slot") else "tecla",
        "obs": _obs(t.get("obs")),
    }


def _obs(v):
    """Timer "Ler do OBS": onde está o ícone na imagem do OBS (caixa x0,y0,x1,y1), a foto dele pronto (PNG base64)
    e o menor cooldown que conta como volta (o cooldown de grupo de outra magia, ~2 s, não conta)."""
    v = v if isinstance(v, dict) else {}
    try:
        caixa = [int(n) for n in v.get("caixa") or []]
    except (TypeError, ValueError):
        caixa = []
    if len(caixa) != 4 or min(caixa) < 0 or caixa[2] - caixa[0] != caixa[3] - caixa[1] or not 8 <= caixa[2] - caixa[0] <= 128:
        caixa = []
    icone = str(v.get("icone") or "")
    try:
        minimo = float(v.get("minimo", 3))
    except (TypeError, ValueError):
        minimo = 3.0
    try:
        abaixo = int(v.get("abaixo") or 0)
    except (TypeError, ValueError):
        abaixo = 0
    return {"caixa": caixa, "icone": icone if caixa and len(icone) <= 60000 else "",
            "minimo": round(max(1.0, min(60.0, minimo)), 1),
            "abaixo": max(0, min(9999, abaixo))}   # item no slot: avisa quando o número chega a este valor (0 = só no fim)


def cor_alerta(t, fracao):
    if t.get("texto_cor_tempo"):
        return "#%02X%02X%02X" % overlay.timer_visual.cor_progresso(fracao)
    return t.get("cor_texto", t.get("cor", "amarelo"))


def progresso_alerta(t, fracao):
    return {"fracao": max(0, min(1, fracao)), "duracao": t["duracao"]} if t.get("texto_cor_tempo") else None


def ativos(timers, personagem):
    """Os timers que valem agora: os do personagem em uso. Os antigos (sem personagem) ficam parados até serem vinculados."""
    return [t for t in timers if personagem and t.get("personagem") == personagem]


PISCAR_OPCOES = (0, 1, 2, 3, 5)


def _piscar(v):
    try:
        v = int(v or 0)
    except (TypeError, ValueError):
        return 0
    return v if v in PISCAR_OPCOES else 0


def texto_piscando(t):
    """Texto do alerta piscando no fim (com aviso 0, o texto automático seria "acabou!" antes da hora)."""
    if t["mensagem"]:
        return t["mensagem"]
    if min(t["antes"], t["duracao"]):
        return texto_alerta(t)
    if t.get("gatilho") == "slot":
        return texto_alerta(t)
    return f"{t['nome']} quase pronta!" if t.get("gatilho") == "obs" else f"{t['nome']} acabando!"


def _cor(c):
    if c in overlay.CORES:
        return c
    if isinstance(c, str) and len(c) == 7 and c.startswith("#"):
        try:
            int(c[1:], 16)
            return c.upper()
        except ValueError:
            pass
    return "amarelo"


def texto_alerta(t, finalizado=False):
    if t["mensagem"]:
        return t["mensagem"]
    if t.get("gatilho") == "slot":   # item no slot: "acabando" quando chega ao limite, "acabou" quando some
        return f"{t['nome']}: {t['_resta']}" if t.get("_resta") and not finalizado else f"{t['nome']} acabou!"
    antes = 0 if finalizado else min(t["antes"], t["duracao"])
    if t.get("gatilho") == "obs":   # cooldown de magia: o aviso é que ela ficou (ou vai ficar) pronta
        return f"{t['nome']} pronta em {antes:g}s" if antes else f"{t['nome']} pronta!"
    return f"{t['nome']} acaba em {antes:g}s" if antes else f"{t['nome']} acabou!"


# ---------------------------------------------------------------------------
# Lógica de um timer (sem Windows: dá para testar com um relógio falso)
# ---------------------------------------------------------------------------
class EstadoTimer:
    def __init__(self, cfg):
        self.cfg = cfg
        self.fim = None        # quando acaba a volta atual (time.monotonic) ou None se parado
        self.tocou = False     # já tocou o aviso desta volta?

    @property
    def rodando(self):
        return self.fim is not None

    def _comecar(self, agora):
        self.fim = agora + self.cfg["duracao"]
        self.tocou = False

    def apertou(self, agora):
        modo = self.cfg["modo"]
        if modo == "reinicia":
            self._comecar(agora)
        elif modo == "ignora":
            if not self.rodando:
                self._comecar(agora)
        elif modo == "loop":
            if self.rodando:
                self.fim = None  # segundo aperto para o loop
            else:
                self._comecar(agora)

    def tick(self, agora):
        """Avança o tempo. Devolve True quando é hora de tocar o som."""
        if not self.rodando:
            return False
        tocar = False
        antes = min(self.cfg["antes"], self.cfg["duracao"])
        if not self.tocou and agora >= self.fim - antes:
            tocar, self.tocou = True, True
        if agora >= self.fim:
            if self.cfg["modo"] == "loop":
                # próxima volta (se o app travou e perdeu voltas, não toca várias seguidas)
                while self.fim <= agora:
                    self.fim += self.cfg["duracao"]
                self.tocou = antes > 0 and agora >= self.fim - antes
            else:
                self.fim = None
        return tocar

    def restante(self, agora):
        return max(0.0, self.fim - agora) if self.rodando else None


class EstadoObs(EstadoTimer):
    """Timer "Ler do OBS": o tempo vem do número escrito no ícone (leitor_obs), não de uma tecla com duração fixa.
    Uma volta começa quando aparece um cooldown de pelo menos cfg["obs"]["minimo"] s e acaba quando o cooldown
    desta magia acaba. Se a beam (ou outra coisa) cortar o cooldown, o número cai e a volta segue.

    O Tibia corta a fração ("38" = de 38 a 39 s; "5.7" = de 5,7 a 5,8 s), então cada foto diz que o fim está numa
    faixa [agora + número, agora + número + passo). Cada foto nova estreita essa faixa (o fim estimado é o meio);
    se a foto não cabe nela, o cooldown foi cortado e a faixa recomeça pela foto.
    O ícone mostra o maior entre o cooldown da magia e o de grupo (~2 s depois de qualquer magia de ataque):
    quando a magia está acabando e o número sobe para um valor pequeno, é o de grupo tapando o fim, e ele é
    ignorado (o aviso toca quando a magia acaba, para dar tempo de escolhê-la na próxima janela)."""
    TREMOR = 0.04   # a foto pode ser de um quadro um pouco antes ou depois da hora marcada

    def __init__(self, cfg):
        super().__init__(dict(cfg))
        self.cfg["modo"] = "ignora"
        self.visto = ""      # última leitura: cd, pronta, escura, nao_confere, sem_obs
        self._prontas = 0
        self._faixa = None   # (de, até): onde o fim desta volta pode estar
        self._queda = False  # viu uma queda grande do número e espera a próxima foto confirmar

    def usar_cfg(self, cfg):
        """Configuração nova (salvou na tela) sem perder a volta que está contando."""
        duracao = self.cfg["duracao"]
        self.cfg = dict(cfg)
        self.cfg["modo"] = "ignora"
        if self.rodando:
            self.cfg["duracao"] = duracao

    def apertou(self, agora):
        pass   # quem começa é o jogo, não a tecla

    def leitura(self, agora, situacao, texto=None):
        """Uma leitura do ícone. Devolve True quando começou uma volta nova (para tirar o aviso anterior da tela)."""
        self.visto = situacao
        if situacao == "pronta":
            self._prontas += 1
            # ícone limpo = magia pronta. Perto do fim uma foto basta; longe dele, espera a segunda confirmar.
            if self.rodando and (self._prontas >= 2 or self.fim - agora < 1.5):
                self.fim = min(self.fim, agora)
            return False
        self._prontas = 0
        if situacao != "cd":
            return False
        valor = float(texto)
        passo = 0.1 if "." in str(texto) else 1.0
        de, ate = agora + valor - self.TREMOR, agora + valor + passo + self.TREMOR
        resta = self.restante(agora)
        if resta is None or valor > resta + 1.5:      # cooldown novo (ou soltou de novo antes de eu ver acabar)
            if valor < self.cfg["obs"]["minimo"]:
                return False                            # cooldown de grupo de outra magia: não é volta
            self._faixa = (de, ate)
            self.fim = agora + valor + passo / 2
            self.cfg["duracao"] = max(0.1, valor + passo / 2)
            self.tocou = self._queda = False
            return True
        antigo_de, antigo_ate = self._faixa or (self.fim, self.fim)
        if de >= antigo_ate and valor < self.cfg["obs"]["minimo"]:
            return False                                # cooldown de grupo tapando o fim desta magia
        novo_de, novo_ate = max(antigo_de, de), min(antigo_ate, ate)
        if novo_de >= novo_ate:                         # não cabe: o cooldown foi cortado (beam) ou a leitura mudou
            if antigo_de - ate > 3 and not self._queda:  # queda grande só vale se a próxima foto confirmar
                self._queda = True
                return False
            novo_de, novo_ate = de, ate
        self._queda = False
        self._faixa = (novo_de, novo_ate)
        self.fim = (novo_de + novo_ate) / 2
        return False


def texto_resta(texto):
    """"5" -> "5 cargas"; "3m" -> "3 min"."""
    if texto.endswith("m"):
        return f"{texto[:-1]} min"
    return f"{texto} carga" if texto == "1" else f"{texto} cargas"


class EstadoSlot(EstadoObs):
    """Timer "Item no slot": lê as cargas ("348") ou o tempo ("56m") embaixo do colar ou do anel (leitor_obs.ler_slot).
    Avisa uma vez quando o número chega a cfg["obs"]["abaixo"] e de novo quando o item acaba: some do slot (cargas)
    ou descarrega (tempo) e o número desaparece. Volta a vigiar quando um item com número aparece no slot."""
    FALTAS = 6     # pontos seguidos sem o item para dizer que acabou: "vazio" vale 3, o mesmo item sem número vale 1
                   # (2 fotos com o slot vazio, ou 6 fotos sem o número: um cursor passando por cima não basta).
                   # Na última carga (ou no último minuto), uma foto com o slot vazio já basta.

    def __init__(self, cfg):
        super().__init__(cfg)
        self.cfg["antes"], self.cfg["barra"] = 0, False   # não conta tempo: sem "avisar antes" em segundos e sem barra
        self.conta = ""         # último número lido ("348", "56m")
        self._tem = False       # o item está no slot (o número apareceu)
        self._faltas = 0
        self._avisou = False    # já avisou "acabando" com este item
        self._avisar = False    # o motor toca o aviso de "acabando" no próximo passo

    def usar_cfg(self, cfg):
        super().usar_cfg(cfg)
        self.cfg["antes"], self.cfg["barra"] = 0, False

    @property
    def no_fim(self):
        """O item está na última carga ou no último minuto: o motor lê o OBS sem pausa e uma foto vazia já basta."""
        if not self._tem or not self.conta:
            return False
        valor = int(self.conta.rstrip("m"))
        return valor <= 1 if self.conta.endswith("m") else valor <= 2

    def leitura(self, agora, situacao, texto=None):
        """Uma leitura do slot. Devolve True quando o item (re)apareceu, para tirar o aviso de "acabou" da tela."""
        self.visto = situacao
        valor = int(texto.rstrip("m")) if texto else None
        if situacao == "conta" and valor != 0:
            self._faltas = 0
            apareceu = not self._tem
            self._tem = True
            if texto:
                self.conta = texto
                limite = self.cfg["obs"].get("abaixo", 0)
                if limite and valor <= limite and not self._avisou:
                    self._avisou = self._avisar = True
                    self.cfg["_resta"] = texto_resta(texto)
                elif valor > limite:
                    self._avisou = False   # outro item (ou mais cargas): pode avisar de novo
            return apareceu
        if not self._tem or situacao == "sem_obs":
            return False
        # sem o número: outra coisa no lugar (ou "0") vale 3; o mesmo item sem número (cursor em cima?) vale 1
        self._faltas += 3 if situacao in ("vazio", "conta") else 1
        if self._faltas >= (3 if self.no_fim else self.FALTAS):
            self._tem, self._avisou, self._faltas = False, False, 0
            self.conta, self.cfg["_resta"] = "", ""
            self.fim, self.tocou = agora, False   # o motor toca o som e mostra "acabou" no próximo passo
        return False

    def tick(self, agora):
        if self._avisar:
            self._avisar = False
            return True
        return super().tick(agora)


# ---------------------------------------------------------------------------
# Sons prontos (gerados pelo app: sem arquivo de terceiros)
# ---------------------------------------------------------------------------
# nome -> lista de (frequência Hz, duração s); 0 Hz = pausa
SONS_PRONTOS = {
    "bipe": ("Bipe", [(1046, .18)]),
    "bipe_duplo": ("Bipe duplo", [(1046, .12), (0, .07), (1046, .12)]),
    "sino": ("Sino", [(880, .5)]),
    "alarme": ("Alarme", [(988, .14), (0, .05), (784, .14), (0, .05), (988, .14), (0, .05), (784, .14)]),
    "ding": ("Ding suave", [(1318, .09), (1760, .35)]),
    "subindo": ("Subindo", [(523, .1), (659, .1), (784, .1), (1046, .2)]),
}
TAXA = 44100


def _gerar_wav(caminho, notas):
    amostras = []
    for freq, dur in notas:
        n = int(TAXA * dur)
        for i in range(n):
            if not freq:
                amostras.append(0)
                continue
            t = i / TAXA
            env = min(1.0, i / (TAXA * .005)) * math.exp(-3.2 * t / max(dur, .05))  # ataque curto + decaimento
            v = math.sin(2 * math.pi * freq * t) + .25 * math.sin(4 * math.pi * freq * t)
            amostras.append(int(max(-1, min(1, v * env * .7)) * 32767))
    with wave.open(caminho, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(TAXA)
        w.writeframes(b"".join(struct.pack("<h", a) for a in amostras))


def garantir_sons_prontos():
    os.makedirs(PASTA_SONS, exist_ok=True)
    for chave, (_, notas) in SONS_PRONTOS.items():
        caminho = os.path.join(PASTA_SONS, chave + ".wav")
        if not os.path.isfile(caminho):
            _gerar_wav(caminho, notas)


def lista_sons():
    """[{id, nome}]: os que vêm com o app + bipes gerados + os importados pelo usuário."""
    sons = [{"id": "padrao:" + a, "nome": os.path.splitext(a)[0]} for a in sons_padrao()]
    sons += [{"id": "pronto:" + k, "nome": nome} for k, (nome, _) in SONS_PRONTOS.items()]
    if os.path.isdir(PASTA_SONS_USUARIO):
        for arq in sorted(os.listdir(PASTA_SONS_USUARIO), key=str.lower):
            if arq.lower().endswith((".wav", ".mp3")):
                sons.append({"id": "usuario:" + arq, "nome": "🎵 " + os.path.splitext(arq)[0]})
    return sons


def sons_padrao():
    if not os.path.isdir(PASTA_SONS_PADRAO):
        return []
    return sorted((a for a in os.listdir(PASTA_SONS_PADRAO) if a.lower().endswith((".wav", ".mp3"))), key=str.lower)


def caminho_do_som(som_id):
    tipo, _, nome = (som_id or "").partition(":")
    if tipo == "padrao" and nome and os.path.basename(nome) == nome:
        caminho = os.path.join(PASTA_SONS_PADRAO, nome)
        if os.path.isfile(caminho):
            return caminho
    if tipo == "pronto" and nome in SONS_PRONTOS:
        return os.path.join(PASTA_SONS, nome + ".wav")
    if tipo == "usuario" and nome and os.path.basename(nome) == nome:
        caminho = os.path.join(PASTA_SONS_USUARIO, nome)
        if os.path.isfile(caminho):
            return caminho
    return os.path.join(PASTA_SONS, "bipe.wav")


def importar_som(origem):
    """Copia um .wav/.mp3 do usuário para sons_usuario/. Devolve o id do som."""
    if not origem.lower().endswith((".wav", ".mp3")):
        raise ValueError("Use um arquivo .mp3 ou .wav.")
    if os.path.getsize(origem) > 5 * 1024 * 1024:
        raise ValueError("O som pode ter no máximo 5 MB.")
    os.makedirs(PASTA_SONS_USUARIO, exist_ok=True)
    nome = os.path.basename(origem)
    shutil.copy2(origem, os.path.join(PASTA_SONS_USUARIO, nome))
    return "usuario:" + nome


# ---------------------------------------------------------------------------
# Windows: teclado, janela em foco e som
# ---------------------------------------------------------------------------
_u32 = ctypes.windll.user32 if sys.platform == "win32" else None
_k32 = ctypes.windll.kernel32 if sys.platform == "win32" else None
VK_SHIFT, VK_CONTROL, VK_MENU = 0x10, 0x11, 0x12
_NAO_TECLA = {0x01, 0x02, 0x04, 0x05, 0x06, VK_SHIFT, VK_CONTROL, VK_MENU, 0xA0, 0xA1, 0xA2, 0xA3, 0xA4, 0xA5, 0x5B, 0x5C}


def tecla_apertada(vk):
    return bool(_u32.GetAsyncKeyState(vk) & 0x8000)


def nome_da_tecla(vk):
    especiais = {0x70 + i: f"F{i + 1}" for i in range(24)}
    especiais.update({0x20: "Espaço", 0x0D: "Enter", 0x1B: "Esc", 0x09: "Tab", 0x08: "Backspace",
                      0x2D: "Insert", 0x2E: "Delete", 0x24: "Home", 0x23: "End", 0x21: "PgUp", 0x22: "PgDn",
                      0x25: "←", 0x26: "↑", 0x27: "→", 0x28: "↓"})
    if vk in especiais:
        return especiais[vk]
    if 0x60 <= vk <= 0x69:
        return f"Num {vk - 0x60}"
    scan = _u32.MapVirtualKeyW(vk, 0)
    buf = ctypes.create_unicode_buffer(32)
    if scan and _u32.GetKeyNameTextW(scan << 16, buf, 32):
        return buf.value.upper() if len(buf.value) == 1 else buf.value
    return f"Tecla {vk}"


def gravar_tecla(espera=8.0):
    """Espera a próxima tecla (com Ctrl/Shift/Alt se estiverem segurados). None se ninguém apertar."""
    soltas = {vk for vk in range(0x08, 0xFF) if vk not in _NAO_TECLA and tecla_apertada(vk)}
    limite = time.time() + espera
    while time.time() < limite:
        for vk in range(0x08, 0xFF):
            if vk in _NAO_TECLA:
                continue
            if tecla_apertada(vk):
                if vk in soltas:
                    continue
                return {"vk": vk, "nome": nome_da_tecla(vk), "ctrl": tecla_apertada(VK_CONTROL),
                        "shift": tecla_apertada(VK_SHIFT), "alt": tecla_apertada(VK_MENU)}
            soltas.discard(vk)
        time.sleep(.01)
    return None


def fmt_tempo(seg):
    seg = max(0, int(seg + .999))
    return f"{seg // 60}:{seg % 60:02d}" if seg < 3600 else f"{seg // 3600}:{seg % 3600 // 60:02d}:{seg % 60:02d}"


def texto_da_tecla(t):
    if not t or not t.get("vk"):
        return "—"
    return "+".join([m for m, on in (("Ctrl", t["ctrl"]), ("Shift", t["shift"]), ("Alt", t["alt"])) if on] + [t["nome"]])


def tibia_em_foco():
    """A janela em foco é do cliente do Tibia?"""
    from ctypes import wintypes
    hwnd = _u32.GetForegroundWindow()
    if not hwnd:
        return False
    pid = wintypes.DWORD()
    _u32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    h = _k32.OpenProcess(0x1000, False, pid.value)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return False
    try:
        buf = ctypes.create_unicode_buffer(520)
        tam = wintypes.DWORD(520)
        if not _k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(tam)):
            return False
        return os.path.basename(buf.value).lower() in PROCESSOS_TIBIA
    finally:
        _k32.CloseHandle(h)


class Tocador:
    """Toca sons numa thread só (o MCI do Windows prefere assim), um alias por arquivo."""

    def __init__(self):
        self._fila = queue.Queue()
        self._abertos = {}
        threading.Thread(target=self._rodar, daemon=True).start()

    def tocar(self, caminho, volume):
        self._fila.put((caminho, max(0, min(100, int(volume)))))

    def _mci(self, cmd):
        return ctypes.windll.winmm.mciSendStringW(cmd, None, 0, None)

    def _rodar(self):
        while True:
            caminho, volume = self._fila.get()
            try:
                alias = self._abertos.get(caminho)
                if not alias:
                    alias = f"som{len(self._abertos) + 1}"
                    if self._mci(f'open "{caminho}" type mpegvideo alias {alias}') != 0:
                        continue
                    self._abertos[caminho] = alias
                self._mci(f"setaudio {alias} volume to {volume * 10}")
                self._mci(f"play {alias} from 0")
            except Exception:
                pass


# ---------------------------------------------------------------------------
# Motor: lê as teclas, avança os timers e toca os sons
# ---------------------------------------------------------------------------
class Motor:
    INTERVALO = .015

    def __init__(self, ao_mudar=None, personagem="", obs_liberado=None):
        self.cfg = carregar()
        self._obs_liberado = obs_liberado   # "Ler do OBS" só para o administrador: sem liberação, o leitor não olha o OBS
        self.personagem = personagem or ""   # personagem em uso: só os timers dele rodam
        self.estados = {}
        self._apertadas = set()
        self._trava = threading.Lock()
        self._ao_mudar = ao_mudar          # função chamada com o estado (para a tela)
        self._ultimo_envio = 0
        self.tocador = Tocador()
        self.alerta = overlay.Overlay()
        self.barras = overlay.Barras()
        self._avisos = {}
        self._barras_individuais = {}
        self._previas = []
        self._previas_ini = 0
        self._previas_ate = 0
        self._ultima_individual = 0
        self._barras_ate = 0          # teste de posição: mostra barras de exemplo até esse instante
        self._ultima_barra = 0
        self._barras_visiveis = False
        self._alerta_fixo = None      # id do timer cujo alerta está parado na tela esperando a tecla
        self._piscou = {}             # id -> fim da volta em que o alerta já começou a piscar
        self._pisca_dono = None       # id do timer cujo alerta está piscando agora
        self._leitor = leitor_obs.Leitor(self._leitura_obs, self._ritmo_obs)   # timers "Ler do OBS"
        self._fotos_prontas = {}      # PNG base64 -> Image (foto do ícone pronto, decodificada uma vez)
        garantir_sons_prontos()
        self._sincronizar()
        threading.Thread(target=self._rodar, daemon=True).start()

    def _sincronizar(self):
        """Recria os estados quando a configuração muda, mantendo a contagem de quem continua igual."""
        novos = {}
        for t in ativos(self.cfg["timers"], self.personagem):
            antigo = self.estados.get(t["id"])
            if t["gatilho"] in ("obs", "slot"):
                classe = EstadoSlot if t["gatilho"] == "slot" else EstadoObs
                if type(antigo) is classe:
                    antigo.usar_cfg(t)
                    novos[t["id"]] = antigo
                else:
                    novos[t["id"]] = classe(t)
            elif antigo and not isinstance(antigo, EstadoObs) and antigo.cfg["duracao"] == t["duracao"] and antigo.cfg["modo"] == t["modo"]:
                antigo.cfg = t
                novos[t["id"]] = antigo
            else:
                novos[t["id"]] = EstadoTimer(t)
        for tid, antigo in self.estados.items():
            if tid not in novos or not novos[tid].cfg["ativo"]:
                antigo.fim = None
                self._piscou.pop(tid, None)
                if self._alerta_fixo == tid:
                    self._alerta_fixo = None
                if self._pisca_dono == tid:
                    self._pisca_dono = None
                self._previas = [t for t in self._previas if t["id"] != tid]
                for key in (tid, "previa:" + tid):
                    if key in self._avisos:
                        self._avisos[key].esconder()
            elif not novos[tid].cfg["alerta"]:
                self._piscou.pop(tid, None)
                if tid in self._avisos:
                    self._avisos[tid].esconder()
                if self._alerta_fixo == tid:
                    self._alerta_fixo = None
                if self._pisca_dono == tid:
                    self._pisca_dono = None
        self.estados = novos
        if getattr(self, "_leitor", None):   # (os testes montam o motor sem o __init__)
            self._leitor.definir(self._icones_obs())

    def _icones_obs(self):
        """Ícones que o leitor do OBS deve olhar: os timers "Ler do OBS" ativos, com ícone marcado, e o motor ligado."""
        icones = {}
        liberado = getattr(self, "_obs_liberado", None)
        if not self.cfg["ligado"] or (liberado is not None and not liberado()):
            return icones
        fotos = self.__dict__.setdefault("_fotos_prontas", {})
        for tid, e in self.estados.items():
            obs = e.cfg.get("obs") or {}
            if isinstance(e, EstadoObs) and e.cfg["ativo"] and obs.get("caixa") and obs.get("icone"):
                if obs["icone"] not in fotos:
                    try:
                        fotos[obs["icone"]] = leitor_obs.de_b64(obs["icone"])
                    except Exception:
                        continue
                icones[tid] = (tuple(obs["caixa"]), fotos[obs["icone"]], "slot" if isinstance(e, EstadoSlot) else "magia")
        return icones

    # Pausa entre fotos do OBS: perto de um aviso, uma foto atrás da outra (o fim fica mais certo e o ícone limpo
    # aparece logo); longe dele, menos fotos para não pesar no OBS. Parado, só espera a magia ser solta.
    RITMO_PERTO, RITMO_MEIO, RITMO_LONGE, RITMO_PARADO = 2.5, 6.0, 1.0, 0.5

    def _ritmo_obs(self):
        agora = time.monotonic()
        with self._trava:
            faltas = []
            for e in self.estados.values():
                if isinstance(e, EstadoSlot) and e.no_fim:
                    return 0.0   # colar/anel na última carga: uma foto atrás da outra para avisar assim que acabar
                if isinstance(e, EstadoObs) and e.rodando:
                    antes = min(e.cfg["antes"], e.cfg["duracao"])
                    faltas.append(e.fim - agora)
                    if antes > 0 and not e.tocou:
                        faltas.append(e.fim - antes - agora)
        if not faltas:
            return self.RITMO_PARADO
        falta = min(faltas)
        if falta <= self.RITMO_PERTO:
            return 0.0
        return leitor_obs.INTERVALO if falta <= self.RITMO_MEIO else self.RITMO_LONGE

    def _leitura_obs(self, tid, situacao, texto, quando):
        """Chamada pelo leitor do OBS a cada foto (fora da thread do motor)."""
        with self._trava:
            e = self.estados.get(tid)
            if not isinstance(e, EstadoObs) or not self.cfg["ligado"] or not e.cfg["ativo"]:
                return
            if e.leitura(quando, situacao, texto):   # volta nova: tira o aviso da anterior (igual a apertar a tecla)
                self._aviso(tid).esconder()
                if self._alerta_fixo == tid or self._pisca_dono == tid:
                    self._alerta_fixo = self._pisca_dono = None
                self._piscou.pop(tid, None)

    def definir_personagem(self, nome):
        """Troca o personagem em uso: os timers do anterior param e os do novo passam a valer."""
        with self._trava:
            if (nome or "") == self.personagem:
                return
            self.personagem = nome or ""
            self._sincronizar()

    def atualizar_cfg(self, cfg):
        with self._trava:
            self.cfg = cfg
            if not cfg["ligado"]:
                self.parar_teste()
                for e in self.estados.values():
                    e.fim = None
                self._alerta_fixo = self._pisca_dono = None
                self._piscou.clear()
                for aviso in list(self._avisos.values()):
                    aviso.esconder()
            salvar(cfg)
            self._sincronizar()

    def tocar(self, som_id, volume_timer=100):
        self.tocador.tocar(caminho_do_som(som_id), volume_timer * self.cfg["volume"] / 100)

    def testar_alerta(self, cor="amarelo", texto="Poção acaba em 3s", fonte=34, segundos=4, piscar=False, visual=None, progresso=None, pos=None):
        """segundos=0: o alerta fica na tela até parar_teste() (teste ao vivo)."""
        return self.alerta.mostrar(texto or "Poção acaba em 3s", cor, segundos, so_tibia=False, tamanho=fonte,
                                   pos=pos or self.cfg["alerta"], piscar=piscar, visual=visual, progresso=progresso)

    def _talvez_piscar(self, e, agora):
        """Nos últimos N s da volta o alerta pisca até acabar. Devolve True se está piscando nesta volta."""
        c = e.cfg
        if not (c["alerta"] and c["piscar"] and e.rodando):
            return False
        if self._piscou.get(c["id"]) == e.fim:
            return True
        resta = e.fim - agora
        if not 0 < resta <= c["piscar"]:
            return False
        self._piscou[c["id"]] = e.fim
        self._pisca_dono = c["id"]
        self._aviso(c["id"]).mostrar(texto_piscando(c), cor_alerta(c, max(0, resta) / c["duracao"]), resta,
                            tamanho=c["fonte"], pos=c["pos_alerta"], piscar=True, visual=c.get("visual"), progresso=progresso_alerta(c, max(0, resta) / c["duracao"]))
        return True

    def parar_teste(self):
        """Some com o alerta e as barras de exemplo."""
        self._barras_ate = 0
        self._previas_ate = 0
        self._ultima_barra = 0
        self.alerta.esconder()
        for key, aviso in list(self._avisos.items()):
            if key.startswith("previa:"):
                aviso.esconder()

    def testar_barras(self, segundos=6, nome=None, cor=None, loop=False, cor_tempo=None, cfg=None):
        """Mostra barras de exemplo (com a configuração atual) para ajustar a posição.
        Com nome/cor, mostra só a barra daquele timer, do jeito que vai aparecer."""
        self._cfg_barra_teste = cfg or self.cfg["barra"]
        self._barras_exemplo = (nome or "Timer", _cor(cor), cor_tempo) if (nome or cor) else None
        self._barras_ini = time.monotonic()
        self._barras_ate = self._barras_ini + (10 ** 9 if loop else segundos)   # loop: até parar_teste()
        self._ultima_barra = 0

    def _aviso(self, key):
        if key not in self._avisos:
            self._avisos[key] = overlay.Overlay()
        return self._avisos[key]

    def testar_timers(self, timers, segundos=0):
        self.parar_teste()
        self._previas = [normalizar({**t, "id": t.get("id") or "editor"}) for t in timers]
        self._previas_ini = time.monotonic()
        self._previas_ate = self._previas_ini + (segundos or 10 ** 9)
        for t in self._previas:
            if t["alerta"]:
                self._aviso("previa:" + t["id"]).mostrar(
                    texto_alerta(t, finalizado=True), cor_alerta(t, 1), segundos, so_tibia=False,
                    tamanho=t["fonte"], pos=t["pos_alerta"], visual=t["visual"], piscar=t["piscar_apos_finalizar"])
        return True

    def _desenhar_individuais(self, itens):
        presentes = set()
        for t, frac, restante, previa in itens:
            key = ("previa:" if previa else "timer:") + t["id"]
            presentes.add(key)
            if key not in self._barras_individuais:
                self._barras_individuais[key] = overlay.Barras()
            self._barras_individuais[key].atualizar(
                [(t["nome"], frac, fmt_tempo(restante), t["cor_barra"], t["barra_cor_tempo"])],
                t["cfg_barra"], so_tibia=not previa)
        for key, barra in self._barras_individuais.items():
            if key not in presentes:
                barra.atualizar([], self.cfg["barra"])

    def _itens_barras(self, agora):
        if agora < self._barras_ate:
            frac = 1 - ((agora - getattr(self, "_barras_ini", agora)) % 6) / 6   # esvazia em 6 s e recomeça
            if getattr(self, "_barras_exemplo", None):
                nome, cor, cor_tempo = self._barras_exemplo
                return [(nome, frac, fmt_tempo(frac * 60), cor, cor_tempo)]
            return [("Exemplo: Poção", frac, fmt_tempo(frac * 120), "laranja"),
                    ("Exemplo: Utito", frac * .5, fmt_tempo(frac * 10), "verde")]
        return [(e.cfg["nome"], e.restante(agora) / e.cfg["duracao"], fmt_tempo(e.restante(agora)), e.cfg.get("cor_barra", e.cfg["cor"]), e.cfg.get("barra_cor_tempo"))
                for e in self.estados.values() if e.rodando and e.cfg["barra"]]

    def parar_todos(self):
        with self._trava:
            self.parar_teste()
            for e in self.estados.values():
                e.fim = None
            self._alerta_fixo = self._pisca_dono = None
            self._piscou.clear()
            for aviso in list(self._avisos.values()):
                aviso.esconder()
        if self._ao_mudar:
            self._ao_mudar(self.estado())

    def estado(self):
        agora = time.monotonic()
        with self._trava:
            obs = any(isinstance(e, EstadoObs) for e in self.estados.values())
            return {"ligado": self.cfg["ligado"],
                    "timers": {tid: {"restante": e.restante(agora), "duracao": e.cfg["duracao"],
                                     **({"obs": e.visto} if isinstance(e, EstadoObs) else {}),
                                     **({"conta": e.conta} if isinstance(e, EstadoSlot) else {})}
                               for tid, e in self.estados.items()},
                    "obs": self._leitor.status if obs and getattr(self, "_leitor", None) else ""}

    def _rodar(self):
        while True:
            try:
                self._passo()
            except Exception:
                pass
            time.sleep(self.INTERVALO)

    def _passo(self):
        agora = time.monotonic()
        mudou = False
        with self._trava:
            ligado = self.cfg["ligado"]
            ativos = [e for e in self.estados.values()
                      if e.cfg["ativo"] and e.cfg["tecla"]["vk"] and not isinstance(e, EstadoObs)]
            if ativos:
                vks = {e.cfg["tecla"]["vk"] for e in ativos}
                agora_apertadas = {vk for vk in vks if tecla_apertada(vk)}
                novas = agora_apertadas - self._apertadas   # só a borda (apertou agora), não o segurar
                self._apertadas = agora_apertadas
                if ligado and novas and (not self.cfg["so_tibia"] or tibia_em_foco()):
                    ctrl, shift, alt = tecla_apertada(VK_CONTROL), tecla_apertada(VK_SHIFT), tecla_apertada(VK_MENU)
                    for e in ativos:
                        t = e.cfg["tecla"]
                        if t["vk"] in novas and (t["ctrl"], t["shift"], t["alt"]) == (ctrl, shift, alt):
                            e.apertou(agora)
                            self._aviso(e.cfg["id"]).esconder()
                            if self._alerta_fixo == e.cfg["id"] or self._pisca_dono == e.cfg["id"]:
                                self._alerta_fixo = self._pisca_dono = None   # recomeçou: tira o alerta da tela
                            mudou = True
            for e in self.estados.values():
                if not ligado or not e.cfg["ativo"]:
                    e.fim = None
                    continue
                fim_volta = e.fim
                piscando = self._talvez_piscar(e, agora)
                avisar = e.tick(agora)
                if avisar:
                    if not e.cfg.get("sem_som"):
                        self.tocador.tocar(caminho_do_som(e.cfg["som"]), e.cfg["volume"] * self.cfg["volume"] / 100)
                    mudou = True
                finalizou = fim_volta is not None and agora >= fim_volta
                if e.cfg["alerta"] and (finalizou or (avisar and not piscando)):
                    fixo = e.cfg["fixo"]
                    if self._pisca_dono == e.cfg["id"]:
                        self._pisca_dono = None
                    self._aviso(e.cfg["id"]).mostrar(texto_alerta(e.cfg, finalizado=finalizou), cor_alerta(e.cfg, max(0, (fim_volta or agora) - agora) / e.cfg["duracao"]), 0 if fixo else 3,
                                        tamanho=e.cfg["fonte"], pos=e.cfg["pos_alerta"], visual=e.cfg.get("visual"),
                                        piscar=finalizou and e.cfg["piscar_apos_finalizar"],
                                        progresso=progresso_alerta(e.cfg, max(0, (fim_volta or agora) - agora) / e.cfg["duracao"]))
                    self._alerta_fixo = e.cfg["id"] if fixo else None
                mudou = mudou or finalizou
            itens = self._itens_barras(agora) if agora < self._barras_ate else []
            cfg_barra = getattr(self, "_cfg_barra_teste", self.cfg["barra"])
            individuais = [(e.cfg, e.restante(agora) / e.cfg["duracao"], e.restante(agora), False)
                           for e in self.estados.values() if e.rodando and e.cfg["barra"]]
            if agora < self._previas_ate:
                individuais += [(t, 1 - ((agora-self._previas_ini) % 6)/6, 6-((agora-self._previas_ini)%6), True)
                                for t in self._previas if t["barra"]]
        if agora - self._ultima_individual >= .1:
            self._ultima_individual = agora
            self._desenhar_individuais(individuais)
        # barras por cima do Tibia: 10x por segundo enquanto há alguma (e some quando não há mais)
        if itens and agora - self._ultima_barra > .1:
            self._ultima_barra = agora
            self._barras_visiveis = True
            self.barras.atualizar(itens, cfg_barra, so_tibia=agora >= self._barras_ate)
        elif not itens and self._barras_visiveis:
            self._barras_visiveis = False
            self.barras.atualizar([], cfg_barra)
        # Atualiza também ao terminar/parar: o último segundo não pode ficar congelado na tela.
        if self._ao_mudar and (mudou or agora - self._ultimo_envio > .25):
            self._ultimo_envio = agora
            self._ao_mudar(self.estado())


# ---------------------------------------------------------------------------
# Importar do TibiaVision instalado neste PC (sons e timers da própria pessoa)
# ---------------------------------------------------------------------------
TV_DADOS = os.path.join(os.environ.get("APPDATA", ""), "TibiaVision")
# ModifierKeys do WPF (o TibiaVision é .NET): Alt=1, Control=2, Shift=4
_TV_ALT, _TV_CTRL, _TV_SHIFT = 1, 2, 4


def pastas_tibiavision():
    """Onde o TibiaVision pode estar instalado (registro do Windows + lugares comuns)."""
    achadas = []
    try:
        import winreg
        for raiz in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            for base in (r"Software\Microsoft\Windows\CurrentVersion\Uninstall",
                         r"Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"):
                try:
                    chave = winreg.OpenKey(raiz, base)
                except OSError:
                    continue
                for i in range(winreg.QueryInfoKey(chave)[0]):
                    try:
                        sub = winreg.OpenKey(chave, winreg.EnumKey(chave, i))
                        if "tibiavision" in str(winreg.QueryValueEx(sub, "DisplayName")[0]).lower():
                            achadas.append(winreg.QueryValueEx(sub, "InstallLocation")[0])
                    except OSError:
                        pass
    except ImportError:
        pass
    achadas += [os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "TibiaVision"),
                os.path.join(os.environ.get("ProgramFiles", ""), "TibiaVision"), r"Y:\TibiaVision"]
    vistos, out = set(), []
    for p in achadas:
        p = os.path.normpath(p) if p else ""
        if p and p.lower() not in vistos and os.path.isdir(os.path.join(p, "Resources", "Sounds")):
            vistos.add(p.lower())
            out.append(p)
    return out


def perfis_tibiavision():
    """[{nome, arquivo, timers}] dos perfis de áudio do TibiaVision deste PC."""
    perfis = []
    pasta = os.path.join(TV_DADOS, "Profiles")
    candidatos = [(os.path.join(TV_DADOS, "tibia_audio_settings.json"), "Atual")]
    if os.path.isdir(pasta):
        candidatos += [(os.path.join(pasta, a), a[:-len(".audio.json")]) for a in sorted(os.listdir(pasta))
                       if a.endswith(".audio.json")]
    for arq, nome in candidatos:
        try:
            with open(arq, "r", encoding="utf-8-sig") as f:
                n = len(json.load(f).get("Timers") or [])
        except (OSError, json.JSONDecodeError, AttributeError):
            continue
        perfis.append({"nome": nome, "arquivo": arq, "timers": n})
    return perfis


def importar_sons_tibiavision():
    """Copia os sons do TibiaVision instalado para sons_usuario/. Devolve quantos copiou."""
    n = 0
    os.makedirs(PASTA_SONS_USUARIO, exist_ok=True)
    for pasta in pastas_tibiavision():
        origem = os.path.join(pasta, "Resources", "Sounds")
        for arq in os.listdir(origem):
            if (arq.lower().endswith((".mp3", ".wav")) and not os.path.isfile(os.path.join(PASTA_SONS_USUARIO, arq))
                    and not os.path.isfile(os.path.join(PASTA_SONS_PADRAO, arq))):
                shutil.copy2(os.path.join(origem, arq), os.path.join(PASTA_SONS_USUARIO, arq))
                n += 1
    return n


def _som_tibiavision(t):
    custom = t.get("CustomSoundPath")
    if custom and os.path.isfile(custom) and custom.lower().endswith((".mp3", ".wav")):
        try:
            return importar_som(custom)
        except (OSError, ValueError):
            pass
    nome = str(t.get("SoundName") or "")
    for ext in (".mp3", ".wav"):
        if nome and os.path.isfile(os.path.join(PASTA_SONS_PADRAO, nome + ext)):
            return "padrao:" + nome + ext
        if nome and os.path.isfile(os.path.join(PASTA_SONS_USUARIO, nome + ext)):
            return "usuario:" + nome + ext
    return SOM_PADRAO


def timers_do_tibiavision(arquivo):
    """Converte os timers de um perfil do TibiaVision para o formato do app (chame importar_sons_tibiavision antes)."""
    with open(arquivo, "r", encoding="utf-8-sig") as f:
        dados = json.load(f)
    out = []
    for t in dados.get("Timers") or []:
        mods = int(t.get("HotkeyModifiers") or 0)
        vk = int(t.get("HotkeyCode") or 0)
        out.append(normalizar({
            "nome": t.get("Name"), "duracao": t.get("Duration"), "volume": t.get("Volume"),
            "tecla": {"vk": vk, "nome": nome_da_tecla(vk) if vk and _u32 else "", "ctrl": bool(mods & _TV_CTRL),
                      "shift": bool(mods & _TV_SHIFT), "alt": bool(mods & _TV_ALT)},
            "modo": "reinicia" if t.get("RetriggerEnabled", True) else "ignora",
            "alerta": t.get("ShowVisualAlert", False), "mensagem": t.get("AlertMessage") or "",
            "cor": t.get("AlertColor") or "branco", "fonte": t.get("AlertFontSize") or 34,
            "fixo": t.get("AlertStayUntilHotkey", False), "som": _som_tibiavision(t),
        }))
    return out
