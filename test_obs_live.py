"""Live no OBS: estado das camadas relativo à área do jogo, servidor só local e registro de imagens."""
import http.client
import json
import unittest
from unittest.mock import patch

from PIL import Image

import layered_image
import mirror_native
import obs_live
import overlay


class EstadoTests(unittest.TestCase):
    def setUp(self):
        self.antes = dict(layered_image.ULTIMAS), mirror_native.VISIVEIS
        layered_image.ULTIMAS.clear()
        self.addCleanup(self.restaurar)

    def restaurar(self):
        layered_image.ULTIMAS.clear()
        layered_image.ULTIMAS.update(self.antes[0])
        mirror_native.VISIVEIS = self.antes[1]

    def test_camadas_relativas_a_area_do_jogo_e_mirrors_visiveis(self):
        img = Image.new('RGBA', (10, 4), 'red')
        layered_image.registrar(11, img, 200)
        layered_image.registrar(12, img, 255)
        mirror_native.VISIVEIS = [{'id': 'a', 'origem': {'x': 2393, 'y': 133, 'w': 32, 'h': 32}, 'x': 1049, 'y': 267, 'w': 40, 'h': 40}]
        janelas = {11: (110, 60, 120, 64), 12: None}   # 12 existe mas está escondida (Tibia sem foco)
        with patch.object(overlay, 'cliente_do_tibia', return_value=(100, 50, 2560, 1369)), \
                patch.object(obs_live, '_janela', side_effect=janelas.get), patch.object(obs_live, '_existe', return_value=True):
            e = obs_live.estado()
        self.assertEqual(e['tibia'], {'w': 2560, 'h': 1369})
        self.assertEqual([(c['id'], c['x'], c['y'], c['w'], c['h'], c['alfa']) for c in e['camadas']], [(11, 10, 10, 10, 4, 200)])
        self.assertEqual(e['mirrors'], mirror_native.VISIVEIS)
        self.assertIn(12, layered_image.ULTIMAS)

    def test_sem_tibia_nao_mostra_nada(self):
        layered_image.registrar(11, Image.new('RGBA', (2, 2)), 255)
        with patch.object(overlay, 'cliente_do_tibia', return_value=None):
            self.assertEqual(obs_live.estado(), {'tibia': None, 'camadas': [], 'mirrors': []})

    def test_janela_fechada_sai_do_registro(self):
        layered_image.registrar(11, Image.new('RGBA', (2, 2)), 255)
        with patch.object(overlay, 'cliente_do_tibia', return_value=(0, 0, 800, 600)), \
                patch.object(obs_live, '_janela', return_value=None), patch.object(obs_live, '_existe', return_value=False):
            obs_live.estado()
        self.assertNotIn(11, layered_image.ULTIMAS)

    def test_versao_so_muda_quando_a_imagem_muda(self):
        img = Image.new('RGBA', (2, 2))
        layered_image.registrar(7, img, 255)
        v = layered_image.ULTIMAS[7][2]
        layered_image.registrar(7, img, 40)   # o aviso piscando muda só o alfa: a página não baixa a imagem de novo
        self.assertEqual(layered_image.ULTIMAS[7][1:], (40, v))
        layered_image.registrar(7, Image.new('RGBA', (2, 2)), 40)
        self.assertNotEqual(layered_image.ULTIMAS[7][2], v)


