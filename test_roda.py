"""Testes das rodas (Wheel of Destiny): códigos, cadastro e cache dos arquivos do planner.  Rodar: python -m unittest"""

import json
import os
import tempfile
import time
import unittest

import roda


class TestCodigo(unittest.TestCase):
    def test_validar(self):
        self.assertEqual(roda.validar_codigo("K0Y2AgDP4jAQA"), "K0Y2AgDP4jAQA")
        self.assertEqual(roda.validar_codigo("  S0Y2AgDP4jAQA \n"), "S0Y2AgDP4jAQA")
        # link do planner: pega o code=
        self.assertEqual(roda.validar_codigo("https://www.tibia.com/community/?subtopic=wheelofdestinyplanner&code=K0Y2AgDP4jAQA"), "K0Y2AgDP4jAQA")
        self.assertEqual(roda.validar_codigo("K0OzEthYGBYVqKN5BM8TZiwAb-IwEA"), "K0OzEthYGBYVqKN5BM8TZiwAb-IwEA")  # tem '-'
        for ruim in ("", "   ", None, "abc", "X0Y2AgDP4jAQA", "K0Y2 AgDP4jAQA", "K0Y2AgDP4jAQA!", "K" * 300, "https://tibia.com/?code=%%%"):
            self.assertIsNone(roda.validar_codigo(ruim), repr(ruim))

    def test_codigo_de_antes_do_update(self):
        for velho in ("S0Y2AgDP4jAQA", "K0Y2AgDP4jAQA", "M0abcdefgh"):
            self.assertTrue(roda.de_antes_do_update(velho), velho)
        for atual in ("K1Y2AgDP7jAAA", "W26.eyJ2b2NhdGlvbiI6InNvcmNlcmVyIn0", "", None, "X0Y2AgDP4jAQA"):
            self.assertFalse(roda.de_antes_do_update(atual), atual)

    def test_vocacao_pela_primeira_letra(self):
        for letra, voc in (("K", "Knight"), ("P", "Paladin"), ("S", "Sorcerer"), ("D", "Druid"), ("M", "Monk")):
            self.assertEqual(roda.vocacao_do_codigo(letra + "0Y2AgDP4jAQA"), voc)
        self.assertIsNone(roda.vocacao_do_codigo("X0Y2AgDP4jAQA"))

    def test_codigo_da_roda_nova_w26(self):
        import base64
        w26 = lambda d: "W26." + base64.urlsafe_b64encode(json.dumps(d).encode()).decode().rstrip("=")
        cod = w26({"vocation": "sorcerer", "promotionPoints": 950, "points": [0, 50] + [0] * 34})
        self.assertEqual(roda.validar_codigo(cod), cod)
        self.assertEqual(roda.vocacao_do_codigo(cod), "Sorcerer")
        # link "Copy Full URL" do planner novo
        self.assertEqual(roda.validar_codigo("https://exemplo.site/#build=" + cod), cod)
        r = roda.adicionar("", cod, os.path.join(tempfile.mkdtemp(), "r.json"))
        self.assertEqual((r["vocacao"], r["titulo"]), ("Sorcerer", "Roda Sorcerer"))
        for ruim in ("W26.", "W26.!!!!!!!!!!!!!!!!!!!!", w26({"vocation": "elfo", "points": []}), w26([1, 2, 3]),
                     "W26." + "A" * 30, cod[:-3] + "%%%"):
            self.assertIsNone(roda.validar_codigo(ruim), repr(ruim))


