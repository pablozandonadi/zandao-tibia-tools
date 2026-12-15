"""Timers "Ler do OBS": leitura do número de cooldown no ícone, encaixe do clique e a contagem que segue o número.

As imagens de teste são recortes reais da Captura de jogo do OBS (knight e sorcerer, 15/12/2026):
- test_leitor_obs_icones.png: ícones 32x32 lado a lado (ver ICONES);
- test_leitor_obs_barra.png: dois pedaços da barra de magias (cinza), um embaixo do outro.
"""
import os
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


def timer_obs(**extra):
    return at.normalizar({'id': 'ue', 'nome': 'UE', 'gatilho': 'obs',
                          'obs': {'caixa': [660, 1218, 692, 1250], 'icone': 'iVBOR', 'minimo': 3}, **extra})


class ContagemPeloNumero(unittest.TestCase):
    def test_normalizar_guarda_gatilho_e_icone(self):
        t = timer_obs()
        self.assertEqual(t['gatilho'], 'obs')
        self.assertEqual(t['obs'], {'caixa': [660, 1218, 692, 1250], 'icone': 'iVBOR', 'minimo': 3.0})
        antigo = at.normalizar({'nome': 'Poção'})   # timers de antes continuam de tecla
        self.assertEqual(antigo['gatilho'], 'tecla')
        self.assertEqual(antigo['obs'], {'caixa': [], 'icone': '', 'minimo': 3.0})
        torto = at.normalizar({'gatilho': 'obs', 'obs': {'caixa': [0, 0, 32, 20], 'icone': 'x', 'minimo': 0}})
        self.assertEqual(torto['obs'], {'caixa': [], 'icone': '', 'minimo': 1.0})

    def test_volta_comeca_no_numero_e_ignora_cooldown_de_grupo(self):
        e = at.EstadoObs(timer_obs())
        self.assertFalse(e.leitura(0.0, 'cd', '1.8'))   # beam: 2 s de grupo no ícone da UE não é volta
        self.assertFalse(e.rodando)
        self.assertTrue(e.leitura(1.0, 'cd', '39'))     # soltou a UE
        self.assertAlmostEqual(e.restante(1.0), 39.5)
        self.assertFalse(e.leitura(1.25, 'cd', '39'))   # mesmo número: não mexe no fim (barra não pula)
        self.assertAlmostEqual(e.fim, 40.5)

    def test_beam_cortando_o_cooldown_acompanha_o_numero(self):
        e = at.EstadoObs(timer_obs())
        e.leitura(0.0, 'cd', '39')
        e.leitura(10.0, 'cd', '27')                     # caiu 2 s a mais que o relógio: segue o número
        self.assertAlmostEqual(e.restante(10.0), 28.0)
        e.leitura(11.0, 'cd', '20')                     # queda grande: espera a próxima foto confirmar
        self.assertAlmostEqual(e.restante(11.0), 27.0)
        e.leitura(11.25, 'cd', '20')
        self.assertAlmostEqual(e.restante(11.25), 21.0)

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

    def test_salvar_de_novo_nao_perde_a_volta(self):
        m = self.motor([timer_obs(personagem='Zandao')])
        m.estados['ue'].leitura(0.0, 'cd', '39')
        m.cfg['timers'] = [timer_obs(personagem='Zandao', volume=50)]
        m._sincronizar()
        self.assertTrue(m.estados['ue'].rodando)
        self.assertEqual(m.estados['ue'].cfg['volume'], 50)


if __name__ == '__main__':
    unittest.main()
