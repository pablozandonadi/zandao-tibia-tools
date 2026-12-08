"""Testes da proficiência de arma e do Perk Shaping.  Rodar: python -m unittest"""

import unittest

import proficiencia as pf

SOULTAINTER = """{{Infobox_Item
| name           = Soultainter
| perk1          = {{Weapon Perk|Type_Critical_Dmg||+5.00% critical extra damage}}
| perk2          = {{Weapon Perk|Type_Element_Critical_Dmg_Death||+7.50% critical extra damage para Death spells e runes}}<br/>{{Weapon Perk|Type_Skill_Magic||+1 Magic Level}}
| perk3          = {{Weapon Perk|Spell_Great_Death_Beam|Critical_Chance|+2% critical hit chance para Great Death Beam}}<br/>{{Weapon Perk|Type_Critical_Dmg||+5.00% critical extra damage}}<br/>{{Weapon Perk|Type_Bestiary_Dmg_Inkborn||+3.00% damage contra Inkborn}}
| perk4          = {{Weapon Perk|Type_Element_Critical_Chance_Death||+1.50% critical hit chance para Death spells e runes}}<br/>{{Weapon Perk|Spell_Great_Death_Beam|Critical_Dmg|+10% critical extra damage para Great Death Beam}}<br/>{{Weapon Perk|Type_Rune_Critical_Chance||+1.00% critical hit chance para offensive runes}}
| perk5          = {{Weapon Perk|Type_Magic_Boost_Death||+2 Death Magic Level}}<br/>{{Weapon Perk|Type_Skill_Magic||+1 Magic Level}}
| perk6          = {{Weapon Perk|Type_Critical_Dmg||+10.00% critical extra damage}}<br/>{{Weapon Perk|Type_Rune_Critical_Dmg||+12.00% critical extra damage para offensive runes}}
| perk7          = {{Weapon Perk|Type_Critical_Chance||+1.00% critical hit chance}}
| notes          = nada
}}"""

OPCAO = """{{Infobox Perk Option
| name        = Armor Penetration
| perk        = Type_Armor_Penetration
| description = Aumenta a penetração de armadura dos seus ataques.
| rank0       = +4% de penetração de armadura
| rank10      = +10% de penetração de armadura
| perlevel    = +1,00% de penetração de armadura aproximadamente por nível
}}"""
OPCAO_VOC = """{{Infobox Perk Option
| name        = Spell Augment Death Echo Life Leech
| perk        = Spell_Death_Echo
| modifier    = Life_Leech
| voc         = Sorcerer
| rank0       = +1% de life leech para Death Echo
| rank10      = +12% de life leech para Death Echo
}}"""