class ServidorTests(unittest.TestCase):
    def setUp(self):
        self.assertTrue(obs_live.ligar(0))   # porta livre qualquer
        self.addCleanup(obs_live.desligar)
        self.porta = obs_live.painel()['porta']
        self.antes = dict(layered_image.ULTIMAS)
        self.addCleanup(lambda: (layered_image.ULTIMAS.clear(), layered_image.ULTIMAS.update(self.antes)))

    def pedir(self, metodo, caminho, host=None, corpo=None, cabecalhos=None):
        c = http.client.HTTPConnection('127.0.0.1', self.porta, timeout=5)
        c.request(metodo, caminho, body=corpo, headers={'Host': host or f'127.0.0.1:{self.porta}', **(cabecalhos or {})})
        r = c.getresponse()
        dados = r.read()
        c.close()
        return r.status, r.getheader('Content-Type') or '', dados

    def test_pagina_estado_e_imagem(self):
        status, tipo, html = self.pedir('GET', '/obs')
        self.assertEqual((status, tipo.split(';')[0]), (200, 'text/html'))
        self.assertIn(b'obs.js', html)
        with patch.object(overlay, 'cliente_do_tibia', return_value=None):
            status, tipo, corpo = self.pedir('GET', '/obs/estado')
        self.assertEqual((status, json.loads(corpo)['tibia']), (200, None))
        layered_image.registrar(31, Image.new('RGBA', (3, 3), 'blue'), 255)
        status, tipo, png = self.pedir('GET', '/obs/camada/31.png?v=1')
        self.assertEqual((status, tipo, png[:4]), (200, 'image/png', b'\x89PNG'))
        self.assertEqual(self.pedir('GET', '/obs/camada/99999.png')[0], 404)
        self.assertEqual(self.pedir('GET', '/../web_api.py')[0], 404)

    def test_host_de_fora_e_recusado(self):
        # um site que aponta o próprio domínio para 127.0.0.1 (DNS rebinding) não lê nada
        self.assertEqual(self.pedir('GET', '/obs/estado', host='site-malicioso.com')[0], 403)

    def test_status_da_pagina_so_com_o_cabecalho_do_app(self):
        corpo = json.dumps({'texto': 'OBS conectado: 2 Mirrors'})
        self.assertEqual(self.pedir('POST', '/obs/status', corpo=corpo)[0], 403)   # um site não manda esse cabeçalho sem permissão do navegador
        self.assertEqual(self.pedir('POST', '/obs/status', corpo=corpo, cabecalhos={'X-Tibia-Tudo': '1', 'Content-Type': 'application/json'})[0], 204)
        self.assertEqual(obs_live.painel()['status'], 'OBS conectado: 2 Mirrors')

    def test_senha_do_obs_so_com_o_cabecalho_do_app(self):
        with patch.object(obs_live, 'conexao_obs', return_value={'ativo': True, 'porta': 4455, 'senha': 'segredo'}):
            self.assertEqual(self.pedir('GET', '/obs/conexao')[0], 403)   # um site não manda esse cabeçalho sem permissão do navegador
            self.assertEqual(self.pedir('GET', '/obs/conexao', host='site-malicioso.com', cabecalhos={'X-Tibia-Tudo': '1'})[0], 403)
            status, _, corpo = self.pedir('GET', '/obs/conexao', cabecalhos={'X-Tibia-Tudo': '1'})
        self.assertEqual((status, json.loads(corpo)), (200, {'ativo': True, 'porta': 4455, 'senha': 'segredo'}))

    def test_ligar_de_novo_nao_abre_outro_servidor(self):
        self.assertTrue(obs_live.ligar(0))
        self.assertEqual(obs_live.painel()['porta'], self.porta)


class ConexaoObsTests(unittest.TestCase):
    def ler(self, conteudo):
        import os
        import tempfile
        with tempfile.TemporaryDirectory() as appdata:
            if conteudo is not None:
                pasta = os.path.join(appdata, 'obs-studio', 'plugin_config', 'obs-websocket')
                os.makedirs(pasta)
                with open(os.path.join(pasta, 'config.json'), 'w', encoding='utf-8') as f:
                    f.write(conteudo)
            with patch.dict(os.environ, {'APPDATA': appdata}):
                return obs_live.conexao_obs()

    def test_le_a_senha_que_o_obs_guardou(self):
        cfg = {'alerts_enabled': False, 'auth_required': True, 'first_load': False, 'server_enabled': True, 'server_password': 'abc123', 'server_port': 4456}
        self.assertEqual(self.ler(json.dumps(cfg)), {'ativo': True, 'porta': 4456, 'senha': 'abc123'})
        self.assertEqual(self.ler(json.dumps({**cfg, 'auth_required': False, 'server_enabled': False})), {'ativo': False, 'porta': 4456, 'senha': ''})

    def test_sem_obs_ou_arquivo_estragado_cai_na_senha_do_endereco(self):
        self.assertIsNone(self.ler(None))
        self.assertIsNone(self.ler('{quebrado'))
        self.assertIsNone(self.ler('[]'))


