"""Serviceiro (servicos.py): normalização, preço proporcional, arquivo, código do cliente, HTML e planilha."""
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

import servicos

AQUI = os.path.dirname(os.path.abspath(__file__))


def _base():
    return {
        "perfil": {"nome": "Zandao", "pix": "zandao@exemplo.com", "pix_nome": "Zandao", "pix_cidade": "Cuiaba"},
        "clientes": [{"id": "c1", "nome": "Fulano", "contato": "fulano#1234", "obs": "paga sempre atrasado",
                      "chars": [{"id": "k1", "nome": "Fulano Knight", "vocacao": "EK", "level": 512, "mundo": "Antica"}]}],
        "servicos": [
            {"id": "s1", "cliente": "c1", "char": "k1", "data": "2026-12-08", "inicio": "14:00", "fim": "17:00", "tc": 250, "reais": 50,
             "status": "feito", "pago": True, "obs": "segredo", "hunts": [{"origem": "manual", "nome": "Falcon", "minutos": 180, "xp": 9000000, "balance": 120000}]},
            {"id": "s2", "cliente": "c1", "char": "k1", "data": "2026-12-09", "inicio": "23:00", "fim": "02:00", "tc": 250, "reais": 50,
             "status": "feito", "pago": False},
            {"id": "s3", "cliente": "c1", "char": "k1", "data": "2026-12-12", "inicio": "14:00", "fim": "17:00", "tc": 250, "reais": 50,
             "status": "agendado"},
            {"id": "s4", "cliente": "c1", "char": "k1", "data": "2026-12-10", "status": "cancelado", "tc": 250, "reais": 50},
        ],
    }


class TestNormalizar(unittest.TestCase):
    def test_vazio_tem_preco_padrao(self):
        d = servicos.normalizar({})
        self.assertEqual(d["perfil"]["tc_bloco"], 250)
        self.assertEqual(d["perfil"]["horas_bloco"], 3)
        self.assertEqual(d["perfil"]["reais_bloco"], 50)
        self.assertEqual(d["clientes"], [])
        self.assertEqual(d["servicos"], [])

    def test_horas_pelo_horario_inclusive_virando_a_noite(self):
        d = servicos.normalizar(_base())
        por_id = {s["id"]: s for s in d["servicos"]}
        self.assertEqual(por_id["s1"]["horas"], 3)
        self.assertEqual(por_id["s2"]["horas"], 3)   # 23:00 → 02:00

    def test_descarta_lixo(self):
        b = _base()
        b["servicos"].append({"id": "x", "cliente": "nao-existe", "data": "2026-12-01"})
        b["servicos"].append({"id": "y", "cliente": "c1", "data": "ontem"})
        b["servicos"].append({"id": "z", "cliente": "c1", "data": "2026-12-01", "inicio": "25:00", "status": "hackeado", "pago": "sim"})
        b["clientes"].append({"nome": ""})
        d = servicos.normalizar(b)
        ids = [s["id"] for s in d["servicos"]]
        self.assertNotIn("x", ids)
        self.assertNotIn("y", ids)
        z = next(s for s in d["servicos"] if s["id"] == "z")
        self.assertEqual((z["inicio"], z["status"], z["pago"]), ("", "agendado", False))
        self.assertEqual(len(d["clientes"]), 1)

    def test_char_de_outro_cliente_vira_vazio(self):
        b = _base()
        b["servicos"][0]["char"] = "char-de-outro"
        self.assertEqual(servicos.normalizar(b)["servicos"][0]["char"], "")

    def test_ordena_por_dia_e_hora(self):
        datas = [s["data"] for s in servicos.normalizar(_base())["servicos"]]
        self.assertEqual(datas, sorted(datas))