class TestLeitura(unittest.TestCase):
    def test_perks_da_arma(self):
        cols = pf.perks_da_wikitext(SOULTAINTER)
        self.assertEqual(len(cols), 7)
        self.assertEqual([len(c) for c in cols], [1, 2, 3, 3, 2, 2, 1])
        self.assertEqual(cols[1][0], {"tipo": "Type_Element_Critical_Dmg_Death", "texto": "+7.50% critical extra damage para Death spells e runes"})
        self.assertEqual(cols[1][1]["texto"], "+1 Magic Level")
        self.assertEqual(pf.perks_da_wikitext("sem perks"), [])
        self.assertEqual(cols[2][0], {"tipo": "Spell_Great_Death_Beam", "aug": "Critical_Chance", "texto": "+2% critical hit chance para Great Death Beam"})   # variante = selo do ícone

    def test_valor_e_rotulo(self):
        self.assertEqual(pf.valor_e_rotulo("+7.50% critical extra damage para Death spells e runes"), (7.5, "%", "critical extra damage para Death spells e runes"))
        self.assertEqual(pf.valor_e_rotulo("+1 Magic Level"), (1, "", "Magic Level"))
        self.assertEqual(pf.valor_e_rotulo("+1,00% de penetração de armadura aproximadamente"), (1.0, "%", "de penetração de armadura aproximadamente"))
        self.assertEqual(pf.valor_e_rotulo("-20% algo"), (-20, "%", "algo"))
        self.assertIsNone(pf.valor_e_rotulo("texto sem número"))

    def test_opcao_de_shaping_e_valor_por_rank(self):
        o = pf.opcao_do_wikitext("Armor Penetration", OPCAO)
        self.assertEqual((o["nome"], o["voc"], o["rank0"], o["rank10"]), ("Armor Penetration", "", "+4% de penetração de armadura", "+10% de penetração de armadura"))
        self.assertEqual(pf.texto_no_rank(o, 0), "+4% de penetração de armadura")
        self.assertEqual(pf.texto_no_rank(o, 10), "+10% de penetração de armadura")
        self.assertEqual(pf.texto_no_rank(o, 5), "+7% de penetração de armadura")          # reta entre o rank 0 e o rank 10
        v = pf.opcao_do_wikitext("Spell Augment Death Echo Life Leech", OPCAO_VOC)
        self.assertEqual(v["voc"], "sorcerer")
        self.assertEqual(pf.texto_no_rank(v, 5), "+6.5% de life leech para Death Echo")
        self.assertEqual((o["perk"], o["modifier"], v["perk"], v["modifier"]), ("Type_Armor_Penetration", "", "Spell_Death_Echo", "Life_Leech"))
        self.assertIsNone(pf.opcao_do_wikitext("X", "sem infobox"))


class TestIcones(unittest.TestCase):
    def test_nomes_dos_icones_usados(self):
        armas = {"Soultainter": pf.perks_da_wikitext(SOULTAINTER)}
        op = pf.opcao_do_wikitext("Spell Augment Death Echo Life Leech", OPCAO_VOC)
        nomes = pf.nomes_de_icones(armas, [op])
        self.assertIn("Proficiency_Border", nomes)
        self.assertIn("Proficiency_Type_Critical_Dmg", nomes)
        self.assertIn("Proficiency_Spell_Great_Death_Beam", nomes)
        self.assertIn("Proficiency_Augment_Critical_Chance", nomes)
        self.assertIn("Proficiency_Spell_Death_Echo", nomes)           # ícone da opção do Perk Shaping
        self.assertIn("Proficiency_Augment_Life_Leech", nomes)

    def test_nome_na_fandom(self):
        # as imagens do tibiawiki.com.br não carregam (Cloudflare): os ícones vêm da Fandom, com o nome traduzido por regra
        self.assertEqual(pf.nome_fandom("Type_Skill_Axe"), "Axe Skill Bonus")
        self.assertEqual(pf.nome_fandom("Type_Skill_Shield"), "Shielding Skill Bonus")
        self.assertEqual(pf.nome_fandom("Type_Element_Critical_Dmg_Death"), "Death Critical Extra Damage")
        self.assertEqual(pf.nome_fandom("Type_Bestiary_Dmg_Extra_Dimensional"), "Extra Damage Against Extra Dimensional")
        self.assertEqual(pf.nome_fandom("Type_Perc_Auto_Atk_Highest_Combat"), "Highest Skill Extra Damage Auto-Attack")
        self.assertEqual(pf.nome_fandom("Type_Magic_Boost_Death"), "Death Magic Level")
        self.assertEqual(pf.nome_fandom("Type_Range"), "Attack Range")
        self.assertEqual(pf.nome_fandom("Spell_Apprentice's_Strike"), "Apprentice's Strike.gif")
        self.assertIsNone(pf.nome_fandom("Type_Desconhecido"))

    def test_extrai_os_enderecos_do_botao_desenhado(self):
        borda = "https://static.wikia.nocookie.net/tibia/images/2/25/Weapon_Proficiency_Border_Active.png/revision/latest?cb=1&amp;path-prefix=en"
        selo = "https://static.wikia.nocookie.net/tibia/images/1/10/Skillwheel_Small_Perk_Icons.png/revision/latest/window-crop/width/16/x-offset/112?cb=2&amp;format=original"
        icone = "https://static.wikia.nocookie.net/tibia/images/f/f2/Great_Death_Beam.gif/revision/latest/window-crop/width/38?cb=3&amp;format=original"
        html = (f'<p>@@0@@</p><div><div class="weapon_proficiency_icon"><div><img src="{selo}" alt="" /></div><div><img src="{borda}" alt="" /></div>'
                f'<div class="img38"><img src="{icone}" alt="" /></div></div></div><p>@@1@@</p><div><div></div><div><img src="{borda}" /></div>'
                '<div class="img32"></div></div><p>@@2@@</p>')
        r = pf.extrair_icones(html)
        self.assertEqual(r[0]["icone"], icone.replace("&amp;", "&"))
        self.assertEqual(r[0]["selo"], selo.replace("&amp;", "&"))
        self.assertEqual(r[0]["borda"], borda.replace("&amp;", "&"))
        self.assertNotIn("icone", r[1])                                    # nome que a Fandom não conhece: sem ícone


