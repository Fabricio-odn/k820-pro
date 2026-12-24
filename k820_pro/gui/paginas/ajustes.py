"""Página Ajustes: tempo até dormir, tempo de resposta, versão do teclado e relógio."""
import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gtk  # noqa: E402

from ... import servico as S  # noqa: E402
from ...i18n import t  # noqa: E402
from ..componentes import cabecalho_pagina, cartao, grade_de_opcoes, secao, segmentado  # noqa: E402
from ..versoes import VERSOES  # noqa: E402

SONO = [("nunca", "Nunca"), ("1", "1 minuto"), ("5", "5 minutos"), ("30", "30 minutos")]

# (nível, filtro no cabo em ms, o que muda no uso). Os ms vêm da análise do software oficial
# feita por terceiros (docs/protocolo.md); não foram medidos aqui e não há valores para o dongle.
NIVEIS = [
    (1, "2-3", "O toque sai mais cedo. Bom para jogo, mas é o que mais deixa passar letra repetida."),
    (2, "5-6", "Padrão de fábrica."),
    (3, "8-9", "O primeiro a tentar quando uma tecla escreve duas vezes."),
    (4, "13-14", "Para repetição que continua no nível 3."),
    (5, "17-18", "O filtro mais forte, para tecla com o contato gasto. O atraso pode ser notado em jogo."),
]
CONEXOES = [
    ("Cabo USB", "Vale o filtro da tabela. É a ligação que menos soma atraso por conta própria."),
    ("Dongle 2.4 GHz", "Tem os mesmos cinco níveis e dá para trocar por aqui. O rádio soma um atraso próprio, que o nível não muda. Os valores em ms da tabela são os do cabo; não encontramos os do dongle."),
    ("Bluetooth", "Não dá para trocar o nível por Bluetooth: grave antes pelo cabo ou pelo dongle. Não confirmamos se o teclado usa o nível gravado nesse modo. É a ligação com mais atraso das três."),
]


class PaginaAjustes(Gtk.Box):
    def __init__(self, janela):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=24)
        self.janela = janela
        self._carregando = True
        self.append(cabecalho_pagina(t("Ajustes"), t("Ficam gravados no teclado e valem também sem fio.")))

        self.sono = segmentado([(k, t(r)) for k, r in SONO], lambda k: self._ajuste(sono=k))
        self.append(secao(t("Tempo até dormir"), self.sono))
        self.resposta = segmentado([(str(n), str(n)) for n in range(1, 6)],
                                   lambda k: self._ajuste(resposta=int(k)))
        bloco = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        bloco.append(self.resposta)
        bloco.append(self._tabela_niveis())
        bloco.append(self._por_conexao())
        self.append(secao(t("Tempo de resposta das teclas"), bloco,
                          t("Ao ser apertado, o contato da tecla treme por alguns milésimos de segundo. O teclado espera esse tempo para não escrever a letra duas vezes: esperar menos responde antes, esperar mais filtra melhor.")))

        grade, self.botoes_versao = grade_de_opcoes([(k, t(v.nome)) for k, v in VERSOES.items()],
                                                    self._versao, colunas=3)
        self.append(secao(t("Versão do teclado"), grade, t("Só muda o desenho do teclado no programa.")))

        linha = Gtk.Box(spacing=12)
        texto = Gtk.Label(label=t("Acertar com a hora do computador"), xalign=0, hexpand=True, wrap=True)
        botao = Gtk.Button(label=t("Acertar agora"))
        botao.connect("clicked", lambda *_: janela.executar(S.acertar_relogio, t("Relógio acertado")))
        linha.append(texto)
        linha.append(botao)
        self.append(secao(t("Relógio da tela"), cartao(linha)))
        self.mostrar()
        self._carregando = False

    def _tabela_niveis(self):
        caixa = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        self.linhas_nivel = {}
        for nivel, ms, uso in NIVEIS:
            linha = Gtk.Box(spacing=16)
            linha.add_css_class("linha-nivel")
            nome = Gtk.Label(label=t("Nível {n}", n=nivel), xalign=0, valign=Gtk.Align.START)
            nome.set_size_request(64, -1)
            filtro = Gtk.Label(label=t("{ms} ms no cabo", ms=ms), xalign=0, valign=Gtk.Align.START)
            filtro.set_size_request(130, -1)
            texto = Gtk.Label(label=t(uso), xalign=0, hexpand=True, wrap=True)
            texto.add_css_class("secundario")
            for w in (nome, filtro, texto):
                linha.append(w)
            caixa.append(linha)
            self.linhas_nivel[nivel] = linha
        cart = cartao(caixa)
        for lado in ("top", "bottom", "start", "end"):
            getattr(caixa, f"set_margin_{lado}")(6)
        return cart

    def _por_conexao(self):
        caixa = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        for nome, explicacao in CONEXOES:
            item = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            item.append(Gtk.Label(label=t(nome), xalign=0))
            texto = Gtk.Label(label=t(explicacao), xalign=0, wrap=True)
            texto.add_css_class("secundario")
            item.append(texto)
            caixa.append(item)
        return cartao(caixa)

    def _marcar_nivel(self, nivel):
        for n, linha in self.linhas_nivel.items():
            (linha.add_css_class if n == nivel else linha.remove_css_class)("em-uso")

    def mostrar(self):
        self._carregando = True
        aj = self.janela.estado.ajustes
        self.sono.set_active_name(aj.sono)
        self.resposta.set_active_name(str(aj.resposta))
        self._marcar_nivel(aj.resposta)
        self.botoes_versao[self.janela.prefs.versao].set_active(True)
        self._carregando = False

    def teclados(self):
        return []

    def definir_empilhado(self, _empilhado):
        pass

    def definir_estreito(self, estreito):
        """Janela de celular: o que fica lado a lado passa a ficar um embaixo do outro."""
        direcao = Gtk.Orientation.VERTICAL if estreito else Gtk.Orientation.HORIZONTAL
        self.sono.set_orientation(direcao)
        for linha in self.linhas_nivel.values():
            linha.set_orientation(direcao)
            linha.set_spacing(2 if estreito else 16)

    def ao_sair(self):
        pass

    def escolher_versao(self, chave):
        self.botoes_versao[chave].set_active(True)

    def _versao(self, chave):
        if not self._carregando:
            self.janela.trocar_versao(chave)

    def _ajuste(self, **mudanca):
        if self._carregando:
            return
        if "resposta" in mudanca:
            self._marcar_nivel(mudanca["resposta"])
        self.janela.executar(lambda: S.aplicar_ajustes(self.janela.estado, **mudanca),
                             depois=lambda erro: erro and self.mostrar())

    def recarregar(self):
        self.mostrar()
