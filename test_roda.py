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
        # graus das gemas no fim do código ("~G" + 3 dígitos por vessel): continua o mesmo código, com a vocação da 1ª letra
        self.assertEqual(roda.validar_codigo("S1OzEtJWXaiWkp3t4pQMLIyDsFQkJEToBlVf~G333000"), "S1OzEtJWXaiWkp3t4pQMLIyDsFQkJEToBlVf~G333000")
        self.assertEqual(roda.vocacao_do_codigo("S1OzEtJWXaiWkp3t4pQMLIyDsFQkJEToBlVf~G333000"), "Sorcerer")
        for ruim in ("", "   ", None, "abc", "X0Y2AgDP4jAQA", "K0Y2 AgDP4jAQA", "K0Y2AgDP4jAQA!", "K" * 300, "https://tibia.com/?code=%%%"):
            self.assertIsNone(roda.validar_codigo(ruim), repr(ruim))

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
        desenho = {"f": [[0, 50, 1, 3, 1]] * 36, "c": [[0, 0, 1]] * 4}                                 # o desenho vai junto
        roda.resumo_guardar("S0Y2AgDP4jAQA", secoes, self.arq, desenho=desenho)
        self.assertEqual(roda.desenho_obter("S0Y2AgDP4jAQA", self.arq), desenho)
        roda.resumo_guardar("S0Y2AgDP4jAQA", secoes, self.arq, desenho={"f": "torto"})                 # torto: fica sem
        self.assertIsNone(roda.desenho_obter("S0Y2AgDP4jAQA", self.arq))
        self.assertEqual(len(roda.resumo_obter("S0Y2AgDP4jAQA", self.arq)), 2)

    def test_resumo_de_formato_antigo_e_descartado(self):
        with open(self.arq, "w", encoding="utf-8") as f:
            json.dump({"S0Y2AgDP4jAQA": {"secoes": [{"titulo": "x", "linhas": ["texto colado"]}], "t": 1}}, f)   # sem "v": formato velho
        self.assertIsNone(roda.resumo_obter("S0Y2AgDP4jAQA", self.arq))                                        # será recalculado pelo planner

    def test_recusa_o_que_nao_presta(self):
        self.assertIsNone(roda.desenho_obter("S0Y2AgDP4jAQA", self.arq))                                       # veio sem desenho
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
        for cod in ("S1Y2AgDP4jAQA", w26, "S0Y2AgDP4jAQA"):   # todos calculados com o planner velho: saem (ele refaz ao abrir)
            self.assertIsNone(roda.resumo_obter(cod, self.resumos), cod)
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

    DESENHO = {"f": [[200, 200, 1, 46, 2]] * 18 + [[0, 300, 0, 12, 4]] * 18, "c": [[2, 400, 0], [0, 0, 7], [3, 1000, 8], [1, 250, 9]]}

    def test_desenho_vai_junto(self):
        secoes = [{"titulo": "Dedication Perks", "linhas": ["Hit Points", "+100"]}]
        d = self.abrir(roda.codigo_twitch({"titulo": "x", "codigo": "K0Y2AgDP4jAQA"}, secoes, self.DESENHO))
        self.assertEqual(d["d"], self.DESENHO)
        # desenho torto não entra (o resto do código continua)
        for torto in (None, "x", {"f": [], "c": []}, {**self.DESENHO, "c": self.DESENHO["c"][:3]},
                      {**self.DESENHO, "f": [[200, 200, 2, 46, 2]] + self.DESENHO["f"][1:]},
                      {**self.DESENHO, "f": [[True, 200, 1, 46, 2]] + self.DESENHO["f"][1:]},
                      {**self.DESENHO, "c": [[2, 400.5, 0]] + self.DESENHO["c"][1:]}):
            d = self.abrir(roda.codigo_twitch({"titulo": "x", "codigo": "K0Y2AgDP4jAQA"}, secoes, torto))
            self.assertNotIn("d", d, torto)

    def test_gemas_vao_junto(self):
        secoes = [{"titulo": "Gem Perks", "linhas": ["Mana", "+300"]}]
        com = {**self.DESENHO, "v": [[1, 2, 17, 9, 34, 26, 44, 0, 0, 0], [0, 0, 15, 0, 0, 0, 0, 3, 3, 3]]}
        d = self.abrir(roda.codigo_twitch({"titulo": "x", "codigo": "S0Y2AgDP4jAQA"}, secoes, com))
        self.assertEqual(d["d"], com)
        # vessel torto: só as gemas ficam de fora (a roda continua)
        for torto in ([[1, 3, 17, 9, 34, 26, 44, 0, 0, 0]], [[1, 2, 17, 9, 34, 26, 44, 0, 0, 4]], [[1, 2, 17, 9, 34, 26, 44, 0, 0]],
                      [[1, 2, 17, -1, 34, 26, 44, 0, 0, 0]], [], [[0] * 10] * 13, "x"):
            d = self.abrir(roda.codigo_twitch({"titulo": "x", "codigo": "S0Y2AgDP4jAQA"}, secoes, {**self.DESENHO, "v": torto}))
            self.assertEqual(d["d"], self.DESENHO, torto)

    def test_cabe_na_twitch_com_desenho(self):
        linhas = []
        for n in range(80):
            linhas += ["Perk numero %d com um nome comprido" % n, "+%d%%" % (n + 1)]
        desenho = {"f": [[n * 7 % 201, 1000, n % 2, n * 5 % 256, n % 5] for n in range(36)], "c": [[3, 999, 15]] * 4}
        desenho["v"] = [[1, 2, 17, 9 + n, 34 + n, 26 + n, 44 + n, n % 4, (n + 1) % 4, (n + 2) % 4] for n in range(8)]
        codigo = roda.codigo_twitch({"titulo": "T" * 200, "codigo": "K0Y2AgDP4jAQA"}, [{"titulo": "S" * 90, "linhas": linhas}] * 12, desenho)
        self.assertIn("d", self.abrir(codigo))
        self.assertLess(len(codigo), 5 * 1024)


if __name__ == "__main__":
    unittest.main()