class TestCache(unittest.TestCase):
    def test_cache_com_icones_e_versao(self):
        import json, os, tempfile
        with tempfile.TemporaryDirectory() as tmp:
            arq = os.path.join(tmp, "c.json")
            chamadas = []

            def buscar():
                chamadas.append(1)
                return {"armas": {"W": [[{"tipo": "T", "texto": "+1 x"}]]}, "opcoes": [], "icones": {"Proficiency_Border": "https://x/b.gif"}}
            self.assertEqual(pf.carregar(arq, buscar)["icones"], {"Proficiency_Border": "https://x/b.gif"})
            pf.carregar(arq, buscar)
            self.assertEqual(len(chamadas), 1)                                          # 2ª vez: cache
            d = json.load(open(arq, encoding="utf-8"))
            d["v"] = 1                                                                  # versão antiga: baixa de novo
            json.dump(d, open(arq, "w", encoding="utf-8"))
            pf.carregar(arq, buscar)
            self.assertEqual(len(chamadas), 2)


class TestEfeitos(unittest.TestCase):
    def setUp(self):
        self.cols = pf.perks_da_wikitext(SOULTAINTER)
        self.arma = {"nome": "Soultainter", "perks": self.cols}

    def _soma(self, prof, opcoes=()):
        return pf.efeitos({**self.arma, "prof": prof}, opcoes)

    def test_padrao_primeira_opcao_de_cada_coluna(self):
        e = pf.efeitos(self.arma)                                                    # sem "prof": nível 7, primeira opção
        rotulos = {x["rotulo"]: x["valor"] for x in e["lista"]}
        self.assertEqual(rotulos["critical extra damage"], 15)                       # 5 (coluna 1) + 10 (coluna 6)
        self.assertEqual(rotulos["critical hit chance"], 1)
        self.assertEqual(rotulos["Death Magic Level"], 2)
        self.assertEqual(rotulos["critical extra damage para Death spells e runes"], 7.5)
        self.assertEqual(rotulos["critical hit chance para Great Death Beam"], 2)
        self.assertEqual(rotulos["critical hit chance para Death spells e runes"], 1.5)

    def test_nivel_libera_so_as_primeiras_colunas(self):
        rotulos = {x["rotulo"] for x in self._soma({"nivel": 1})["lista"]}
        self.assertEqual(rotulos, {"critical extra damage"})                         # só a coluna 1
        self.assertEqual(self._soma({"nivel": 0})["lista"], [])

    def test_escolha_por_coluna(self):
        rotulos = {x["rotulo"]: x["valor"] for x in self._soma({"nivel": 2, "escolhas": [0, 1]})["lista"]}
        self.assertEqual(rotulos, {"critical extra damage": 5, "Magic Level": 1})
        fora = {x["rotulo"] for x in self._soma({"nivel": 2, "escolhas": [0, 9]})["lista"]}   # escolha inválida volta para a primeira
        self.assertIn("critical extra damage para Death spells e runes", fora)

    def test_reshape_vale_para_a_opcao_trocada(self):
        op = pf.opcao_do_wikitext("Armor Penetration", OPCAO)
        t = {"coluna": 2, "indice": 1, "opcao": "Armor Penetration", "rank": 10}        # trocou a 2ª opção do nível 2 (+1 Magic Level)
        base = {"nivel": 2, "escolhas": [0, 0]}
        r = {x["rotulo"]: x["valor"] for x in self._soma({**base, "trocas": [t]}, [op])["lista"]}
        self.assertEqual(r, {"critical extra damage": 5, "critical extra damage para Death spells e runes": 7.5})   # a 1ª opção está em uso: o reshape fica guardado, sem efeito
        r = {x["rotulo"]: x["valor"] for x in self._soma({**base, "escolhas": [0, 1], "trocas": [t]}, [op])["lista"]}
        self.assertEqual(r, {"critical extra damage": 5, "penetração de armadura": 10})                              # a opção trocada está em uso: vale o perk novo
        sem_indice = {"coluna": 2, "opcao": "Armor Penetration", "rank": 10}                                          # formato antigo: vale para a opção em uso
        r = {x["rotulo"]: x["valor"] for x in self._soma({**base, "escolhas": [0, 1], "trocas": [sem_indice]}, [op])["lista"]}
        self.assertEqual(r["penetração de armadura"], 10)

    def test_trocas_do_perk_shaping(self):
        op = pf.opcao_do_wikitext("Armor Penetration", OPCAO)
        t1 = {"coluna": 2, "opcao": "Armor Penetration", "rank": 10}
        r = {x["rotulo"]: x["valor"] for x in self._soma({"nivel": 2, "trocas": [t1]}, [op])["lista"]}
        self.assertEqual(r, {"critical extra damage": 5, "penetração de armadura": 10})   # trocou o perk da coluna 2
        t2 = {"coluna": 1, "opcao": "Armor Penetration", "rank": 0}
        sem_maestria = self._soma({"nivel": 2, "trocas": [t1, t2]}, [op])["lista"]
        self.assertEqual(len(sem_maestria), 2)                                       # a 2ª troca exige Maestria: ignorada
        com = {x["rotulo"]: x["valor"] for x in self._soma({"nivel": 2, "maestria": True, "trocas": [t1, t2]}, [op])["lista"]}
        self.assertEqual(com, {"penetração de armadura": 14})                     # 10 (rank 10) + 4 (rank 0), colunas 1 e 2 trocadas
        nivel0 = self._soma({"nivel": 0, "trocas": [t1]}, [op])["lista"]
        self.assertEqual(nivel0, [])                                                 # troca exige ao menos 1 nível
        fora = self._soma({"nivel": 1, "trocas": [t1]}, [op])["lista"]               # coluna 2 ainda não liberada
        self.assertEqual({x["rotulo"] for x in fora}, {"critical extra damage"})