class ObsDeMentira:
    """Servidor obs-websocket 5 de mentira, com quadros de verdade: confere o login e responde aos pedidos."""
    SENHA = 'supersecretpassword'
    SALT, DESAFIO = 'lM1GncleQOaCu9lT1yeUZhFYnqhsLLP1G5lAGo3ixaI=', '+IxH4CnCiqpX1rM9scsNynZzbOe4KhDeYcTNS3PDaeY='

    def __init__(self, fontes):
        import socket
        import threading
        self.fontes, self.pedidos, self.login = fontes, [], None
        self.servidor = socket.create_server(('127.0.0.1', 0))
        self.porta = self.servidor.getsockname()[1]
        threading.Thread(target=self._atender, daemon=True).start()

    @staticmethod
    def _quadro(op, dados):   # do servidor: sem máscara
        n = len(dados)
        return bytes([0x80 | op, n]) + dados if n < 126 else bytes([0x80 | op, 126]) + n.to_bytes(2, 'big') + dados

    @staticmethod
    def _receber(f):   # do cliente: sempre mascarado
        b0, b1 = f.read(2)
        n = b1 & 0x7F
        if n == 126:
            n = int.from_bytes(f.read(2), 'big')
        mascara = f.read(4)
        return b0 & 0x0F, bytes(b ^ mascara[i % 4] for i, b in enumerate(f.read(n)))

    def _atender(self):
        import base64
        import hashlib
        sha = lambda t: base64.b64encode(hashlib.sha256(t.encode()).digest()).decode()
        conn, _ = self.servidor.accept()
        self.servidor.close()
        with conn, conn.makefile('rb') as f:
            while f.readline() not in (b'\r\n', b''):
                pass
            conn.sendall(b'HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n\r\n')
            enviar = lambda m: conn.sendall(self._quadro(1, json.dumps(m).encode()))
            enviar({'op': 0, 'd': {'rpcVersion': 1, 'authentication': {'challenge': self.DESAFIO, 'salt': self.SALT}}})
            self.login = json.loads(self._receber(f)[1])['d'].get('authentication')
            if self.login != sha(sha(self.SENHA + self.SALT) + self.DESAFIO):
                conn.sendall(self._quadro(8, (4009).to_bytes(2, 'big')))
                return
            enviar({'op': 2, 'd': {'negotiatedRpcVersion': 1}})
            while True:
                op, dados = self._receber(f)
                if op == 8:
                    return
                d = json.loads(dados)['d']
                tipo, resposta = d['requestType'], {}
                self.pedidos.append((tipo, d['requestData']))
                if tipo == 'GetInputList':
                    resposta = {'inputs': [{'inputName': n} for n in self.fontes]}
                elif tipo == 'GetInputSettings':
                    resposta = {'inputSettings': {'url': self.fontes[d['requestData']['inputName']]}}
                enviar({'op': 7, 'd': {'requestType': tipo, 'requestId': d['requestId'], 'requestStatus': {'result': True, 'code': 100}, 'responseData': resposta}})


class AtualizarNoObsTests(unittest.TestCase):
    def rodar(self, conexao):
        with patch.object(obs_live, 'conexao_obs', return_value=conexao):
            return obs_live.atualizar_no_obs(42011)

    def test_recarrega_so_a_pagina_deste_app(self):
        obs = ObsDeMentira({'glow+barra': 'http://127.0.0.1:42011/obs#senha=velha', 'beta': 'http://127.0.0.1:42012/obs',
                            'chat': 'https://exemplo.com/chat?' + 'x' * 200})   # endereço longo: quadro com tamanho em 2 bytes
        self.assertEqual(self.rodar({'ativo': True, 'porta': obs.porta, 'senha': ObsDeMentira.SENHA}), 1)
        apertos = [p for p in obs.pedidos if p[0] == 'PressInputPropertiesButton']
        self.assertEqual(apertos, [('PressInputPropertiesButton', {'inputName': 'glow+barra', 'propertyName': 'refreshnocache'})])

    def test_senha_recusada_obs_fechado_ou_websocket_desligado_nao_quebram(self):
        obs = ObsDeMentira({'glow+barra': 'http://127.0.0.1:42011/obs'})
        self.assertEqual(self.rodar({'ativo': True, 'porta': obs.porta, 'senha': 'errada'}), 0)
        self.assertIsNotNone(obs.login)
        self.assertEqual(obs.pedidos, [])
        import socket
        with socket.create_server(('127.0.0.1', 0)) as s:
            livre = s.getsockname()[1]
        self.assertEqual(self.rodar({'ativo': True, 'porta': livre, 'senha': ''}), 0)   # ninguém escutando: OBS fechado
        self.assertEqual(self.rodar({'ativo': False, 'porta': 1, 'senha': ''}), 0)
        self.assertEqual(self.rodar(None), 0)


