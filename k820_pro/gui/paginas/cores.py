"""Página Cores: uma cor para cada tecla. Clique nas teclas, escolha a cor e pinte;
o teclado muda sozinho, meio segundo depois da última pintura."""
import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gtk  # noqa: E402

from ... import protocolo as P  # noqa: E402
from ... import servico as S  # noqa: E402
from ...i18n import t  # noqa: E402
from ...layout import POR_NOME  # noqa: E402
from ..componentes import Debounce, Palco, Paleta, escala, secao  # noqa: E402
from ..teclado import Teclado  # noqa: E402

ATRASO_MS = 500


class PaginaCores(Palco):
    def __init__(self, janela):
        self.janela = janela
        self.debounce = Debounce(ATRASO_MS, self._gravar)
        self._carregando = True  # pôr os controles no lugar não pode gravar no teclado
        self.teclado = Teclado(multipla=True, ao_mudar=lambda _s: self._atualizar_contagem())
        super().__init__(t("Cores por tecla"), self.teclado)

        self.paleta = Paleta(lambda _c, _a: None, com_arco_iris=False)
        self.paleta.definir((0x00, 0xE5, 0xFF))
        self.painel.append(secao(t("Cor"), self.paleta))
        acoes = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        for rotulo, funcao, sugerido in [(t("Pintar selecionadas"), self._pintar, True),
                                         (t("Pintar todas"), self._pintar_todas, False),
                                         (t("Apagar selecionadas"), self._apagar, False),
                                         (t("Limpar seleção"), self._limpar, False)]:
            b = Gtk.Button(label=rotulo)
            if sugerido:
                b.add_css_class("suggested-action")
            b.connect("clicked", lambda _b, f=funcao: f())
            acoes.append(b)
        self.painel.append(acoes)
        self.brilho = escala(0, P.BRILHO_MAX, lambda _v: self._carregando or self.debounce.tocar())
        self.painel.append(secao(t("Brilho"), self.brilho))
        self.recarregar()

    def teclados(self):
        return [self.teclado]

    def recarregar(self):
        """Mostra as cores guardadas, sem gravar."""
        self._carregando = True
        perfil = self.janela.perfis.ativo
        self.brilho.set_value(perfil.brilho_cores if perfil else P.BRILHO_MAX)
        self.teclado.cores = {n: S.cor_hex(c) for n, c in self.janela.estado.cores.items()}
        self.teclado.queue_draw()
        self._atualizar_contagem()
        self._carregando = False

    def ao_sair(self):
        self.debounce.disparar_agora()

    def _atualizar_contagem(self):
        self.subtitulo.set_label(t("{s} selecionada(s) · {c} colorida(s)",
                                   s=len(self.teclado.selecao), c=len(self.teclado.cores))
                                 if self.teclado.selecao else
                                 t("Clique nas teclas para selecionar; depois escolha a cor e pinte."))

    def _pintar(self):
        if not self.teclado.selecao:
            return self.janela.avisar(t("Clique nas teclas para selecionar; depois escolha a cor e pinte."))
        for n in self.teclado.selecao:
            self.teclado.cores[n] = self.paleta.cor
        self._mudou()

    def _pintar_todas(self):
        self.teclado.selecionar(POR_NOME)
        self._pintar()

    def _apagar(self):
        for n in self.teclado.selecao:
            self.teclado.cores.pop(n, None)
        self._mudou()

    def _limpar(self):
        self.teclado.selecionar(())
        self._atualizar_contagem()

    def _mudou(self):
        self.teclado.queue_draw()
        self._atualizar_contagem()
        self.debounce.tocar()

    def _gravar(self):
        cores = {n: "%02x%02x%02x" % c for n, c in self.teclado.cores.items()}
        brilho, perfil = int(self.brilho.get_value()), self.janela.perfis.ativo

        def depois(erro):
            if not erro and perfil:
                perfil.modo, perfil.brilho_cores = "cores", brilho
            self.janela.pagina("luz").recarregar()

        self.janela.executar(lambda: S.aplicar_cores(self.janela.estado, cores, brilho),
                             depois=depois, chave="cores")
