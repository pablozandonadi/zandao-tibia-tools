"""Live no OBS: entrega a uma Fonte de navegador do OBS o que o app desenha por cima do Tibia.

Só escuta em 127.0.0.1 e só lê. As camadas (barras dos timers, avisos de texto, brilho e nome dos Mirrors) vêm do
registro do layered_image, com a posição relativa à área do jogo, que é o que a Captura de jogo do OBS pega.
A imagem do item dentro de cada Mirror não passa por aqui: é pixel do Tibia, protegido contra captura; a página
(web/obs.js) monta no OBS cópias recortadas da própria Captura de jogo, com os recortes de mirror_native.VISIVEIS.
"""
import base64
import ctypes
import hashlib
import io
import json
import os
import re
import socket
import threading
import time
from ctypes import wintypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import layered_image
import mirror_native
import overlay
from app_paths import resource_dir

_servidor = None
_status = {'texto': '', 'quando': 0.0}
_png = {}   # hwnd -> (versão, bytes): cada imagem vira PNG uma vez só

if os.name == 'nt':
    _u = ctypes.WinDLL('user32')   # instância própria: os argtypes daqui não mexem nos do resto do app
    for _nome in ('IsWindow', 'IsWindowVisible'):
        getattr(_u, _nome).argtypes = [wintypes.HWND]
    _u.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.c_void_p]
    _u.GetWindowRect.argtypes = [wintypes.HWND, ctypes.c_void_p]


def _existe(hwnd):
    return bool(_u.IsWindow(hwnd))


def _janela(hwnd):
    """(esq, topo, dir, base) de uma janela visível deste processo, ou None."""
    if not _u.IsWindowVisible(hwnd):
        return None
    pid = wintypes.DWORD()
    _u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    r = wintypes.RECT()
    if pid.value != os.getpid() or not _u.GetWindowRect(hwnd, ctypes.byref(r)):
        return None
    return r.left, r.top, r.right, r.bottom


def estado():
    """O que desenhar agora, em pixels da área do jogo: {'tibia': {w, h}, 'camadas': [...], 'mirrors': [...]}."""
    cliente = overlay.cliente_do_tibia()
    if not cliente:
        return {'tibia': None, 'camadas': [], 'mirrors': []}
    cx, cy, largura, altura = cliente
    camadas = []
    for hwnd, (_, alfa, versao) in list(layered_image.ULTIMAS.items()):
        r = _janela(hwnd)
        if r is None:
            if not _existe(hwnd):   # janela fechada (ex.: perfil do Mirror trocado): esquece a imagem
                layered_image.ULTIMAS.pop(hwnd, None)
                _png.pop(hwnd, None)
            continue
        camadas.append({'id': int(hwnd), 'x': r[0] - cx, 'y': r[1] - cy, 'w': r[2] - r[0], 'h': r[3] - r[1], 'alfa': alfa, 'v': versao})
    return {'tibia': {'w': largura, 'h': altura}, 'camadas': camadas, 'mirrors': list(mirror_native.VISIVEIS)}


def conexao_obs():
    """O WebSocket do OBS como o próprio OBS guardou (vale a senha atual, mesmo depois de "Gerar senha" + Aplicar).
    {'ativo', 'porta', 'senha'}, ou None se o OBS não guarda a configuração aqui (ex.: OBS portátil)."""
    caminho = os.path.join(os.environ.get('APPDATA', ''), 'obs-studio', 'plugin_config', 'obs-websocket', 'config.json')
    try:
        with open(caminho, encoding='utf-8-sig') as f:
            c = json.load(f)
        return {'ativo': bool(c.get('server_enabled')), 'porta': int(c.get('server_port') or 4455),
                'senha': str(c.get('server_password') or '') if c.get('auth_required') else ''}
    except (OSError, ValueError, TypeError, AttributeError):
        return None


def _sha_b64(texto):
    return base64.b64encode(hashlib.sha256(texto.encode()).digest()).decode()


