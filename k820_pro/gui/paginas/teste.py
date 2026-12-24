"""Página Teste: cada tecla acende quando é apertada, e a que repete sozinha fica marcada."""
import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gdk, Gtk  # noqa: E402

from ...i18n import t  # noqa: E402
from ...layout import POR_NOME  # noqa: E402
from ...teste_teclas import TESTAVEIS, Ensaio  # noqa: E402
from ..componentes import Palco, secao  # noqa: E402
from ..teclado import Teclado, rotulo  # noqa: E402

APERTADA, TESTADA, REPETIDA = (0xF2, 0xC2, 0x30), (0x2F, 0x7D, 0x4F), (0xD6, 0x3B, 0x3B)


class PaginaTeste(Palco):
    def __init__(self, janela):
        self.janela = janela
        self.ensaio = Ensaio()
        self.teclado = Teclado(interativo=False, bloqueadas={"fn"})
        super().__init__(t("Teste de teclas"), self.teclado)
        self.subtitulo.set_label(t("Aperte as teclas uma por uma"))

        self.contagem = Gtk.Label(xalign=0)
        self.contagem.add_css_class("carga")
        self.painel.append(secao(t("Responderam"), self.contagem))
        self.ultima = Gtk.Label(xalign=0)
        self.painel.append(secao(t("Última tecla"), self.ultima))
        self.repetidas = Gtk.Label(xalign=0, wrap=True)
        self.painel.append(secao(t("Repetiram sozinhas"), self.repetidas,
                                 t("Teclas que escreveram duas vezes num toque só. Se aparecer alguma, suba o tempo de resposta em Ajustes.")))
        nota = Gtk.Label(xalign=0, wrap=True, label=t("A tecla Fn não chega ao computador. Tecla remapeada acende no lugar da nova função, e o sistema pode ficar com atalhos como Super."))
        nota.add_css_class("secundario")
        nota.add_css_class("caption")
        self.painel.append(nota)
        recomecar = Gtk.Button(label=t("Recomeçar"), halign=Gtk.Align.START, focusable=False)
        recomecar.connect("clicked", lambda *_: self._recomecar())
        self.painel.append(recomecar)

        ouvinte = Gtk.EventControllerKey(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        ouvinte.connect("key-pressed", self._apertou)
        ouvinte.connect("key-released", self._soltou)
        janela.add_controller(ouvinte)
        janela.connect("notify::is-active", lambda *_: self._soltar_todas())
        self._ouvinte = ouvinte
        self._atualizar()

    def teclados(self):
        return [self.teclado]

    def ao_sair(self):
        self._soltar_todas()

    def _apertou(self, _c, _valor, codigo, _estado):
        if not self.get_mapped():
            return Gdk.EVENT_PROPAGATE
        self.ensaio.apertar(codigo - 8, self._ouvinte.get_current_event_time())  # GTK soma 8 ao evdev
        self._atualizar()
        return Gdk.EVENT_STOP

    def _soltou(self, _c, _valor, codigo, _estado):
        if self.get_mapped():
            self.ensaio.soltar(codigo - 8, self._ouvinte.get_current_event_time())
            self._atualizar()

    def _soltar_todas(self):
        """Fora da janela não se sabe quando a tecla sobe."""
        self.ensaio.apertadas.clear()
        self._atualizar()

    def _recomecar(self):
        self.ensaio.limpar()
        self._atualizar()

    def _atualizar(self):
        e = self.ensaio
        self.teclado.cores = {n: APERTADA if n in e.apertadas else REPETIDA if n in e.repetidas else TESTADA
                              for n in e.testadas}
        self.teclado.queue_draw()
        self.contagem.set_label(f"{len(e.testadas)}/{len(TESTAVEIS)}")
        self.ultima.set_label(_nome(e.ultima) if e.ultima else t("nenhuma até agora"))
        self.repetidas.set_label(", ".join(f"{_nome(n)} ({v})" for n, v in e.repetidas.items()) or t("Nenhuma"))


def _nome(nome):
    return rotulo(POR_NOME[nome]) or t("Espaço")
