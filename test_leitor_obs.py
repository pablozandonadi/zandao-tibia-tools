"""Timers "Ler do OBS": leitura do número de cooldown no ícone, encaixe do clique e a contagem que segue o número.

As imagens de teste são recortes reais da Captura de jogo do OBS (knight e sorcerer, 15/12/2026):
- test_leitor_obs_icones.png: ícones 32x32 lado a lado (ver ICONES);
- test_leitor_obs_barra.png: dois pedaços da barra de magias (cinza), um embaixo do outro.
"""
import os
import threading
import time
import unittest

from PIL import Image

import audio_timers as at
import leitor_obs

AQUI = os.path.dirname(os.path.abspath(__file__))
# (qual personagem, o que o leitor deve ver). O primeiro de cada personagem é o ícone pronto.
ICONES = [
    ('knight', ('pronta', None)), ('knight', ('cd', '5.7')), ('knight', ('cd', '4.0')),
    ('knight', ('cd', '1.0')),        # número em cima da parte clara do ícone
    ('knight', ('cd', '0.2')),
    ('knight', ('nao_confere', None)),   # setinha do mouse em cima do ícone pronto
    ('sorcerer', ('pronta', None)), ('sorcerer', ('cd', '37')),
    ('sorcerer', ('cd', '11')),       # "1" é estreito: sobra espaço entre os dois
    ('sorcerer', ('cd', '10.9')),
    ('sorcerer', ('escura', None)),   # setinha do mouse tapando o "9" de "39": não vale como "3"
    ('sorcerer', ('cd', '3.5')), ('sorcerer', ('cd', '1.8')), ('sorcerer', ('cd', '27')),
]