class _ObsWs:
    """Cliente mínimo do obs-websocket 5 (JSON, sem eventos): o bastante para o app pedir coisas ao OBS.
    Hello (op 0) -> Identify (op 1, com o login se o OBS pedir) -> Identified (op 2); pedido (op 6) -> resposta (op 7)."""

    def __init__(self, porta, senha, timeout=5):
        self.s = socket.create_connection(('127.0.0.1', porta), timeout=timeout)
        self.f = self.s.makefile('rb')
        self.seq = 0
        try:
            self._entrar(porta, senha)
        except BaseException:
            self.fechar()
            raise

    def _entrar(self, porta, senha):
        chave = base64.b64encode(os.urandom(16)).decode()
        self.s.sendall((f'GET / HTTP/1.1\r\nHost: 127.0.0.1:{porta}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n'
                        f'Sec-WebSocket-Key: {chave}\r\nSec-WebSocket-Version: 13\r\n\r\n').encode())
        if b' 101 ' not in self.f.readline():
            raise ConnectionError('o OBS não aceitou o WebSocket')
        while self.f.readline() not in (b'\r\n', b''):   # resto do cabeçalho da resposta
            pass
        d = {'rpcVersion': 1, 'eventSubscriptions': 0}
        auth = self._receber()['d'].get('authentication')
        if auth:
            d['authentication'] = _sha_b64(_sha_b64(senha + auth['salt']) + auth['challenge'])
        self._enviar(1, {'op': 1, 'd': d})
        if self._receber().get('op') != 2:
            raise ConnectionError('o OBS não confirmou o login')

    def pedir(self, tipo, dados=None):
        self.seq += 1
        rid = str(self.seq)
        self._enviar(1, {'op': 6, 'd': {'requestType': tipo, 'requestId': rid, 'requestData': dados or {}}})
        while True:
            m = self._receber()
            if m.get('op') == 7 and m['d'].get('requestId') == rid:
                if not m['d']['requestStatus']['result']:
                    raise RuntimeError(m['d']['requestStatus'].get('comment') or f'o OBS recusou {tipo}')
                return m['d'].get('responseData') or {}

    def fechar(self):
        try:
            self._enviar(8, b'')
        except OSError:
            pass
        self.f.close()
        self.s.close()

    def _enviar(self, op, msg):   # quadro do cliente: sempre mascarado
        dados = msg if isinstance(msg, bytes) else json.dumps(msg).encode()
        n = len(dados)
        if n < 126:
            cab = bytes([0x80 | op, 0x80 | n])
        elif n < 65536:
            cab = bytes([0x80 | op, 0x80 | 126]) + n.to_bytes(2, 'big')
        else:
            cab = bytes([0x80 | op, 0x80 | 127]) + n.to_bytes(8, 'big')
        mascara = os.urandom(4)
        self.s.sendall(cab + mascara + bytes(b ^ mascara[i % 4] for i, b in enumerate(dados)))

    def _ler(self, n):
        dados = self.f.read(n)
        if len(dados) < n:
            raise ConnectionError('o OBS fechou a conexão')
        return dados

    def _receber(self):
        texto = b''
        while True:
            b0, b1 = self._ler(2)
            n = b1 & 0x7F
            if n == 126:
                n = int.from_bytes(self._ler(2), 'big')
            elif n == 127:
                n = int.from_bytes(self._ler(8), 'big')
            mascara = self._ler(4) if b1 & 0x80 else None
            dados = self._ler(n)
            if mascara:
                dados = bytes(b ^ mascara[i % 4] for i, b in enumerate(dados))
            op = b0 & 0x0F
            if op == 8:   # 4009 = senha recusada
                raise ConnectionError(f'o OBS fechou a conexão ({int.from_bytes(dados[:2], "big") if len(dados) >= 2 else 0})')
            if op == 9:
                self._enviar(10, dados)
            elif op in (0, 1, 2):
                texto += dados
                if b0 & 0x80:
                    return json.loads(texto)


def atualizar_no_obs(porta_app):
    """Manda o OBS recarregar a página da Live (Fonte de navegador com o endereço deste app). Resolve o OBS aberto antes
    do app (a fonte ficou vazia) e, depois de uma atualização do app, a fonte pega a página nova. Quantas recarregou."""
    c = conexao_obs()
    if not c or not c['ativo']:
        return 0
    enderecos = {f'http://127.0.0.1:{porta_app}/obs', f'http://localhost:{porta_app}/obs'}
    try:
        obs = _ObsWs(c['porta'], c['senha'])
    except (OSError, ValueError, KeyError, TypeError):   # OBS fechado, senha recusada...
        return 0
    n = 0
    try:
        for i in obs.pedir('GetInputList', {'inputKind': 'browser_source'}).get('inputs', []):
            url = obs.pedir('GetInputSettings', {'inputName': i['inputName']}).get('inputSettings', {}).get('url', '')
            if str(url).split('#')[0].rstrip('/') in enderecos:
                obs.pedir('PressInputPropertiesButton', {'inputName': i['inputName'], 'propertyName': 'refreshnocache'})
                n += 1
    except (OSError, ValueError, KeyError, TypeError, RuntimeError):
        pass
    finally:
        obs.fechar()
    return n


