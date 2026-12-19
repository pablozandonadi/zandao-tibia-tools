"""Layout com menu em cima (dez/2026): nada do app antigo pode sumir.
test_layout_inventario.json é a lista de tudo o que existia no index.html da v1.0.66 (campos, botões, páginas e módulos)."""
import json
import os
import re
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(AQUI, "web")
# o cartão do café virou a página "Apoiar o projeto": o botão que abria e o que fechava a janelinha não existem mais
VIROU_PAGINA = {"apoio-dialog", "apoio-fechar", "cafe-apoio"}


def _ler(*partes):
    with open(os.path.join(AQUI, *partes), encoding="utf-8") as f:
        return f.read()


class LayoutInventario(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.antes = json.loads(_ler("test_layout_inventario.json"))
        cls.pagina = _ler("web", "index.html")
        corpo = cls.pagina[cls.pagina.index("<body>"):]
        cls.html = re.sub(r"<script\b[^>]*>.*?</script>", "", corpo, flags=re.S)
        cls.itens = [dict(re.findall(r'([\w-]+)="([^"]*)"', t)) for t in re.findall(r'<div class="nav-item[^>]*>', cls.html)]
        cls.rotas = {(i["data-pagina"], i.get("data-secao", "")) for i in cls.itens}

    def test_todo_campo_e_botao_continua_uma_vez_so(self):
        ids = re.findall(r'\bid="([^"$]+)"', self.html)
        sumiram = [i for i in self.antes["ids"] if i not in ids and i not in VIROU_PAGINA]
        self.assertEqual(sumiram, [])
        self.assertEqual(sorted({i for i in ids if ids.count(i) > 1}), [])

    def test_toda_pagina_tem_lugar_no_menu(self):
        paginas = set(re.findall(r'<section class="page[^"]*" id="page-([\w-]+)"', self.html))
        self.assertLessEqual(set(self.antes["data-pagina"]), paginas)
        self.assertEqual(paginas - {p for p, _ in self.rotas}, set())
        self.assertEqual({p for p, _ in self.rotas} - paginas, set())

    def test_todo_modulo_do_assistente_tem_lugar_no_menu(self):
        for modulo in self.antes["data-assistente-tab"]:
            self.assertIn(("voz", modulo), self.rotas)
            self.assertIn(f'data-assistente-tab="{modulo}"', self.html)

    def test_todo_cartao_das_configuracoes_abre_por_algum_menu(self):
        ini = self.html.index('id="page-config"')
        config = self.html[ini:self.html.index("</section>", ini)]
        blocos = set(re.findall(r'<(?:div|details) class="card[^>]*data-secao="([\w-]+)"', config))
        self.assertEqual(len(re.findall(r'^      <(?:div|details) class="card|^        <(?:div|details) class="card', config, flags=re.M)),
                         len(re.findall(r'<(?:div|details) class="card[^>]*data-secao=', config)), "cartão sem data-secao não apareceria")
        self.assertEqual(blocos, {s for p, s in self.rotas if p == "config"})

    def test_abas_da_roda_e_do_admin(self):
        for nome in ("data-wod-aba", "data-admin-aba"):
            for aba in self.antes[nome]:
                self.assertIn(f'{nome}="{aba}"', self.html)
        roda = self.html[self.html.index('id="page-wod"'):self.html.index('id="page-config"')]
        self.assertIn('id="cfg-rodas"', roda)

    def test_grupos_do_menu_de_cima(self):
        topo = re.findall(r'data-menu="([\w-]+)"', self.html)
        grupos = re.findall(r'data-grupo="([\w-]+)"', self.html)
        self.assertEqual(sorted(topo), sorted(grupos))

    def test_icones_e_arquivos_vao_no_instalador(self):
        pacote = set(json.loads(_ler("packaging-resources.json"))["files"])
        usados = re.findall(r'<img class="nav-icon" src="([^"]+)"', self.html)
        self.assertEqual(len(usados), len(self.itens))
        for arquivo in usados + ["layout.css", "layout.js", "novidades.js"]:
            self.assertTrue(os.path.isfile(os.path.join(WEB, *arquivo.split("/"))), arquivo)
            self.assertIn("web/" + arquivo, pacote)

    def test_novidades_da_mais_nova_para_a_mais_antiga(self):
        linhas = re.findall(r"\{ versao: '(\d+\.\d+\.\d+)', data: '\d{2}/\d{2}/\d{4}', texto: '([^']+)' \}", _ler("web", "novidades.js"))
        self.assertEqual(len(linhas), _ler("web", "novidades.js").count("{ versao:"))
        versoes = [tuple(map(int, v.split("."))) for v, _ in linhas]
        self.assertEqual(versoes, sorted(set(versoes), reverse=True))
        self.assertLessEqual(max(len(t) for _, t in linhas), 220, "comentário curto")

    def test_cada_item_diz_onde_ficava(self):
        for item in self.itens:
            self.assertTrue(item.get("data-antes"), item)


if __name__ == "__main__":
    unittest.main()