class TestTwitch(unittest.TestCase):
    ICONES = {
        "Proficiency_Type_Critical_Dmg": "https://static.wikia.nocookie.net/tibia/images/c/c2/Weapon_Proficiency_-_General.png/revision/latest/window-crop/width/32/x-offset/224/y-offset/0/window-width/32/window-height/32?cb=1&path-prefix=en&format=original",
        "Proficiency_Spell_Great_Death_Beam": "https://static.wikia.nocookie.net/tibia/images/f/f2/Great_Death_Beam.gif/revision/latest/window-crop/width/38/x-offset/0/y-offset/0/window-width/38/window-height/38?cb=2",
        "Proficiency_Augment_Critical_Chance": "https://static.wikia.nocookie.net/tibia/images/1/10/Skillwheel_Small_Perk_Icons.png/revision/latest/window-crop/width/16/x-offset/112/y-offset/0/window-width/16/window-height/16?cb=3",
        "Proficiency_Type_Armor_Penetration": "https://static.wikia.nocookie.net/tibia/images/c/c2/Weapon_Proficiency_-_General.png/revision/latest/window-crop/width/32/x-offset/32/y-offset/0/window-width/32/window-height/32",
    }

    def test_icone_curto(self):
        self.assertEqual(pf.icone_curto(self.ICONES["Proficiency_Type_Critical_Dmg"]), "c/c2/Weapon_Proficiency_-_General.png:32:224")
        self.assertEqual(pf.icone_curto("https://x/y.gif"), "")

    def test_perk_em_uso_de_cada_coluna_com_icone(self):
        op = pf.opcao_do_wikitext("Armor Penetration", OPCAO)
        arma = {"nome": "Soultainter", "perks": pf.perks_da_wikitext(SOULTAINTER),
                "prof": {"nivel": 3, "escolhas": [0, 0, 0], "trocas": [{"coluna": 2, "indice": 0, "opcao": "Armor Penetration", "rank": 10}]}}
        c = pf.codigo_twitch(arma, {"icones": self.ICONES, "opcoes": [op]})
        self.assertEqual(c["n"], 3)
        self.assertNotIn("m", c)
        self.assertEqual(len(c["c"]), 7)
        geral = "c/c2/Weapon_Proficiency_-_General.png:32:224"
        self.assertEqual(c["c"][0], ["+5.00% critical extra damage", geral, -1, 1, [[geral, -1, -1]], 0])
        self.assertEqual(c["c"][1][:4], ["+10% de penetração de armadura", "c/c2/Weapon_Proficiency_-_General.png:32:32", -1, 1])   # reshape
        self.assertEqual(c["c"][1][4][0], ["c/c2/Weapon_Proficiency_-_General.png:32:32", -1, 10])   # a opção trocada leva o rank
        self.assertEqual(c["c"][1][4][1][2], -1)                                     # a outra opção da coluna, sem reshape
        self.assertEqual(c["c"][2][:4], ["+2% critical hit chance para Great Death Beam", "f/f2/Great_Death_Beam.gif:38:0", 112, 1])
        self.assertEqual(c["c"][2][4], [["f/f2/Great_Death_Beam.gif:38:0", 112, -1], [geral, -1, -1], ["", -1, -1]])   # 3 opções
        self.assertEqual(c["c"][2][5], 0)
        self.assertEqual(c["c"][3][3], 0)                                           # nível 4 ainda não liberado

    def test_opcao_escolhida_e_reshape_de_outra_opcao(self):
        op = pf.opcao_do_wikitext("Armor Penetration", OPCAO)
        arma = {"nome": "Soultainter", "perks": pf.perks_da_wikitext(SOULTAINTER),
                "prof": {"nivel": 7, "maestria": True, "escolhas": [0, 1, 2],
                         "trocas": [{"coluna": 3, "indice": 0, "opcao": "Armor Penetration", "rank": 4}]}}
        c = pf.codigo_twitch(arma, {"icones": self.ICONES, "opcoes": [op]})
        self.assertEqual(c["m"], 1)
        self.assertEqual(c["c"][1][5], 1)                                           # coluna 2: a 2ª opção em uso
        self.assertEqual(c["c"][2][0], "+3.00% damage contra Inkborn")             # coluna 3: a 3ª, sem troca
        self.assertEqual(c["c"][2][4][0][2], 4)                                     # a 1ª opção da coluna 3 foi trocada (rank 4)
        self.assertEqual(c["c"][2][5], 2)
        self.assertIsNone(pf.codigo_twitch({"nome": "Wand of Vortex"}, {}))         # arma sem proficiência


if __name__ == "__main__":
    unittest.main()