class TestPreco(unittest.TestCase):
    def test_proporcional_ao_bloco(self):
        perfil = servicos.normalizar({})["perfil"]
        self.assertEqual(servicos.valor_sugerido(perfil, None, 3), (250, 50.0))
        self.assertEqual(servicos.valor_sugerido(perfil, None, 1), (83, 16.67))
        self.assertEqual(servicos.valor_sugerido(perfil, None, 6), (500, 100.0))

    def test_preco_proprio_do_cliente(self):
        perfil = servicos.normalizar({})["perfil"]
        self.assertEqual(servicos.valor_sugerido(perfil, {"tc_bloco": 300, "reais_bloco": 60}, 3), (300, 60.0))
        self.assertEqual(servicos.valor_sugerido(perfil, {"tc_bloco": 0, "reais_bloco": 0}, 3), (250, 50.0))


class TestArquivo(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.mkdtemp()
        self.arq = os.path.join(self.pasta, "servicos.json")

    def tearDown(self):
        shutil.rmtree(self.pasta, ignore_errors=True)

    def test_salvar_e_carregar(self):
        salvo = servicos.salvar(_base(), self.arq)
        self.assertEqual(servicos.carregar(self.arq), salvo)
        self.assertEqual(len(salvo["servicos"]), 4)

    def test_sem_arquivo_comeca_vazio(self):
        self.assertEqual(servicos.carregar(self.arq)["servicos"], [])

    def test_arquivo_ilegivel_nao_vira_vazio(self):
        with open(self.arq, "w", encoding="utf-8") as f:
            f.write("{quebrado")
        with self.assertRaises(ValueError):
            servicos.carregar(self.arq)


class TestCliente(unittest.TestCase):
    def test_codigo_ida_e_volta_sem_dados_privados(self):
        payload = servicos.dados_cliente(_base(), "c1", "2026-12-01", "2026-12-31")
        cod = servicos.codigo(payload)
        self.assertTrue(cod.startswith("TTS1."))
        volta = servicos.ler_codigo(cod)
        self.assertEqual(volta, payload)
        texto = json.dumps(volta)
        for privado in ("segredo", "paga sempre atrasado", "fulano#1234"):
            self.assertNotIn(privado, texto)
        self.assertEqual(len(volta["servicos"]), 3)   # o cancelado não vai
        self.assertEqual(volta["serviceiro"]["pix"], "zandao@exemplo.com")
        self.assertEqual(volta["chars"][0]["nome"], "Fulano Knight")

    def test_periodo_hunts_e_pix_opcionais(self):
        p = servicos.dados_cliente(_base(), "c1", "2026-12-08", "2026-12-08", hunts=False, pix=False)
        self.assertEqual(len(p["servicos"]), 1)
        self.assertEqual(p["servicos"][0]["hunts"], [])
        self.assertNotIn("pix", p["serviceiro"])

    def test_erros_claros(self):
        with self.assertRaises(ValueError):
            servicos.dados_cliente(_base(), "nao-existe")
        with self.assertRaises(ValueError):
            servicos.dados_cliente(_base(), "c1", "2030-01-01", "2030-01-31")
        for ruim in ("", "abc", "TTS1.@@@", "TTS1.AAAA"):
            with self.assertRaises(ValueError):
                servicos.ler_codigo(ruim)

    def test_codigo_aceita_espacos_e_quebras(self):
        cod = servicos.codigo(servicos.dados_cliente(_base(), "c1"))
        quebrado = cod[:20] + "\n " + cod[20:]
        self.assertEqual(servicos.ler_codigo(quebrado)["cliente"], "Fulano")

    def test_html_do_cliente_leva_o_codigo(self):
        cod = servicos.codigo(servicos.dados_cliente(_base(), "c1"))
        html = servicos.html_cliente(cod)
        self.assertIn('window.SERVICO_CODIGO = "' + cod + '";', html)
        self.assertLess(html.index("SERVICO_CODIGO"), html.index("</head>"))
        # os dados vão já abertos (celular sem descompactador) e nada dentro deles fecha o <script>
        ini = html.index("window.SERVICO_DADOS = ") + len("window.SERVICO_DADOS = ")
        bloco = html[ini:html.index(";\n", ini)]
        self.assertEqual(json.loads(bloco), servicos.ler_codigo(cod))
        self.assertNotIn("<", bloco)

    def test_hunt_do_historico(self):
        h = {"id": "abc", "nome": "Roshamuul", "personagem": "Fulano Knight", "data_hunt": "2026-12-08 14:00",
             "resumo": {"minutos": 181, "xp": 8000000, "balance": -5000}}
        r = servicos.hunt_do_historico(h)
        self.assertEqual((r["hunt_id"], r["minutos"], r["xp"], r["balance"], r["origem"]), ("abc", 181, 8000000, -5000, "historico"))
        s = servicos.normalizar({**_base(), "servicos": [{**_base()["servicos"][0], "hunts": [r]}]})["servicos"][0]
        self.assertEqual(s["hunts"][0]["hunt_id"], "abc")


class TestPixEExportar(unittest.TestCase):
    def test_chave_pix(self):
        c = servicos.chave_pix
        self.assertEqual(c("(65) 99999-8888", "celular"), ("+5565999998888", "celular"))
        self.assertEqual(c("65 99999-8888"), ("+5565999998888", "celular"))        # 11 números que não são CPF
        self.assertEqual(c("+55 65 99999-8888"), ("+5565999998888", "celular"))
        self.assertEqual(c("5565999998888"), ("+5565999998888", "celular"))
        self.assertEqual(c("529.982.247-25"), ("52998224725", "cpf"))             # CPF válido
        self.assertEqual(c("52998224725", "celular"), ("+5552998224725", "celular"))  # o tipo escolhido manda
        self.assertEqual(c("11.222.333/0001-81"), ("11222333000181", "cnpj"))
        self.assertEqual(c(" Zandao@Exemplo.com "), ("zandao@exemplo.com", "email"))
        self.assertEqual(c("123E4567-E12B-12D1-A456-426655440000"), ("123e4567-e12b-12d1-a456-426655440000", "aleatoria"))
        self.assertEqual(c(""), ("", ""))

    def test_perfil_guarda_o_tipo_e_o_cliente_recebe_a_chave_certa(self):
        b = _base()
        b["perfil"].update(pix="(65) 99999-8888", pix_tipo="celular")
        self.assertEqual(servicos.normalizar(b)["perfil"]["pix_tipo"], "celular")
        self.assertEqual(servicos.normalizar({**b, "perfil": {**b["perfil"], "pix_tipo": "xyz"}})["perfil"]["pix_tipo"], "")
        n = servicos.normalizar(b)
        self.assertEqual(set(n["perfil"]), {"pix", "pix_tipo", "tc_bloco", "horas_bloco", "reais_bloco"})   # sem nome/cidade
        d = servicos.dados_cliente(n, "c1")
        self.assertEqual(d["serviceiro"], {"pix": "+5565999998888"})

    def test_html_leva_o_qr_dentro_e_o_modo_pdf(self):
        cod = servicos.codigo(servicos.dados_cliente(_base(), "c1"))
        html = servicos.html_cliente(cod)
        self.assertNotIn('<script src="pix_qr.js"></script>', html)   # arquivo sozinho: nada de fora
        self.assertIn("function qrGerar", html)
        self.assertIn("function pixCopiaECola", html)
        self.assertNotIn("window.SERVICO_PDF = true", html)
        self.assertIn("window.SERVICO_PDF = true;", servicos.html_cliente(cod, pdf=True))

    def test_hunt_sozinha(self):
        reg = TestPainelDaHunt()._registro()
        d = servicos.dados_hunt(reg)
        self.assertEqual((d["tipo"], d["hunt"]["nome"], d["hunt"]["detalhe"]["pt"]), ("hunt", "norcferatu pt 4x", 4))
        self.assertEqual(servicos.ler_codigo(servicos.codigo(d))["hunt"]["detalhe"]["char"], "Zandao")
        with self.assertRaises(ValueError):
            servicos.dados_hunt({"id": "vazia"})

    def test_api_sem_metodo_repetido(self):
        # um def repetido na classe API esconde o primeiro sem erro nenhum (já aconteceu com hunt_exportar)
        import ast
        import collections
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "web_api.py"), encoding="utf-8") as f:
            arvore = ast.parse(f.read())
        api = next(c for c in arvore.body if isinstance(c, ast.ClassDef) and c.name == "API")
        nomes = collections.Counter(f.name for f in api.body if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef)))
        self.assertEqual([n for n, q in nomes.items() if q > 1], [])

    def test_pdf_pelo_edge(self):
        import exportar_pdf
        pasta = tempfile.mkdtemp()
        try:
            chamadas = []

            def edge_falso(cmd, **kw):
                chamadas.append(cmd)
                saida = next(x.split("=", 1)[1] for x in cmd if x.startswith("--print-to-pdf="))
                with open(saida, "wb") as f:
                    f.write(b"%PDF-1.7 teste")

            destino = os.path.join(pasta, "service.pdf")
            exportar_pdf.html_para_pdf("<html>oi</html>", destino, edge="msedge.exe", rodar=edge_falso)
            with open(destino, "rb") as f:
                self.assertEqual(f.read(5), b"%PDF-")
            self.assertTrue(any(x.startswith("--user-data-dir=") for x in chamadas[0]))   # não usa o perfil do usuário
            with self.assertRaises(RuntimeError):   # Edge não gerou nada
                exportar_pdf.html_para_pdf("<html></html>", destino, edge="msedge.exe", rodar=lambda cmd, **kw: None)
            with mock.patch.object(exportar_pdf, "achar_edge", return_value=None), self.assertRaises(RuntimeError):
                exportar_pdf.html_para_pdf("<html></html>", destino)
        finally:
            shutil.rmtree(pasta, ignore_errors=True)


