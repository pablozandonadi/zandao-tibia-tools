"""Testes dos Character Sets: cadastro, cópia na hunt e diferenças entre sets.  Rodar: python -m unittest"""

import os
import tempfile
import unittest

import sets

CAPACETE = {"nome": "Gnome Helmet", "imagem": "https://static.wikia.nocookie.net/x/Gnome_Helmet.gif", "imbue": 2, "armor": 8,
            "attrib": "magic level +2", "resist": {"energy": 8}, "desc": "Arm: 8, Magic Level +2, Energy +8%",
            "imbues": ["Powerful Void", "Powerful Strike", "Powerful Epiphany"]}
VARINHA = {"nome": "Wand of Defiance", "imbue": 3, "imbues": ["Powerful Void"]}


class TestNormalizar(unittest.TestCase):
    def test_normaliza_o_set(self):
        s = sets.normalizar_set({"titulo": "  Hunt Tokyo ", "itens": {"cabeca": CAPACETE, "arma": VARINHA}, "consumiveis": [" Mana Potion ", "", "Mana Potion"], "lixo": 1})
        self.assertEqual(s["titulo"], "Hunt Tokyo")
        self.assertEqual(set(s["itens"]), {"cabeca", "arma"})
        self.assertEqual(s["itens"]["cabeca"]["nome"], "Gnome Helmet")
        self.assertEqual(s["itens"]["cabeca"]["resist"], {"energy": 8})        # os stats ficam (a soma da fase D2 usa)
        self.assertEqual(s["consumiveis"], [{"nome": "Mana Potion"}])         # sem vazio e sem repetido (texto antigo vira {"nome"})

    def test_consumiveis_com_icone_e_trinket(self):
        s = sets.normalizar_set({"titulo": "x", "itens": {"trinket": {"nome": "Ink Blade", "resist": {"energy": 2}}},
                                 "consumiveis": [{"nome": "Mana Potion", "imagem": "https://static.wikia.nocookie.net/m.gif", "lixo": 1},
                                                 {"nome": "Health Potion", "imagem": "javascript:x"}, {"imagem": "https://x/y.gif"}, 7]})
        self.assertEqual(s["itens"]["trinket"]["nome"], "Ink Blade")
        self.assertEqual(s["consumiveis"], [{"nome": "Mana Potion", "imagem": "https://static.wikia.nocookie.net/m.gif"}, {"nome": "Health Potion"}])
        self.assertNotIn("lixo", s)

    def test_embuimentos_limitados_as_vagas_do_item(self):
        s = sets.normalizar_set({"titulo": "x", "itens": {"cabeca": CAPACETE}})
        self.assertEqual(s["itens"]["cabeca"]["imbues"], ["Powerful Void", "Powerful Strike"])   # 2 vagas
        sem_vaga = dict(VARINHA, imbue=0)
        self.assertEqual(sets.normalizar_set({"titulo": "x", "itens": {"arma": sem_vaga}})["itens"]["arma"]["imbues"], [])
        repetido = dict(VARINHA, imbues=["Powerful Void", "Powerful Void", "Powerful Strike"])
        self.assertEqual(sets.normalizar_set({"titulo": "x", "itens": {"arma": repetido}})["itens"]["arma"]["imbues"], ["Powerful Void", "Powerful Strike"])

    def test_descarta_o_que_nao_presta(self):
        s = sets.normalizar_set({"titulo": "x", "itens": {"cabelo": CAPACETE, "cabeca": {"imbue": 1}, "botas": "lixo",
                                                          "arma": dict(VARINHA, imagem="javascript:alert(1)")}})
        self.assertEqual(set(s["itens"]), {"arma"})                            # slot inexistente, item sem nome, item que não é dict
        self.assertNotIn("imagem", s["itens"]["arma"])                         # só imagem http(s)

    def test_proficiencia_da_arma(self):
        cols = [[{"tipo": "Type_Critical_Dmg", "texto": "+5.00% critical extra damage"}],
                [{"tipo": "A", "texto": "+7.50% x"}, {"tipo": "B", "texto": "+1 Magic Level"}]]
        arma = {"nome": "Soultainter", "imbue": 2, "perks": cols,
                "prof": {"nivel": 5, "maestria": True, "escolhas": [0, 1, 9, "x"],
                         "trocas": [{"coluna": 2, "opcao": "Armor Penetration", "rank": 12}, {"coluna": "a"}, {"coluna": 1, "opcao": "Y", "rank": 3}, {"coluna": 3, "opcao": "Z"}]}}
        s = sets.normalizar_set({"titulo": "x", "itens": {"arma": arma}})["itens"]["arma"]
        self.assertEqual(s["perks"], cols)
        self.assertEqual(s["prof"], {"nivel": 5, "maestria": True, "escolhas": [0, 1, 0, 0],            # escolha inválida volta para a 1ª opção
                                     "trocas": [{"coluna": 2, "opcao": "Armor Penetration", "rank": 10}]})   # rank limitado a 10; só as 2 primeiras trocas contam e a vazia no fim some
        com_indice = dict(arma, prof={"trocas": [{"coluna": 2, "indice": 1, "opcao": "X", "rank": 3}, {"coluna": 3, "indice": 9, "opcao": "Y"}]})
        trocas = sets.normalizar_set({"titulo": "x", "itens": {"arma": com_indice}})["itens"]["arma"]["prof"]["trocas"]
        self.assertEqual(trocas, [{"coluna": 2, "indice": 1, "opcao": "X", "rank": 3}, {"coluna": 3, "opcao": "Y", "rank": 0}])   # o índice vai de 0 a 2; inválido some
        buraco = dict(arma, prof={"trocas": [{}, {"coluna": 1, "opcao": "Y", "rank": 3}]})
        self.assertEqual(sets.normalizar_set({"titulo": "x", "itens": {"arma": buraco}})["itens"]["arma"]["prof"]["trocas"],
                         [{}, {"coluna": 1, "opcao": "Y", "rank": 3}])                                            # a Troca 2 continua sendo a 2ª (exige Maestria)
        padrao = sets.normalizar_set({"titulo": "x", "itens": {"arma": {"nome": "W", "perks": cols, "prof": {}}}})["itens"]["arma"]["prof"]
        self.assertEqual(padrao, {"nivel": 7, "maestria": False, "escolhas": [], "trocas": []})          # começa com a 1ª opção de cada coluna, sem Maestria
        sem = sets.normalizar_set({"titulo": "x", "itens": {"cabeca": {"nome": "H", "perks": cols, "prof": {"nivel": 3}}}})["itens"]["cabeca"]
        self.assertNotIn("perks", sem)                                                               # só a arma tem proficiência
        self.assertNotIn("prof", sem)

    def test_vocacao_do_set(self):
        self.assertEqual(sets.normalizar_set({"titulo": "x", "itens": {"arma": VARINHA}, "voc": "sorcerer"})["voc"], "sorcerer")
        self.assertNotIn("voc", sets.normalizar_set({"titulo": "x", "itens": {"arma": VARINHA}, "voc": "mago"}))   # inválida some
        self.assertNotIn("voc", sets.normalizar_set({"titulo": "x", "itens": {"arma": VARINHA}}))
        self.assertEqual(sets.diferencas(sets.normalizar_set({"titulo": "a", "itens": {"arma": VARINHA}, "voc": "sorcerer"}),
                                         sets.normalizar_set({"titulo": "a", "itens": {"arma": VARINHA}, "voc": "druid"})), [])   # vocação não conta como diferença

    def test_vazio_nulo_e_rotulo(self):
        self.assertIsNone(sets.normalizar_set(None))                           # None = não informado (hunts antigas)
        self.assertEqual(sets.normalizar_set("lixo"), {})                      # {} = sem set
        self.assertEqual(sets.normalizar_set({"titulo": "x", "itens": {}, "consumiveis": []}), {})
        self.assertEqual(sets.rotulo_set(None), "Set não informado")
        self.assertEqual(sets.rotulo_set({}), "Sem set")
        self.assertEqual(sets.rotulo_set({"titulo": "Hunt Tokyo", "itens": {"arma": VARINHA}}), "Set: Hunt Tokyo")
        self.assertEqual(sets.normalizar_set({"itens": {"arma": VARINHA}})["titulo"], "Set sem título")


