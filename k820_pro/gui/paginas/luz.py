"""Página Luz: o teclado com o efeito, os controles ao lado e os 20 efeitos embaixo.
Tudo vai para o teclado sozinho, 300 ms depois da última mudança."""
import time
from dataclasses import replace

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GLib, Gtk  # noqa: E402

from ... import protocolo as P  # noqa: E402
from ... import servico as S  # noqa: E402
from ...i18n import t  # noqa: E402
from ...layout import TECLAS  # noqa: E402
from ...perfis import LUZ_INICIAL  # noqa: E402
from ..componentes import Debounce, Palco, Paleta, escala, secao, segmentado  # noqa: E402
from ..efeitos import cor_da_tecla  # noqa: E402
from ..miniaturas import FaixaEfeitos  # noqa: E402
from ..teclado import Teclado  # noqa: E402
from ..teclado3d import Teclado3D  # noqa: E402

ATRASO_MS = 300


class PaginaLuz(Palco):
    def __init__(self, janela):
        self.janela = janela
        self.il = LUZ_INICIAL
        self._antes = None  # luz anterior à última mudança, para o Desfazer
        self._carregando = True
        self.debounce = Debounce(ATRASO_MS, self._gravar)

        self.previa = Teclado(interativo=False)
        self.previa_3d = Teclado3D(self._sem_3d)
        self.vistas = Gtk.Stack(hhomogeneous=False)
        self.vistas.set_size_request(-1, 230)
        self.vistas.add_named(self.previa_3d, "3d")
        self.vistas.add_named(self.previa, "2d")
        self.efeitos = FaixaEfeitos([(e, t(e)) for e in P.EFEITOS], lambda e: self._mudar(efeito=e))
        super().__init__("", self.vistas, self.efeitos)

        self.vista = segmentado([("3d", "3D"), ("2d", "2D")], self._trocar_vista)
        self.vista.set_valign(Gtk.Align.START)
        self.vista.set_active_name(janela.prefs.vista)
        self.topo.append(self.vista)

        self.paleta = Paleta(lambda cor, arco_iris: self._mudar(cor=cor, arco_iris=arco_iris))
        self.painel.append(secao(t("Cor"), self.paleta))
        self.brilho = escala(0, P.BRILHO_MAX, lambda v: self._mudar(brilho=v))
        self.painel.append(secao(t("Brilho"), self.brilho))
        self.velocidade = escala(0, P.VELOCIDADE_MAX, lambda v: self._mudar(velocidade=v))
        self.painel.append(secao(t("Velocidade"), self.velocidade))
        self.direcao = segmentado([], lambda d: self._mudar(direcao=d))
        self._direcoes = ()  # as que estão no seletor: só as que o efeito aceita
        self.secao_direcao = secao(t("Direção"), self.direcao)
        self.painel.append(self.secao_direcao)
        self.nota = Gtk.Label(xalign=0, wrap=True, hexpand=True)
        self.nota.add_css_class("secundario")
        self.nota.add_css_class("caption")
        self.desfazer = Gtk.Button(label=t("Desfazer"), valign=Gtk.Align.CENTER, sensitive=False)
        self.desfazer.connect("clicked", lambda *_: self._desfazer())
        rodape = Gtk.Box(spacing=10, vexpand=True, valign=Gtk.Align.END)
        rodape.append(self.nota)
        rodape.append(self.desfazer)
        self.painel.append(rodape)

        self.recarregar()
        self._inicio = time.monotonic()
        GLib.timeout_add(40, self._animar)

    def teclados(self):
        return [self.previa, self.previa_3d]

    def _trocar_vista(self, vista):
        self.vistas.set_visible_child_name(vista)
        if not self._carregando:
            self.janela.definir_vista(vista)

    def _sem_3d(self, _erro):
        """Sem OpenGL (máquina virtual, driver velho) fica só o desenho plano, sem mudar a preferência."""
        self.vistas.set_visible_child_name("2d")
        self.vista.set_visible(False)

    def ao_sair(self):
        self.debounce.disparar_agora()

    def _por_tecla(self):
        perfil = self.janela.perfis.ativo
        return perfil is not None and perfil.modo == "cores"

    def recarregar(self):
        """Mostra a luz do perfil ativo, sem gravar."""
        perfil = self.janela.perfis.ativo
        if perfil:
            self.il = perfil.luz
        self._antes = None
        self._mostrar()

    def _mostrar(self):
        self._carregando = True
        il = self.il
        self.efeitos.marcar(None if self._por_tecla() else il.efeito)
        self.paleta.definir(il.cor, il.arco_iris)
        self.brilho.set_value(il.brilho)
        self.velocidade.set_value(il.velocidade)
        self._atualizar_direcao()
        self._carregando = False
        self._atualizar_textos()

    def _atualizar_direcao(self):
        aceitas = P.DIRECOES_POR_EFEITO.get(self.il.efeito, ())
        self.secao_direcao.set_visible(bool(aceitas))
        if not aceitas:
            return
        if self.il.direcao not in aceitas:
            self.il = replace(self.il, direcao=aceitas[0])
        if self._direcoes != aceitas:
            self._direcoes = aceitas
            self.direcao.remove_all()
            for d in aceitas:
                self.direcao.add(Adw.Toggle(name=d, label=t(d)))
        self.direcao.set_active_name(self.il.direcao)

    def _atualizar_textos(self):
        il, perfil = self.il, self.janela.perfis.ativo
        if self._por_tecla():
            self.titulo.set_label(t("Cores por tecla"))
            self.subtitulo.set_label(t("Escolha um efeito abaixo para trocar"))
        else:
            self.titulo.set_label(t(il.efeito))
            cor = t("arco-íris") if il.arco_iris else "#%02X%02X%02X" % il.cor
            cor = cor[0].upper() + cor[1:]
            self.subtitulo.set_label(t("{cor}, velocidade {v}", cor=cor, v=il.velocidade))
        self.nota.set_label(t("Salvo no perfil {nome}", nome=perfil.nome) if perfil else t("Nenhum perfil em uso"))
        self.desfazer.set_sensitive(self._antes is not None)

    def _mudar(self, **campos):
        if self._carregando:
            return
        if not self.debounce.pendente:
            self._antes = None if self._por_tecla() else self.il
        self.il = replace(self.il, **campos)
        perfil = self.janela.perfis.ativo
        if perfil:
            perfil.modo = "efeito"
        self._mostrar()
        self.debounce.tocar()

    def _desfazer(self):
        self.debounce.cancelar()
        self.il, self._antes = self._antes, None
        self._mostrar()
        self._gravar()

    def _gravar(self):
        il, perfil = self.il, self.janela.perfis.ativo

        def depois(erro):
            if not erro and perfil:
                perfil.luz, perfil.modo = il, "efeito"

        self.janela.executar(lambda: S.aplicar_luz(il), depois=depois, chave="luz")

    def _animar(self):
        previa = self.vistas.get_visible_child()
        if previa.get_mapped():
            agora, il = time.monotonic() - self._inicio, self.il
            if self._por_tecla():
                previa.cores = {n: S.cor_hex(c) for n, c in self.janela.estado.cores.items()}
            else:
                previa.cores = {tec.nome: cor_da_tecla(tec, agora, il.efeito, il.cor, il.arco_iris,
                                                       il.brilho, il.velocidade, il.direcao)
                                for tec in TECLAS}
            previa.queue_draw()
        return GLib.SOURCE_CONTINUE