def avisar_obs(porta_app):
    """atualizar_no_obs sem travar quem chamou (abrir o app, ligar a Live)."""
    threading.Thread(target=atualizar_no_obs, args=(porta_app,), name='obs-live-atualizar', daemon=True).start()


def png(hwnd):
    item = layered_image.ULTIMAS.get(hwnd)
    if not item:
        return None
    imagem, _, versao = item
    guardado = _png.get(hwnd)
    if not guardado or guardado[0] != versao:
        buf = io.BytesIO()
        imagem.save(buf, 'PNG')
        guardado = _png[hwnd] = (versao, buf.getvalue())
    return guardado[1]


class _Pedido(BaseHTTPRequestHandler):
    def _host_ok(self):
        # só quem chama pelo próprio endereço local: barra um site que aponta o domínio dele para 127.0.0.1
        porta = self.server.server_port
        return self.headers.get('Host', '') in (f'127.0.0.1:{porta}', f'localhost:{porta}')

    def _responder(self, codigo, tipo='text/plain; charset=utf-8', corpo=b''):
        self.send_response(codigo)
        self.send_header('Content-Type', tipo)
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def do_GET(self):
        if not self._host_ok():
            return self._responder(403)
        caminho = self.path.split('?', 1)[0]
        if caminho in ('/obs', '/obs.js'):
            nome = 'obs.html' if caminho == '/obs' else 'obs.js'
            with open(os.path.join(resource_dir(), 'web', nome), 'rb') as f:
                return self._responder(200, 'text/html; charset=utf-8' if nome == 'obs.html' else 'text/javascript; charset=utf-8', f.read())
        if caminho == '/obs/estado':
            return self._responder(200, 'application/json', json.dumps(estado()).encode())
        if caminho == '/obs/conexao':   # tem a senha do OBS: o cabeçalho próprio exige permissão que um site não tem
            if self.headers.get('X-Tibia-Tudo') != '1':
                return self._responder(403)
            return self._responder(200, 'application/json', json.dumps(conexao_obs()).encode())
        achado = re.fullmatch(r'/obs/camada/(\d{1,20})\.png', caminho)
        dados = png(int(achado.group(1))) if achado else None
        if dados:
            return self._responder(200, 'image/png', dados)
        self._responder(404)

    def do_POST(self):
        # status que a página manda (conectou no OBS, senha errada...): o cabeçalho próprio exige permissão que um site não tem
        if not self._host_ok() or self.path != '/obs/status' or self.headers.get('X-Tibia-Tudo') != '1':
            return self._responder(403)
        try:
            texto = json.loads(self.rfile.read(min(int(self.headers.get('Content-Length') or 0), 2000)) or b'{}').get('texto', '')
        except (ValueError, AttributeError):
            return self._responder(400)
        _status.update(texto=str(texto)[:300], quando=time.time())
        self._responder(204)

    def log_message(self, *args):
        pass


def ligar(porta):
    """Liga o servidor (uma vez). False se a porta estiver ocupada por outro programa."""
    global _servidor
    if _servidor:
        return True
    try:
        servidor = ThreadingHTTPServer(('127.0.0.1', porta), _Pedido)
    except OSError:
        return False
    servidor.daemon_threads = True
    threading.Thread(target=servidor.serve_forever, name='obs-live', daemon=True).start()
    _servidor = servidor
    return True


def desligar():
    global _servidor
    servidor, _servidor = _servidor, None
    if servidor:
        servidor.shutdown()
        servidor.server_close()


def painel():
    """Para a tela do app: ligado, porta e o último status da página (vazio se a página não falou nos últimos 15 s)."""
    return {'ligado': _servidor is not None, 'porta': _servidor.server_port if _servidor else None,
            'status': _status['texto'] if time.time() - _status['quando'] < 15 else ''}