class TestCadastro(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.arq = os.path.join(self.tmp.name, "sets.json")

    def tearDown(self):
        self.tmp.cleanup()

    def test_salvar_listar_obter_remover(self):
        self.assertEqual(sets.listar(self.arq), [])
        a = sets.salvar({"titulo": "Tokyo", "itens": {"arma": VARINHA}}, self.arq)
        self.assertTrue(a["id"])
        b = sets.salvar({"titulo": "Ingol", "itens": {"cabeca": CAPACETE}}, self.arq)
        self.assertEqual([x["titulo"] for x in sets.listar(self.arq)], ["Tokyo", "Ingol"])
        self.assertEqual(sets.obter(b["id"], self.arq)["itens"]["cabeca"]["nome"], "Gnome Helmet")
        # salvar com o mesmo id edita em vez de duplicar
        a2 = sets.salvar({"id": a["id"], "titulo": "Tokyo 2", "itens": {"arma": VARINHA}}, self.arq)
        self.assertEqual(a2["id"], a["id"])
        self.assertEqual([x["titulo"] for x in sets.listar(self.arq)], ["Tokyo 2", "Ingol"])
        self.assertTrue(sets.remover(a["id"], self.arq))
        self.assertFalse(sets.remover(a["id"], self.arq))
        self.assertEqual(len(sets.listar(self.arq)), 1)

    def test_set_vazio_nao_e_salvo(self):
        with self.assertRaises(ValueError):
            sets.salvar({"titulo": "Vazio", "itens": {}}, self.arq)
        self.assertEqual(sets.listar(self.arq), [])

    def test_arquivo_corrompido(self):
        with open(self.arq, "w") as f:
            f.write("{quebrado")
        self.assertEqual(sets.listar(self.arq), [])

    def test_copia_para_a_hunt_nao_leva_o_id(self):
        a = sets.salvar({"titulo": "Tokyo", "itens": {"arma": VARINHA}, "consumiveis": ["Mana Potion"]}, self.arq)
        copia = sets.copia_para_hunt(a)
        self.assertNotIn("id", copia)
        self.assertEqual(copia, sets.normalizar_set(copia))                    # já é a forma normalizada


class TestDiferencas(unittest.TestCase):
    def test_lista_so_o_que_mudou(self):
        a = sets.normalizar_set({"titulo": "A", "itens": {"cabeca": CAPACETE, "arma": VARINHA}, "consumiveis": ["Mana Potion"]})
        igual_outro_titulo = sets.normalizar_set({"titulo": "B", "itens": {"cabeca": CAPACETE, "arma": VARINHA}, "consumiveis": ["Mana Potion"]})
        self.assertEqual(sets.diferencas(a, igual_outro_titulo), [])           # o título não conta
        outro = sets.normalizar_set({"titulo": "C", "itens": {"cabeca": dict(CAPACETE, imbues=["Powerful Void"]), "arma": VARINHA, "botas": {"nome": "Boots of Haste"}},
                                     "consumiveis": ["Mana Potion", "Health Potion"]})
        self.assertEqual(sets.diferencas(a, outro), ["Capacete", "Botas", "Consumíveis"])   # na ordem dos slots
        com_trinket = sets.normalizar_set({"titulo": "D", "itens": {"cabeca": CAPACETE, "arma": VARINHA, "trinket": {"nome": "Moon Mirror"}}, "consumiveis": ["Mana Potion"]})
        self.assertEqual(sets.diferencas(a, com_trinket), ["Trinket"])

    def test_item_trocado_conta(self):
        a = sets.normalizar_set({"titulo": "A", "itens": {"arma": VARINHA}})
        b = sets.normalizar_set({"titulo": "B", "itens": {"arma": {"nome": "Wand of Starstorm", "imbue": 3}}})
        self.assertEqual(sets.diferencas(a, b), ["Arma"])

    def test_sem_set_informado(self):
        a = sets.normalizar_set({"titulo": "A", "itens": {"arma": VARINHA}})
        self.assertEqual(sets.diferencas(a, {}), ["Arma"])                     # com set x sem set
        self.assertEqual(sets.diferencas({}, {}), [])


class TestCodigoTwitch(unittest.TestCase):
    @staticmethod
    def _abrir(codigo):
        import base64, json, zlib
        dados = codigo[len("TTW1."):]
        return json.loads(zlib.decompress(base64.urlsafe_b64decode(dados + "=" * (-len(dados) % 4)), -15))

    def test_codigo_compacto_que_a_extensao_le(self):
        toga = {"nome": "Toga Mortis", "imbue": 1, "imbues": ["Powerful Void"], "armor": 16, "attrib": "magic level +4", "resist": {"death": 6},
                "imagem": "https://static.wikia.nocookie.net/tibia/images/4/4a/Toga_Mortis.gif/revision/latest?cb=20190701193851&path-prefix=en"}
        codigo = sets.codigo_twitch({"id": "x", "titulo": "MS", "voc": "sorcerer", "itens": {"armadura": toga, "arma": VARINHA},
                                     "consumiveis": ["Mana Potion"]})
        self.assertTrue(codigo.startswith("TTW1."))
        self.assertEqual(self._abrir(codigo), {
            "t": "MS", "v": "sorcerer",
            "i": {"armadura": {"n": "Toga Mortis", "g": "4/4a/Toga_Mortis.gif", "b": ["Powerful Void"], "a": 16, "r": {"death": 6}, "x": "magic level +4"},
                  "arma": {"n": "Wand of Defiance", "b": ["Powerful Void"]}},
        })

    def test_arma_leva_a_proficiencia(self):
        arma = {**VARINHA, "perks": [[{"tipo": "Type_Critical_Dmg", "texto": "+5.00% critical extra damage"}]], "prof": {"nivel": 1, "maestria": True}}
        icones = {"Proficiency_Type_Critical_Dmg": "https://static.wikia.nocookie.net/tibia/images/c/c2/Weapon_Proficiency_-_General.png/revision/latest/window-crop/width/32/x-offset/224/y-offset/0/"}
        codigo = sets.codigo_twitch({"titulo": "MS", "itens": {"arma": arma}}, {"icones": icones, "opcoes": []})
        self.assertEqual(self._abrir(codigo)["i"]["arma"]["p"],
                         {"n": 1, "m": 1, "c": [["+5.00% critical extra damage", "c/c2/Weapon_Proficiency_-_General.png:32:224", -1, 1,
                                                 [["c/c2/Weapon_Proficiency_-_General.png:32:224", -1, -1]], 0]]})
        self.assertNotIn("p", self._abrir(sets.codigo_twitch({"titulo": "MS", "itens": {"arma": arma}}))["i"]["arma"])   # sem os dados: sem "p"

    def test_set_sem_itens_nao_gera_codigo(self):
        self.assertEqual(sets.codigo_twitch(None), "")
        self.assertEqual(sets.codigo_twitch({"titulo": "Só poções", "consumiveis": ["Mana Potion"]}), "")


if __name__ == "__main__":
    unittest.main()
