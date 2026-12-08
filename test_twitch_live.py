import os
import tempfile
import unittest
from unittest import mock

import twitch_live as tl


class TwitchLiveTest(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()
        self.addCleanup(self.pasta.cleanup)
        for alvo, valor in (("ARQUIVO", os.path.join(self.pasta.name, "twitch_live.json")), ("APP_ID", "app123")):
            p = mock.patch.object(tl, alvo, valor)
            p.start()
            self.addCleanup(p.stop)
        tl._pendente.clear()
        self.addCleanup(tl._pendente.clear)
        self.pedidos = []

    def respostas(self, *lista):
        fila = list(lista)

        def falso(url, dados=None, json_corpo=None, timeout=20):
            self.pedidos.append((url, dados, json_corpo))
            return fila.pop(0) if fila else (200, {})
        p = mock.patch.object(tl, "_pedir", side_effect=falso)
        p.start()
        self.addCleanup(p.stop)

    def ligar(self):
        self.respostas(
            (200, {"device_code": "dev", "user_code": "ABCD-EFGH", "verification_uri": "https://www.twitch.tv/activate?x", "interval": 5}),
            (400, {"message": "authorization_pending"}),
            (200, {"access_token": "tok"}),
            (200, {"ok": True, "codigo": "TTL1.segredo", "login": "zandao"}),
            (200, {}),  # revoke
        )
        with mock.patch.object(tl.webbrowser, "open") as abrir:
            r = tl.iniciar()
        abrir.assert_called_once()
        self.assertEqual(r["codigo_usuario"], "ABCD-EFGH")
        self.assertTrue(tl.conferir()["esperando"])
        return tl.conferir()

    def test_sem_ligacao(self):
        self.assertEqual(tl.estado(), {"ok": True, "ligado": False, "login": ""})
        r = tl.enviar(set_codigo="TTW1.x")
        self.assertFalse(r["ok"])
        self.assertTrue(r["desligado"])

    def test_ligar_guarda_o_codigo_e_devolve_o_token_da_twitch(self):
        r = self.ligar()
        self.assertEqual(r, {"ok": True, "ligado": True, "login": "zandao"})
        self.assertEqual(tl.estado(), {"ok": True, "ligado": True, "login": "zandao"})
        self.assertEqual(self.pedidos[3][2], {"acao": "ligar", "token": "tok"})
        self.assertTrue(self.pedidos[4][0].endswith("/revoke"))
        self.assertEqual(self.pedidos[4][1]["token"], "tok")
        with open(tl.ARQUIVO, encoding="utf-8") as f:
            self.assertNotIn("tok", f.read())  # token da Twitch não fica no PC

    def test_ligar_recusado(self):
        self.respostas((200, {"device_code": "dev", "user_code": "X", "interval": 1}), (400, {"message": "authorization_declined"}))
        with mock.patch.object(tl.webbrowser, "open"):
            tl.iniciar()
        r = tl.conferir()
        self.assertFalse(r["ok"])
        self.assertFalse(tl.estado()["ligado"])
        self.assertFalse(tl.conferir()["ok"])  # sem login em andamento

    def test_enviar_manda_o_codigo_de_ligacao(self):
        self.ligar()
        self.respostas((200, {"ok": True, "set": "MS", "avisou": True}))
        r = tl.enviar(set_codigo="TTW1.abc")
        self.assertEqual(r, {"ok": True, "set": "MS", "roda": None, "avisou": True})
        self.assertEqual(self.pedidos[-1][2], {"acao": "enviar", "codigo": "TTL1.segredo", "set": "TTW1.abc", "roda": None})

    def test_ligacao_trocada_e_sem_internet(self):
        self.ligar()
        self.respostas((401, {"ok": False, "erro": "Ligue de novo."}), (0, {}))
        r = tl.enviar(roda_codigo="TTR1.x")
        self.assertTrue(r["desligado"])
        self.assertIn("internet", tl.enviar(roda_codigo="TTR1.x")["erro"])

    def test_desligar_apaga(self):
        self.ligar()
        self.respostas((200, {"ok": True}))
        tl.desligar()
        self.assertEqual(self.pedidos[-1][2], {"acao": "desligar", "codigo": "TTL1.segredo"})
        self.assertFalse(tl.estado()["ligado"])

    def test_sem_app_configurado(self):
        with mock.patch.object(tl, "APP_ID", ""):
            self.assertFalse(tl.iniciar()["ok"])


if __name__ == "__main__":
    unittest.main()
