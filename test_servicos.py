"""Serviceiro (servicos.py): normalização, preço proporcional, arquivo, código do cliente, HTML e planilha."""
import json
import os
import shutil
import subprocess
import tempfile
import unittest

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

    def test_hunt_do_historico(self):
        h = {"id": "abc", "nome": "Roshamuul", "personagem": "Fulano Knight", "data_hunt": "2026-12-08 14:00",
             "resumo": {"minutos": 181, "xp": 8000000, "balance": -5000}}
        r = servicos.hunt_do_historico(h)
        self.assertEqual((r["hunt_id"], r["minutos"], r["xp"], r["balance"], r["origem"]), ("abc", 181, 8000000, -5000, "historico"))
        s = servicos.normalizar({**_base(), "servicos": [{**_base()["servicos"][0], "hunts": [r]}]})["servicos"][0]
        self.assertEqual(s["hunts"][0]["hunt_id"], "abc")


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