class TestPainelDaHunt(unittest.TestCase):
    """Hunt do Histórico ligada ao serviço: o cliente recebe o painel completo (party, monstros, dano, setup)."""

    def _registro(self):
        import test_hunt
        return {"id": "h1", "nome": "norcferatu pt 4x", "personagem": "Zandao", "data_hunt": "2026-10-05 10:19",
                "entrada": {"party": test_hunt.PARTY, "solo": test_hunt.SOLO, "dano": "", "despesas": [], "excluidos": []},
                "resumo": {"minutos": 167, "xp": 43166751, "balance": 5602320},
                "monstros": [{"nome": "Gloom Maw", "kills": 894, "imagem": "https://static.tibia.com/images/library/gloommaw.gif"},
                             {"nome": "Sem Imagem", "kills": 3, "imagem": "http://inseguro/x.gif"}],
                "dano": {"elementos": [{"rotulo": "Físico", "parte": 0.6}, {"rotulo": "Morte", "parte": 0.4}],
                         "protecoes": [{"rotulo": "Físico"}, {"rotulo": "Morte"}]},
                "prey": []}

    def test_detalhe_refaz_o_painel(self):
        d = servicos.detalhe_hunt(self._registro())
        self.assertEqual(d["pt"], 4)
        self.assertEqual(d["char"], "Zandao")
        self.assertEqual({m["nome"] for m in d["membros"]}, {"Knight Alfa", "Druid Bravo", "Zandao", "Paladin Charlie"})
        self.assertTrue(next(m for m in d["membros"] if m["nome"] == "Druid Bravo")["lider"])
        self.assertEqual(d["resumo"]["balance"], 5602320)
        self.assertEqual(d["resumo"]["duracao"], "02:47h")
        self.assertIn("lucro", d["resumo"])
        self.assertEqual(d["solo"]["xp"], 43166751)
        self.assertEqual(d["kills"][0]["imagem"], "https://static.tibia.com/images/library/gloommaw.gif")
        self.assertEqual(d["kills"][1]["imagem"], "")   # só https
        self.assertEqual([e["pct"] for e in d["elementos"]], [60, 40])
        self.assertEqual(d["protecoes"], ["Físico", "Morte"])
        self.assertEqual(d["setup"], ["Sem prey"])   # prey informada como vazia; o resto não foi informado
        self.assertEqual(d["itens"][0]["nome"], "a vampire teeth")

    def test_texto_ilegivel_fica_o_resumo_salvo(self):
        r = self._registro()
        r["entrada"] = {"party": "lixo", "solo": "lixo"}
        d = servicos.detalhe_hunt(r)
        self.assertEqual(d["resumo"]["xp"], 43166751)
        self.assertEqual(d["membros"], [])

    def test_completar_salvar_e_mandar_ao_cliente(self):
        b = _base()
        b["servicos"][0]["hunts"] = [{"origem": "historico", "hunt_id": "h1", "nome": "norcferatu", "minutos": 167, "xp": 1, "balance": 1},
                                     {"origem": "historico", "hunt_id": "apagada", "nome": "velha", "minutos": 60, "xp": 1, "balance": 1}]
        registros = {"h1": self._registro()}
        servicos.completar_detalhes(b, registros.get)
        pasta = tempfile.mkdtemp()
        try:
            salvo = servicos.salvar(b, os.path.join(pasta, "s.json"))
        finally:
            shutil.rmtree(pasta, ignore_errors=True)
        hunts = salvo["servicos"][0]["hunts"]
        self.assertEqual(hunts[0]["detalhe"]["pt"], 4)
        self.assertNotIn("detalhe", hunts[1])   # sumiu do Histórico: fica só o resumo
        cliente = servicos.ler_codigo(servicos.codigo(servicos.dados_cliente(salvo, "c1")))
        h = next(s for s in cliente["servicos"] if s["data"] == "2026-12-08")["hunts"][0]
        self.assertEqual(h["detalhe"]["membros"][0]["nome"], salvo["servicos"][0]["hunts"][0]["detalhe"]["membros"][0]["nome"])
        sem = servicos.dados_cliente(salvo, "c1", hunts=False)
        self.assertTrue(all(s["hunts"] == [] for s in sem["servicos"]))

    def test_detalhe_vindo_da_tela_e_limpo(self):
        bruto = {"char": "X" * 99, "pt": 999, "resumo": {"xp": 10, "lixo": "<script>", "duracao": "01:00h"},
                 "membros": [{"nome": "A", "dano": 5, "senha": "x"}, "nao-dict"], "kills": [{"nome": "Rat", "kills": 2, "imagem": "javascript:alert(1)"}],
                 "setup": ["Sem prey", 5], "extra": {"qualquer": 1}}
        d = servicos._detalhe(bruto)
        self.assertEqual(len(d["char"]), 30)
        self.assertEqual(d["pt"], 50)
        self.assertEqual(d["resumo"], {"xp": 10, "duracao": "01:00h"})
        self.assertEqual(d["membros"], [{"nome": "A", "lider": False, "dano": 5}])
        self.assertEqual(d["kills"][0]["imagem"], "")
        self.assertEqual(d["setup"], ["Sem prey"])
        self.assertNotIn("extra", d)
        self.assertIsNone(servicos._detalhe({"lixo": 1}))


class TestPlanilha(unittest.TestCase):
    def test_csv_para_excel(self):
        texto = servicos.csv_planilha(_base())
        self.assertTrue(texto.startswith("\ufeff"))
        linhas = texto.lstrip("\ufeff").splitlines()
        self.assertEqual(len(linhas), 5)
        self.assertIn("2026-12-08;14:00;17:00;3,00;Fulano;Fulano Knight;250;50,00;feito;sim;1;9000000;120000;segredo", linhas[1])


class TestPaginaDoCliente(unittest.TestCase):
    """O Pix copia e cola e a leitura do código no HTML do cliente (JavaScript, roda no Node se ele existir)."""

    def test_pix_e_codigo_no_node(self):
        node = shutil.which("node") or (r"Y:\node.exe" if os.path.isfile(r"Y:\node.exe") else None)
        if not node:
            self.skipTest("Node não instalado")
        teste = os.path.join(AQUI, "test_servico_cliente.cjs")
        cod = servicos.codigo(servicos.dados_cliente(_base(), "c1"))
        r = subprocess.run([node, teste, cod], capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