class PainelTests(unittest.TestCase):
    def setUp(self):
        import web_api
        admin = patch.object(web_api, '_recurso_dono', side_effect=lambda nome: nome == 'admin_ia' and self.admin)
        self.admin = True
        admin.start()
        self.addCleanup(admin.stop)

    def test_quem_nao_e_administrador_nao_ve_nem_liga(self):
        import os
        import tempfile
        import web_api
        self.admin = False
        with tempfile.TemporaryDirectory() as pasta, patch.object(web_api, 'PREFS_PATH', os.path.join(pasta, 'preferencias.json')), \
                patch.object(obs_live, 'ligar') as ligar, patch.object(obs_live, 'avisar_obs') as avisar, patch.object(obs_live, 'conexao_obs') as conexao:
            api = web_api.API.__new__(web_api.API)
            self.assertEqual(api.obs_estado(), {'liberado': False})   # nem o endereço nem se há OBS neste PC
            r = api.obs_ligar(True)
            self.assertFalse(r['liberado'])
            self.assertIn('administrador', r['erro'])
            web_api.obs_ao_abrir({'obs_live': True})   # estava ligada antes desta regra: não religa sozinha
            self.assertNotIn('obs_live', web_api.ler_prefs())
        for chamada in (ligar, avisar, conexao):
            chamada.assert_not_called()

    def test_ao_abrir_o_app_so_religa_para_o_administrador_que_deixou_ligada(self):
        import versao
        import web_api
        porta = versao.porta_obs(versao.CANAL_APP)
        with patch.object(obs_live, 'ligar', return_value=True) as ligar, patch.object(obs_live, 'avisar_obs') as avisar:
            web_api.obs_ao_abrir({})
            ligar.assert_not_called()
            web_api.obs_ao_abrir({'obs_live': True})
            ligar.assert_called_once_with(porta)
            avisar.assert_called_once_with(porta)
        with patch.object(obs_live, 'ligar', return_value=False), patch.object(obs_live, 'avisar_obs') as avisar:
            web_api.obs_ao_abrir({'obs_live': True})   # porta ocupada
            avisar.assert_not_called()

    def test_tela_sabe_se_o_websocket_esta_ligado_sem_ver_a_senha(self):
        import web_api
        api = web_api.API.__new__(web_api.API)
        with patch.object(overlay, 'cliente_do_tibia', return_value=None):
            with patch.object(obs_live, 'conexao_obs', return_value={'ativo': True, 'porta': 4455, 'senha': 'segredo'}):
                r = api.obs_estado()
            self.assertTrue(r['liberado'])
            self.assertEqual(r['obs'], {'ativo': True})
            self.assertNotIn('segredo', json.dumps(r))
            with patch.object(obs_live, 'conexao_obs', return_value=None):
                self.assertIsNone(api.obs_estado()['obs'])   # OBS não achado: a tela mostra o campo da senha


    def test_ligar_lembra_e_porta_ocupada_avisa(self):
        import os
        import tempfile
        import versao
        import web_api
        with tempfile.TemporaryDirectory() as pasta, patch.object(web_api, 'PREFS_PATH', os.path.join(pasta, 'preferencias.json')):
            api = web_api.API.__new__(web_api.API)
            with patch.object(obs_live, 'ligar', return_value=True), patch.object(overlay, 'cliente_do_tibia', return_value=(0, 23, 2560, 1369)), \
                    patch.object(obs_live, 'avisar_obs') as avisar:
                r = api.obs_ligar(True)
            avisar.assert_called_once_with(versao.porta_obs(versao.CANAL_APP))   # o OBS recarrega a fonte que estava vazia
            self.assertTrue(web_api.ler_prefs()['obs_live'])   # liga sozinha na próxima vez que o app abrir
            self.assertEqual(r['tibia'], {'w': 2560, 'h': 1369})
            self.assertEqual(r['endereco'], f'http://127.0.0.1:{versao.porta_obs(versao.CANAL_APP)}/obs')
            with patch.object(obs_live, 'ligar', return_value=False), patch.object(overlay, 'cliente_do_tibia', return_value=None):
                r = api.obs_ligar(True)
            self.assertIn('ocupada', r['erro'])
            self.assertNotIn('obs_live', web_api.ler_prefs())
            with patch.object(obs_live, 'desligar') as desligar, patch.object(overlay, 'cliente_do_tibia', return_value=None):
                api.obs_ligar(False)
            desligar.assert_called_once()
            self.assertNotIn('obs_live', web_api.ler_prefs())

    def test_portas_separadas_por_canal(self):
        import versao
        self.assertNotEqual(versao.porta_obs('beta'), versao.porta_obs('stable'))
        self.assertFalse({versao.porta_obs('stable'), versao.porta_obs('beta')} & {versao.porta_http('stable'), versao.porta_http('beta')})


class PaginaNodeTests(unittest.TestCase):
    def test_pagina_no_obs_de_mentira(self):
        import os
        import shutil
        import subprocess
        node = shutil.which('node')
        if not node:
            self.skipTest('Node não instalado')
        r = subprocess.run([node, 'test_obs.cjs'], cwd=os.path.dirname(os.path.abspath(__file__)), capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn('OK obs', r.stdout)


if __name__ == '__main__':
    unittest.main()