def icones():
    tira = Image.open(os.path.join(AQUI, 'test_leitor_obs_icones.png')).convert('RGB')
    return [tira.crop((32 * i, 0, 32 * i + 32, 32)) for i in range(tira.width // 32)]


class LerIcone(unittest.TestCase):
    def test_le_cada_icone_gravado(self):
        ims = icones()
        self.assertEqual(len(ims), len(ICONES))
        pronto = {'knight': ims[0], 'sorcerer': ims[6]}
        for i, (quem, esperado) in enumerate(ICONES):
            with self.subTest(i=i, esperado=esperado):
                self.assertEqual(leitor_obs.ler(ims[i], pronto[quem]), esperado)

    def test_icone_pronto_nao_tem_numero(self):
        ims = icones()
        self.assertIsNone(leitor_obs.ler_numero(ims[0]))
        self.assertIsNone(leitor_obs.ler_numero(ims[6]))

    def test_todos_os_digitos_tem_desenho(self):
        self.assertEqual(set(leitor_obs.GLIFOS), set('0123456789.'))
        for c, desenho in leitor_obs.GLIFOS.items():
            self.assertEqual(len(desenho), 8, c)


class EncaixarClique(unittest.TestCase):
    def test_qualquer_ponto_do_icone_acha_o_mesmo_quadrado(self):
        barra = Image.open(os.path.join(AQUI, 'test_leitor_obs_barra.png'))
        for (x0, y0) in ((72, 48), (70, 138)):
            for dx, dy in ((0, 0), (31, 31), (16, 16), (2, 25)):
                with self.subTest(icone=(x0, y0), clique=(dx, dy)):
                    self.assertEqual(leitor_obs.encaixar(barra, x0 + dx, y0 + dy), (x0, y0, x0 + 32, y0 + 32))


class MirrorNaFoto(unittest.TestCase):
    # Mirror "UE" do usuário: copia o ícone da barra (660, 1212) e mostra 1,5x maior em cima do personagem
    UE = {'nome': 'UE', 'origem': {'x': 660, 'y': 1212, 'w': 32, 'h': 32}, 'destino': {'x': 1025, 'y': 269},
          'escala': 1.5, 'visivel': True, 'contexto': {'w': 2560, 'h': 1369, 'dpi': 96}}

    def test_clique_no_mirror_vai_para_o_icone_original(self):
        m, = leitor_obs.mirrors_na_foto([self.UE], 2560, 1369)
        self.assertEqual((m['x0'], m['y0'], m['x1'], m['y1']), (1025, 269, 1073, 317))
        self.assertEqual((m['cx'], m['cy']), (676, 1228))
        # o recorte do Mirror começa 6 px acima do ícone; o encaixe acha o ícone certo a partir do centro dele
        barra = Image.open(os.path.join(AQUI, 'test_leitor_obs_barra.png'))   # pedaço da barra a partir de (590, 1080)
        self.assertEqual(leitor_obs.encaixar(barra, m['cx'] - 590, m['cy'] - 1080), (70, 138, 102, 170))

    def test_mirror_escondido_ou_quebrado_fica_de_fora(self):
        escondido = {**self.UE, 'visivel': False}
        self.assertEqual(leitor_obs.mirrors_na_foto([escondido, {'nome': 'x'}, None], 2560, 1369), [])

    def test_foto_de_outro_tamanho(self):
        m, = leitor_obs.mirrors_na_foto([self.UE], 1280, 684.5)
        self.assertEqual((m['x0'], m['cx'], m['cy']), (512, 338, 614))


class SoAdmin(unittest.TestCase):
    """A API não tira foto do OBS nem marca ícone sem o código de administrador."""
    def setUp(self):
        import web_api
        self.web_api = web_api
        self.api = web_api.API.__new__(web_api.API)
        self.antes = web_api._recurso_dono

    def tearDown(self):
        self.web_api._recurso_dono = self.antes

    def test_sem_admin_recusa(self):
        self.web_api._recurso_dono = lambda nome: False
        self.assertFalse(self.web_api._obs_liberado())
        self.assertEqual(self.api.audio_obs_foto(), {"ok": False, "erro": "Ler do OBS é só para o administrador."})
        self.assertFalse(self.api.audio_obs_marcar(10, 10)["ok"])

    def test_com_admin_libera(self):
        self.web_api._recurso_dono = lambda nome: nome == 'admin_ia'
        self.assertTrue(self.web_api._obs_liberado())
        self.assertEqual(self.api.audio_obs_marcar(10, 10)["erro"], "Pegue a imagem do OBS de novo.")


class ItemNoSlot(unittest.TestCase):
    """Cargas e tempo embaixo do colar/anel, lidos de fotos do OBS (slot de 32 px)."""
    # tira com um slot de cada valor (16 do colar de cargas, 2 do anel de tempo, o colar "50", o anel vazio,
    # o colar de 5 cargas (com 4) e o slot do colar vazio logo depois que ele acabou)
    ROTULOS = ['348', '339', '326', '321', '311', '310', '300', '298', '285', '277', '271', '265', '257', '244', '232',
               '219', '56m', '51m', '50', None, '4', None]

    def slots(self):
        tira = Image.open(os.path.join(AQUI, 'test_leitor_obs_slots.png'))
        return [tira.crop((32 * i, 0, 32 * i + 32, 32)) for i in range(tira.width // 32)]

    def test_le_cargas_e_minutos(self):
        self.assertEqual([leitor_obs.ler_contagem(s) for s in self.slots()], self.ROTULOS)

    def test_slot_vazio_nao_tem_numero(self):
        self.assertFalse(leitor_obs.tem_texto_slot(self.slots()[19]))
        self.assertFalse(leitor_obs.tem_texto_slot(self.slots()[-1]))

    def test_situacao_do_slot(self):
        s = self.slots()
        colar, anel_vazio = s[0], s[19]
        self.assertEqual(leitor_obs.ler_slot(colar, colar), ('conta', '348'))
        self.assertEqual(leitor_obs.ler_slot(anel_vazio, colar), ('vazio', None))   # o item sumiu
        sem_numero = colar.copy()
        sem_numero.paste((40, 40, 40), (0, 23, 32, 32))   # algo tapando o número, mas o colar continua lá
        self.assertEqual(leitor_obs.ler_slot(sem_numero, colar), ('nao_confere', None))

    def test_slot_do_colar_vazio_e_anel_animado(self):
        s = self.slots()
        colar5, vazio = s[-2], s[-1]
        # o slot vazio tem só o fundo e a silhueta apagada: é "vazio" logo na primeira foto
        self.assertEqual(leitor_obs.ler_slot(vazio, colar5), ('vazio', None))
        self.assertEqual(leitor_obs.ler_slot(vazio, s[0]), ('vazio', None))
        # o anel brilha (animado): sem o número, outro quadro do mesmo anel continua sendo o anel
        anel_a, anel_b = s[16].copy(), s[17]
        anel_a.paste((40, 40, 40), (0, 23, 32, 32))
        self.assertEqual(leitor_obs.ler_slot(anel_a, anel_b), ('nao_confere', None))

    def test_encaixa_o_slot_pelo_numero(self):
        # esquerda: colar de cargas (357) e anel de tempo (57m); depois: colar "50" e anel vazio, caveira (5), Garlic Necklace (127)
        equip = Image.open(os.path.join(AQUI, 'test_leitor_obs_equip.png'))
        self.assertEqual(leitor_obs.encaixar_slot(equip, 29, 29), (13, 13, 45, 45))
        self.assertEqual(leitor_obs.encaixar_slot(equip, 22, 35), (13, 13, 45, 45))      # clique fora do meio
        self.assertEqual(leitor_obs.encaixar_slot(equip, 29, 101), (13, 85, 45, 117))
        self.assertEqual(leitor_obs.ler_contagem(equip.crop((13, 85, 45, 117))), '57m')
        self.assertEqual(leitor_obs.encaixar_slot(equip, 89, 29), (73, 13, 105, 45))
        self.assertIsNone(leitor_obs.encaixar_slot(equip, 89, 101))                       # slot vazio
        # colar de caveira: a caveira branca fica colada no número "5" (logo acima e à esquerda dele)
        self.assertEqual(leitor_obs.encaixar_slot(equip, 149, 29), (133, 13, 165, 45))
        self.assertEqual(leitor_obs.ler_contagem(equip.crop((133, 13, 165, 45))), '5')
        # Garlic Necklace: o pingente branco fica entre o "1" e o "2" e encosta em cima do número
        self.assertEqual(leitor_obs.encaixar_slot(equip, 209, 29), (193, 13, 225, 45))
        self.assertEqual(leitor_obs.ler_contagem(equip.crop((193, 13, 225, 45))), '127')

    def test_pedra_clara_colada_no_numero(self):
        # um colar com uma pedra clara logo à esquerda do número (só o contorno preto separa os dois)
        equip = Image.open(os.path.join(AQUI, 'test_leitor_obs_equip.png')).convert('RGB')
        claro = leitor_obs._linhas_slot(equip.crop((73, 13, 105, 45)))
        _, _, pecas = leitor_obs._ler_linha_slot(claro, leitor_obs.SLOT_TOPO)
        inicio = pecas[0][1]
        for yy in range(12, 31):                             # vai até a metade direita do slot, acima do número
            for xx in range(inicio - 5, inicio):             # a coluna "inicio" é o contorno do primeiro dígito
                equip.putpixel((73 + xx, 13 + yy), (205, 200, 212))
        self.assertEqual(leitor_obs.encaixar_slot(equip, 89, 29), (73, 13, 105, 45))
        self.assertEqual(leitor_obs.ler_contagem(equip.crop((73, 13, 105, 45))), '50')


class EstadoDoSlot(unittest.TestCase):
    def estado(self, abaixo=20):
        t = at.normalizar({'id': 'c', 'nome': 'Colar', 'gatilho': 'slot', 'alerta': True, 'barra': True,
                           'antes': 5, 'obs': {'caixa': [0, 0, 32, 32], 'icone': 'x', 'abaixo': abaixo}})
        self.assertEqual(t['gatilho'], 'slot')
        return at.EstadoSlot(t)

    def test_avisa_ao_chegar_no_limite_uma_vez(self):
        e = self.estado(abaixo=20)
        self.assertTrue(e.leitura(0, 'conta', '25'))     # o item apareceu
        self.assertFalse(e.tick(0))
        e.leitura(1, 'conta', '20')
        self.assertTrue(e.tick(1))                       # toca o aviso de "acabando"
        self.assertEqual(at.texto_alerta(e.cfg), 'Colar: 20 cargas')
        e.leitura(2, 'conta', '19')
        self.assertFalse(e.tick(2))                      # só uma vez por item
        self.assertEqual(e.conta, '19')

    def test_minutos(self):
        e = self.estado(abaixo=5)
        e.leitura(0, 'conta', '6m')
        e.leitura(60, 'conta', '5m')
        self.assertTrue(e.tick(60))
        self.assertEqual(at.texto_alerta(e.cfg), 'Colar: 5 min')

    def test_acaba_quando_o_item_some(self):
        e = self.estado(abaixo=0)
        e.leitura(0, 'conta', '3')
        e.leitura(1, 'vazio')
        self.assertFalse(e.rodando)                      # uma foto só não basta
        e.leitura(2, 'vazio')
        self.assertTrue(e.tick(2.01))                    # toca o som de "acabou"
        self.assertEqual(at.texto_alerta(e.cfg, finalizado=True), 'Colar acabou!')
        self.assertFalse(e.rodando)
        e.leitura(3, 'vazio')
        self.assertFalse(e.tick(3))                      # não repete com o slot ainda vazio
        self.assertTrue(e.leitura(60, 'conta', '50'))    # colar novo: tira o aviso da tela e volta a vigiar

    def test_cursor_tapando_o_numero_nao_acaba(self):
        e = self.estado(abaixo=0)
        e.leitura(0, 'conta', '300')
        for i in range(5):
            e.leitura(1 + i, 'nao_confere')
        self.assertFalse(e.tick(6))
        e.leitura(7, 'conta', '299')
        for i in range(6):
            e.leitura(8 + i, 'nao_confere')              # sem número por 6 fotos seguidas: descarregou
        self.assertTrue(e.tick(14))

    def test_ultima_carga_acaba_na_primeira_foto_vazia(self):
        e = self.estado(abaixo=0)
        e.leitura(0, 'conta', '3')
        self.assertFalse(e.no_fim)
        e.leitura(1, 'conta', '1')
        self.assertTrue(e.no_fim)                        # o motor passa a ler sem pausa
        e.leitura(1.2, 'vazio')
        self.assertTrue(e.tick(1.21))                    # uma foto vazia já basta
        self.assertFalse(e.no_fim)
        e.leitura(5, 'conta', '2m')
        self.assertFalse(e.no_fim)
        e.leitura(65, 'conta', '1m')
        self.assertTrue(e.no_fim)

    def test_zero_conta_como_acabou_e_sem_obs_nao(self):
        e = self.estado(abaixo=0)
        e.leitura(0, 'conta', '2')
        for i in range(4):
            e.leitura(1 + i, 'sem_obs')
        self.assertFalse(e.tick(5))
        e.leitura(6, 'conta', '0')
        e.leitura(7, 'conta', '0')
        self.assertTrue(e.tick(7))

    def test_sem_barra_e_sem_avisar_antes(self):
        e = self.estado()
        self.assertEqual((e.cfg['barra'], e.cfg['antes']), (False, 0))


def timer_obs(**extra):
    return at.normalizar({'id': 'ue', 'nome': 'UE', 'gatilho': 'obs',
                          'obs': {'caixa': [660, 1218, 692, 1250], 'icone': 'iVBOR', 'minimo': 3}, **extra})


class ContagemPeloNumero(unittest.TestCase):
    def test_normalizar_guarda_gatilho_e_icone(self):
        t = timer_obs()
        self.assertEqual(t['gatilho'], 'obs')
        self.assertEqual(t['obs'], {'caixa': [660, 1218, 692, 1250], 'icone': 'iVBOR', 'minimo': 3.0, 'abaixo': 0})
        antigo = at.normalizar({'nome': 'Poção'})   # timers de antes continuam de tecla
        self.assertEqual(antigo['gatilho'], 'tecla')
        self.assertEqual(antigo['obs'], {'caixa': [], 'icone': '', 'minimo': 3.0, 'abaixo': 0})
        torto = at.normalizar({'gatilho': 'obs', 'obs': {'caixa': [0, 0, 32, 20], 'icone': 'x', 'minimo': 0}})
        self.assertEqual(torto['obs'], {'caixa': [], 'icone': '', 'minimo': 1.0, 'abaixo': 0})

    def test_volta_comeca_no_numero_e_ignora_cooldown_de_grupo(self):
        e = at.EstadoObs(timer_obs())
        self.assertFalse(e.leitura(0.0, 'cd', '1.8'))   # beam: 2 s de grupo no ícone da UE não é volta
        self.assertFalse(e.rodando)
        self.assertTrue(e.leitura(1.0, 'cd', '39'))     # soltou a UE: o fim está entre 40 e 41
        self.assertAlmostEqual(e.restante(1.0), 39.5)
        self.assertFalse(e.leitura(1.25, 'cd', '39'))   # ainda 39 aos 1.25: o fim está entre 40.25 e 41
        self.assertTrue(40.25 < e.fim < 41.0)

    def test_cada_foto_estreita_a_faixa_do_fim(self):
        e = at.EstadoObs(timer_obs())
        e.leitura(0.0, 'cd', '5.7')                     # fim entre 5.7 e 5.8
        e.leitura(0.27, 'cd', '5.4')                    # fim entre 5.67 e 5.77
        e.leitura(0.52, 'cd', '5.2')                    # fim entre 5.72 e 5.82
        self.assertAlmostEqual(e.fim, (5.72 + 5.77) / 2, delta=0.05)

    def test_beam_cortando_o_cooldown_acompanha_o_numero(self):
        e = at.EstadoObs(timer_obs())
        e.leitura(0.0, 'cd', '39')
        e.leitura(10.0, 'cd', '27')                     # caiu 2 s a mais que o relógio: segue o número
        self.assertAlmostEqual(e.restante(10.0), 27.5)
        e.leitura(11.0, 'cd', '20')                     # queda grande: espera a próxima foto confirmar
        self.assertAlmostEqual(e.restante(11.0), 26.5)
        e.leitura(11.25, 'cd', '20')
        self.assertAlmostEqual(e.restante(11.25), 20.5)

    def test_cooldown_de_grupo_no_fim_nao_atrasa_o_aviso(self):
        # gravado numa caça: a UE descia, a beam deu 2 s de grupo e o ícone passou a mostrar 1.8 em vez de 0.6
        e = at.EstadoObs(timer_obs())
        e.leitura(0.0, 'cd', '5.0')
        for i in range(1, 18):                          # 4.75, 4.5, ..., 0.75
            e.leitura(i * 0.25, 'cd', f'{5.0 - i * 0.25:.1f}')
        fim = e.fim
        e.leitura(4.5, 'cd', '1.8')                     # o número subiu e é pequeno: é o de grupo
        e.leitura(4.75, 'cd', '1.5')
        self.assertAlmostEqual(e.fim, fim)
        self.assertAlmostEqual(fim, 5.05, delta=0.06)
        e.tick(fim)
        self.assertFalse(e.rodando)

    def test_acaba_com_aviso_e_texto_de_magia(self):
        e = at.EstadoObs(timer_obs(antes=3))
        e.leitura(0.0, 'cd', '5.7')
        self.assertFalse(e.tick(2.0))
        self.assertTrue(e.tick(2.8))                    # 3 s antes do fim
        self.assertEqual(at.texto_alerta(e.cfg), 'UE pronta em 3s')
        self.assertFalse(e.tick(5.8))
        self.assertFalse(e.rodando)
        self.assertEqual(at.texto_alerta(e.cfg, finalizado=True), 'UE pronta!')

    def test_icone_pronto_duas_vezes_encerra_antes(self):
        e = at.EstadoObs(timer_obs())
        e.leitura(0.0, 'cd', '39')
        e.leitura(5.0, 'pronta')
        self.assertTrue(e.rodando)                      # uma foto só pode ser engano
        e.leitura(5.25, 'pronta')
        e.tick(5.25)
        self.assertFalse(e.rodando)

    def test_icone_limpo_perto_do_fim_encerra_na_hora(self):
        e = at.EstadoObs(timer_obs())
        e.leitura(0.0, 'cd', '1.2')
        e.leitura(0.9, 'pronta')                        # faltava 0.35 s: uma foto limpa basta
        e.tick(0.9)
        self.assertFalse(e.rodando)

    def test_soltar_de_novo_recomeca(self):
        e = at.EstadoObs(timer_obs())
        e.leitura(0.0, 'cd', '5.7')
        self.assertTrue(e.leitura(1.0, 'cd', '39'))
        self.assertAlmostEqual(e.cfg['duracao'], 39.5)

    def test_tecla_nao_mexe_no_timer_do_obs(self):
        e = at.EstadoObs(timer_obs())
        e.apertou(0.0)
        self.assertFalse(e.rodando)


class MotorComObs(unittest.TestCase):
    def motor(self, timers, ligado=True):
        m = at.Motor.__new__(at.Motor)
        m._trava = threading.Lock()
        m.cfg = {**at.PADRAO, 'ligado': ligado, 'timers': timers}
        m.personagem = 'Zandao'
        m.estados, m._piscou, m._previas, m._avisos = {}, {}, [], {}
        m._alerta_fixo = m._pisca_dono = None
        m._sincronizar()
        return m

    def test_so_le_timers_do_obs_ativos_com_icone(self):
        png = leitor_obs.png_b64(icones()[6])
        ue = timer_obs(personagem='Zandao')
        ue['obs']['icone'] = png
        sem_icone = timer_obs(id='x', personagem='Zandao')
        sem_icone['obs']['icone'] = ''
        tecla = at.normalizar({'id': 'p', 'nome': 'Poção', 'personagem': 'Zandao'})
        m = self.motor([ue, sem_icone, tecla])
        self.assertIsInstance(m.estados['ue'], at.EstadoObs)
        self.assertNotIsInstance(m.estados['p'], at.EstadoObs)
        self.assertEqual(list(m._icones_obs()), ['ue'])
        self.assertEqual(self.motor([ue], ligado=False)._icones_obs(), {})

    def test_slot_vai_para_o_leitor_como_slot(self):
        colar = at.normalizar({'id': 'c', 'nome': 'Colar', 'gatilho': 'slot', 'personagem': 'Zandao',
                               'obs': {'caixa': [0, 0, 32, 32], 'icone': leitor_obs.png_b64(icones()[6])}})
        m = self.motor([colar])
        self.assertIsInstance(m.estados['c'], at.EstadoSlot)
        self.assertEqual(m._icones_obs()['c'][2], 'slot')
        self.assertEqual(m._ritmo_obs(), m.RITMO_PARADO)
        m.estados['c'].leitura(0, 'conta', '2')
        self.assertEqual(m._ritmo_obs(), 0.0)          # última carga: uma foto atrás da outra

    def test_sem_admin_nao_olha_o_obs(self):
        ue = timer_obs(personagem='Zandao')
        ue['obs']['icone'] = leitor_obs.png_b64(icones()[6])
        m = self.motor([ue])
        m._obs_liberado = lambda: False
        self.assertEqual(m._icones_obs(), {})
        m._obs_liberado = lambda: True
        self.assertEqual(list(m._icones_obs()), ['ue'])

    def test_le_mais_rapido_perto_do_fim(self):
        m = self.motor([timer_obs(personagem='Zandao', antes=3)])
        self.assertEqual(m._ritmo_obs(), m.RITMO_PARADO)    # esperando a magia ser solta
        e = m.estados['ue']
        agora = time.monotonic()
        e.leitura(agora, 'cd', '30')
        self.assertEqual(m._ritmo_obs(), m.RITMO_LONGE)     # falta muito: 1 foto por segundo
        e.fim = time.monotonic() + 7.5                      # aviso (3 s antes) daqui a 4.5 s
        self.assertEqual(m._ritmo_obs(), 0.25)
        e.fim = time.monotonic() + 5                        # aviso daqui a 2 s: uma foto atrás da outra
        self.assertEqual(m._ritmo_obs(), 0.0)
        e.tocou = True                                      # aviso já tocou; o fim é daqui a 5 s
        self.assertEqual(m._ritmo_obs(), 0.25)

    def test_barra_cai_junto_com_a_beam(self):
        # a UE de tecla (40 s fixos, barra no topo) trocada para "Ler do OBS" mantém a barra, que segue o número
        ue = timer_obs(personagem='Zandao', barra=True, duracao=40)
        m = self.motor([ue])
        e = m.estados['ue']
        self.assertTrue(e.cfg['barra'])
        e.leitura(0.0, 'cd', '39')
        self.assertAlmostEqual(e.restante(0.0) / e.cfg['duracao'], 1.0)   # cheia quando solta
        e.leitura(10.0, 'cd', '25')                                       # beam cortou 4 s
        self.assertAlmostEqual(e.restante(10.0) / e.cfg['duracao'], 25.5 / 39.5, places=2)

    def test_salvar_de_novo_nao_perde_a_volta(self):
        m = self.motor([timer_obs(personagem='Zandao')])
        m.estados['ue'].leitura(0.0, 'cd', '39')
        m.cfg['timers'] = [timer_obs(personagem='Zandao', volume=50)]
        m._sincronizar()
        self.assertTrue(m.estados['ue'].rodando)
        self.assertEqual(m.estados['ue'].cfg['volume'], 50)


if __name__ == '__main__':
    unittest.main()