class TestCadastro(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.arq = os.path.join(self.tmp.name, "rodas.json")

    def tearDown(self):
        self.tmp.cleanup()

    def test_adicionar_listar_remover(self):
        self.assertEqual(roda.listar(self.arq), [])
        r = roda.adicionar("Beam Master", "S0Y2AgDP4jAQA", self.arq)
        self.assertEqual((r["titulo"], r["codigo"], r["vocacao"]), ("Beam Master", "S0Y2AgDP4jAQA", "Sorcerer"))
        self.assertTrue(r["id"])
        roda.adicionar("Fire LOD", "https://www.tibia.com/community/?subtopic=wheelofdestinyplanner&code=K0Y2AgDP4jAQA", self.arq)
        self.assertEqual([x["titulo"] for x in roda.listar(self.arq)], ["Beam Master", "Fire LOD"])
        self.assertEqual(roda.obter(r["id"], self.arq)["codigo"], "S0Y2AgDP4jAQA")
        self.assertTrue(roda.remover(r["id"], self.arq))
        self.assertFalse(roda.remover(r["id"], self.arq))
        self.assertEqual([x["titulo"] for x in roda.listar(self.arq)], ["Fire LOD"])

    def test_recusa_codigo_ruim_e_titulo_vazio_vira_vocacao(self):
        with self.assertRaises(ValueError):
            roda.adicionar("X", "isso não é um código", self.arq)
        self.assertEqual(roda.adicionar("   ", "D0Y2AgDP4jAQA", self.arq)["titulo"], "Roda Druid")
        self.assertEqual(len(roda.listar(self.arq)), 1)

    def test_renomear(self):
        r = roda.adicionar("Velho", "K0Y2AgDP4jAQA", self.arq)
        self.assertTrue(roda.renomear(r["id"], "Novo", self.arq))
        self.assertEqual(roda.obter(r["id"], self.arq)["titulo"], "Novo")
        self.assertFalse(roda.renomear("nao-existe", "Y", self.arq))

    def test_atualizar_codigo_da_roda(self):
        r = roda.adicionar("Beam", "S0Y2AgDP4jAQA", self.arq)
        novo = roda.atualizar_codigo(r["id"], "S0OzEthYGBYVqKN5BM8TZiwAb-IwEA", self.arq)
        self.assertEqual((novo["id"], novo["titulo"], novo["codigo"], novo["vocacao"]), (r["id"], "Beam", "S0OzEthYGBYVqKN5BM8TZiwAb-IwEA", "Sorcerer"))
        self.assertEqual(roda.obter(r["id"], self.arq)["codigo"], "S0OzEthYGBYVqKN5BM8TZiwAb-IwEA")
        trocou = roda.atualizar_codigo(r["id"], "https://www.tibia.com/community/?subtopic=wheelofdestinyplanner&code=K0Y2AgDP4jAQA", self.arq)
        self.assertEqual(trocou["vocacao"], "Knight")                       # a vocação acompanha o código
        with self.assertRaises(ValueError):
            roda.atualizar_codigo(r["id"], "lixo", self.arq)
        self.assertEqual(roda.obter(r["id"], self.arq)["codigo"], "K0Y2AgDP4jAQA")   # o inválido não estragou nada
        self.assertIsNone(roda.atualizar_codigo("nao-existe", "K0Y2AgDP4jAQA", self.arq))

    def test_arquivo_corrompido(self):
        with open(self.arq, "w") as f:
            f.write("{quebrado")
        self.assertEqual(roda.listar(self.arq), [])

    def test_normalizar_roda_da_hunt(self):
        self.assertIsNone(roda.normalizar_roda(None))
        self.assertEqual(roda.normalizar_roda({"titulo": " Beam ", "codigo": "S0Y2AgDP4jAQA", "extra": 1}),
                         {"titulo": "Beam", "codigo": "S0Y2AgDP4jAQA"})
        self.assertEqual(roda.normalizar_roda({"titulo": "", "codigo": "K0Y2AgDP4jAQA"}), {"titulo": "Roda Knight", "codigo": "K0Y2AgDP4jAQA"})
        self.assertEqual(roda.normalizar_roda("lixo"), {})          # {} = "sem roda" (informado); None = não informada
        self.assertEqual(roda.normalizar_roda({"codigo": "ruim"}), {})
        self.assertEqual(roda.rotulo_roda(None), "Roda não informada")
        self.assertEqual(roda.rotulo_roda({}), "Sem roda")
        self.assertEqual(roda.rotulo_roda({"titulo": "Beam", "codigo": "S0Y2AgDP4jAQA"}), "Roda: Beam")


class TestResumo(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.arq = os.path.join(self.tmp.name, "resumo.json")

    def tearDown(self):
        self.tmp.cleanup()

    def test_guarda_e_devolve_o_resumo_por_codigo(self):
        secoes = [{"titulo": "Dedication", "linhas": ["+10 HP", " +5 Mana "]}, {"titulo": "Gems", "linhas": []}]
        self.assertIsNone(roda.resumo_obter("S0Y2AgDP4jAQA", self.arq))
        self.assertTrue(roda.resumo_guardar("S0Y2AgDP4jAQA", secoes, self.arq))
        self.assertEqual(roda.resumo_obter("S0Y2AgDP4jAQA", self.arq),
                         [{"titulo": "Dedication", "linhas": ["+10 HP", "+5 Mana"]}, {"titulo": "Gems", "linhas": []}])
        roda.resumo_guardar("S0Y2AgDP4jAQA", [{"titulo": "Novo", "linhas": ["x"]}], self.arq)     # o mesmo código é substituído
        self.assertEqual(roda.resumo_obter("S0Y2AgDP4jAQA", self.arq)[0]["titulo"], "Novo")

    def test_resumo_de_formato_antigo_e_descartado(self):
        with open(self.arq, "w", encoding="utf-8") as f:
            json.dump({"S0Y2AgDP4jAQA": {"secoes": [{"titulo": "x", "linhas": ["texto colado"]}], "t": 1}}, f)   # sem "v": formato velho
        self.assertIsNone(roda.resumo_obter("S0Y2AgDP4jAQA", self.arq))                                        # será recalculado pelo planner

    def test_recusa_o_que_nao_presta(self):
        self.assertFalse(roda.resumo_guardar("lixo", [{"titulo": "x", "linhas": ["y"]}], self.arq))      # código inválido
        self.assertFalse(roda.resumo_guardar("S0Y2AgDP4jAQA", "nao e lista", self.arq))
        self.assertFalse(roda.resumo_guardar("S0Y2AgDP4jAQA", [], self.arq))
        roda.resumo_guardar("S0Y2AgDP4jAQA", [{"titulo": "t" * 500, "linhas": ["l" * 500] * 100}, "lixo", {"linhas": 3}], self.arq)
        r = roda.resumo_obter("S0Y2AgDP4jAQA", self.arq)
        self.assertEqual(len(r), 1)
        self.assertEqual((len(r[0]["titulo"]), len(r[0]["linhas"]), len(r[0]["linhas"][0])), (80, 60, 200))   # limites de tamanho


class TestArquivosDoPlanner(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.pasta = os.path.join(self.tmp.name, "cache_roda")
        self.resumos = os.path.join(self.tmp.name, "resumos.json")
        self.baixados = []
        self.conteudo = b"createModule runWodPlanner SmallPerkInfos jQuery"   # tem o marcador que cada arquivo precisa ter

    def tearDown(self):
        self.tmp.cleanup()

    def _baixar(self, url):
        self.baixados.append(url)
        return self.conteudo

    def _versao_velha(self):
        with open(os.path.join(self.pasta, "versao.txt"), "w", encoding="utf-8") as f:
            f.write("2026-01-01")

    def test_baixa_uma_vez_e_usa_o_cache_sem_conferir_de_novo(self):
        r = roda.arquivos_planner(self.pasta, self._baixar, self.resumos)
        self.assertTrue(r["ok"])
        self.assertEqual(set(r["arquivos"]), set(roda.ARQUIVOS))
        self.assertEqual(len(self.baixados), len(roda.ARQUIVOS))
        self.assertTrue(all(u.startswith("https://static.tibia.com/") for u in self.baixados))
        velho = time.time() - 400 * 24 * 3600   # mesmo com a cópia muito velha: só baixa quando a versão do app muda
        for nome in roda.ARQUIVOS:
            os.utime(os.path.join(self.pasta, nome), (velho, velho))
        r = roda.arquivos_planner(self.pasta, self._baixar, self.resumos)
        self.assertFalse(r["mudou"])
        self.assertEqual(len(self.baixados), len(roda.ARQUIVOS))

    def test_versao_nova_do_app_baixa_de_novo_e_esquece_os_resumos_velhos(self):
        roda.arquivos_planner(self.pasta, self._baixar, self.resumos)
        roda.resumo_guardar("S1Y2AgDP4jAQA", [{"titulo": "Dedication Perks", "linhas": ["Hit Points", "+100"]}], self.resumos)
        w26 = "W26." + "eyJ2b2NhdGlvbiI6InNvcmNlcmVyIn0"   # {"vocation":"sorcerer"}
        roda.resumo_guardar(w26, [{"titulo": "Dedication Perks", "linhas": ["Hit Points", "+100"]}], self.resumos)
        roda.resumo_guardar("S0Y2AgDP4jAQA", [{"titulo": "Dedication Perks", "linhas": ["Hit Points", "+90"]}], self.resumos)
        self._versao_velha()
        self.conteudo = b"createModule runWodPlanner SmallPerkInfos jQuery // roda nova"
        r = roda.arquivos_planner(self.pasta, self._baixar, self.resumos)
        self.assertTrue(r["mudou"])
        self.assertIn("roda nova", r["arquivos"]["skillgrid.js"])
        self.assertIsNone(roda.resumo_obter("S1Y2AgDP4jAQA", self.resumos))   # calculado com o planner velho: sai
        self.assertIsNotNone(roda.resumo_obter(w26, self.resumos))            # a prévia da comunidade é outro planner
        self.assertIsNotNone(roda.resumo_obter("S0Y2AgDP4jAQA", self.resumos))  # de antes do update: não dá para recalcular
        with open(os.path.join(self.pasta, "versao.txt"), encoding="utf-8") as f:
            self.assertEqual(f.read(), roda.VERSAO_PLANNER)

    def test_versao_nova_e_sem_internet_usa_o_que_tem_e_tenta_depois(self):
        roda.arquivos_planner(self.pasta, self._baixar, self.resumos)
        self._versao_velha()

        def sem_internet(url):
            raise OSError("sem internet")
        r = roda.arquivos_planner(self.pasta, sem_internet, self.resumos)
        self.assertTrue(r["ok"])
        self.assertFalse(r["mudou"])
        self.assertIn("skillgrid.js", r["arquivos"])
        r = roda.arquivos_planner(self.pasta, self._baixar, self.resumos)   # voltou a internet: agora troca
        self.assertTrue(r["mudou"])

    def test_nao_mistura_arquivo_novo_com_velho(self):
        roda.arquivos_planner(self.pasta, self._baixar, self.resumos)
        self._versao_velha()
        chamadas = []

        def cai_no_meio(url):
            chamadas.append(url)
            if len(chamadas) > 1:
                raise OSError("caiu")
            return b"createModule runWodPlanner SmallPerkInfos jQuery // novo"
        r = roda.arquivos_planner(self.pasta, cai_no_meio, self.resumos)
        self.assertTrue(all("novo" not in t for t in r["arquivos"].values()))

    def test_recusa_pagina_de_erro_no_lugar_do_script(self):
        def pagina_de_verificacao(url):
            return b"<html>Just a moment... verificando seu navegador</html>"
        r = roda.arquivos_planner(self.pasta, pagina_de_verificacao, self.resumos)
        self.assertFalse(r["ok"])
        self.assertEqual(os.listdir(self.pasta), [])      # nada foi guardado

    def test_sem_cache_e_sem_internet_avisa(self):
        def sem_internet(url):
            raise OSError("sem internet")
        r = roda.arquivos_planner(self.pasta, sem_internet, self.resumos)
        self.assertFalse(r["ok"])
        self.assertIn("internet", r["erro"].lower())


class TestPaginaRodaNova(unittest.TestCase):
    PAGINA = (b'<!doctype html><html><head><title>x</title></head><body><section id="codes"></section>'
              b'<script src="presets.js?v=4"></script><script>(function(){window.__CF$cv$params={r:1}})();</script></body></html>')

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.arq = os.path.join(self.tmp.name, "cache_roda_inverno.html")
        self.baixados = []

    def tearDown(self):
        self.tmp.cleanup()

    def _baixar(self, url):
        self.baixados.append(url)
        return self.PAGINA

    def test_baixa_prepara_e_usa_o_cache(self):
        r = roda.pagina_inverno(self.arq, self._baixar)
        self.assertTrue(r["ok"])
        self.assertIn(f'<head><base href="{roda.SITE_INVERNO}">', r["html"])   # scripts e imagens vêm do site
        self.assertNotIn("__CF$cv$params", r["html"])                            # sem o script da Cloudflare
        self.assertIn('src="presets.js', r["html"])
        roda.pagina_inverno(self.arq, self._baixar)
        self.assertEqual(self.baixados, [roda.SITE_INVERNO])                     # segunda vez: do cache

    def test_pagina_errada_ou_sem_internet(self):
        r = roda.pagina_inverno(self.arq, lambda url: b"<html>Just a moment...</html>")
        self.assertFalse(r["ok"])
        self.assertFalse(os.path.exists(self.arq))
        roda.pagina_inverno(self.arq, self._baixar)
        velho = time.time() - roda.VALIDADE_INVERNO - 10
        os.utime(self.arq, (velho, velho))

        def sem_internet(url):
            raise OSError("sem internet")
        self.assertTrue(roda.pagina_inverno(self.arq, sem_internet)["ok"])    # cache velho ainda serve


if __name__ == "__main__":
    unittest.main()


class TestCodigoTwitch(unittest.TestCase):
    """Código "TTR1." da roda para a extensão da Twitch (projeto twitch-tibia-overlay, js/codec.js)."""

    @staticmethod
    def abrir(codigo):
        import base64
        import zlib
        b = codigo[5:]
        return json.loads(zlib.decompress(base64.urlsafe_b64decode(b + "=" * (-len(b) % 4)), -15).decode("utf-8"))

    def test_so_o_que_a_roda_da(self):
        secoes = [
            {"titulo": "Dedication Perks", "linhas": ["Hit Points", "+1,500", "Mana", "+0", "Capacity", "+250", "Mitigation Multiplier", "0%"]},
            {"titulo": "Revelation Perks", "linhas": ["Damage and Healing", "+20", "Avatar of Storm", "Stage 2", "Beam Mastery", "Locked"]},
            {"titulo": "Conviction Perks", "linhas": []},
            {"titulo": "Gems", "linhas": ["Augmented Great Fire Wave", "II", "Spell: dano extra", "None"]},
        ]
        codigo = roda.codigo_twitch({"titulo": "solo beam", "codigo": "S0Y2BgYJgmCSS8UxhSvBmMGFIYvI1A_BQQAQH_kQ"}, secoes)
        self.assertTrue(codigo.startswith("TTR1."))
        d = self.abrir(codigo)
        self.assertEqual((d["t"], d["v"]), ("solo beam", "sorcerer"))
        self.assertEqual(d["s"], [
            ["Dedication Perks", [["Hit Points", "+1,500"], ["Capacity", "+250"]]],
            ["Revelation Perks", [["Damage and Healing", "+20"], ["Avatar of Storm", "Stage 2"]]],
            ["Gems", [["Augmented Great Fire Wave", "II"], ["Spell: dano extra", ""]]],
        ])

    def test_sem_resumo_ou_roda_vazia(self):
        r = {"titulo": "x", "codigo": "K0Y2AgDP4jAQA"}
        self.assertEqual(roda.codigo_twitch(r, None), "")
        self.assertEqual(roda.codigo_twitch(r, []), "")
        self.assertEqual(roda.codigo_twitch(r, [{"titulo": "Dedication Perks", "linhas": ["Hit Points", "+0", "Mana", "0"]}]), "")
        self.assertEqual(roda.codigo_twitch(r, ["lixo", {"titulo": 3, "linhas": "nada"}]), "")

    def test_cabe_na_twitch(self):
        linhas = []
        for n in range(80):
            linhas += ["Perk numero %d com um nome comprido" % n, "+%d%%" % (n + 1)]
        codigo = roda.codigo_twitch({"titulo": "T" * 200, "codigo": "K0Y2AgDP4jAQA"}, [{"titulo": "S" * 90, "linhas": linhas}] * 12)
        d = self.abrir(codigo)
        self.assertEqual(len(d["t"]), 60)
        self.assertEqual(len(d["s"]), 8)
        self.assertTrue(all(len(s[1]) == 40 and len(s[0]) == 40 for s in d["s"]))
        self.assertLess(len(codigo), 5 * 1024)
