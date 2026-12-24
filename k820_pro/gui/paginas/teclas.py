"""Página Teclas: clique numa tecla e escolha o que ela faz (outra tecla, atalho ou
multimídia). A troca vai para o teclado assim que é escolhida."""
import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gtk  # noqa: E402

from ... import acoes as A  # noqa: E402
from ... import servico as S  # noqa: E402
from ...i18n import t  # noqa: E402
from ...layout import POR_NOME  # noqa: E402
from ..componentes import Debounce, Palco, secao, segmentado  # noqa: E402
from ..teclado import Teclado, rotulo  # noqa: E402

ATRASO_MS = 400
MODS = [("ctrl_esq", "Ctrl"), ("shift_esq", "Shift"), ("alt_esq", "Alt"), ("win", "Win")]
TECLAS_ALVO = sorted(A.TECLAS_HID, key=lambda n: (
    0 if (len(n) == 1 and n.isalpha()) else 1 if n.isdigit() else 2 if n[0] == "f" and n[1:].isdigit() else 3,
    int(n[1:]) if n[0] == "f" and n[1:].isdigit() else 0, n))


def nome_tecla(nome):
    if nome == "espaco":
        return t("Espaço")
    tec = POR_NOME.get(nome)
    texto = rotulo(tec) if tec else nome.capitalize()
    # Ctrl, Shift e Alt existem dos dois lados
    return t("{tecla} direito", tecla=texto) if nome.endswith("_dir") and nome in A.MODIFICADORES else texto


def nome_acao(acao):
    if acao in A.MULTIMIDIA:
        return t(acao)
    return " + ".join(nome_tecla(p) for p in acao.split("+"))


class PaginaTeclas(Palco):
    def __init__(self, janela):
        self.janela = janela
        self.debounce = Debounce(ATRASO_MS, self._gravar)
        self._carregando = False
        self.teclado = Teclado(ao_mudar=lambda _s: self._tecla_escolhida(), bloqueadas={"fn"})
        super().__init__(t("Teclas"), self.teclado)

        painel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18)
        self.tipo = segmentado([("padrao", t("Padrão de fábrica")), ("tecla", t("Tecla ou atalho")),
                                ("multimidia", t("Multimídia"))], lambda _k: self._controles_mudaram(), vertical=True)
        painel.append(secao(t("O que ela faz"), self.tipo))
        self.alvo_tecla = Gtk.DropDown.new_from_strings([nome_tecla(n) for n in TECLAS_ALVO])
        self.alvo_tecla.set_enable_search(True)
        self.alvo_tecla.connect("notify::selected", lambda *_: self._controles_mudaram())
        self.mods = {}
        caixa_mods = Gtk.Box(spacing=8, homogeneous=True)
        for chave, rot in MODS:
            b = Gtk.ToggleButton(label=rot)
            b.add_css_class("opcao")
            b.connect("toggled", lambda *_: self._controles_mudaram())
            self.mods[chave] = b
            caixa_mods.append(b)
        self.secao_tecla = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16)
        self.secao_tecla.append(secao(t("Ação"), self.alvo_tecla))
        self.secao_tecla.append(secao(t("Modificadores"), caixa_mods))
        painel.append(self.secao_tecla)
        self.alvo_media = Gtk.DropDown.new_from_strings([t(m) for m in A.MULTIMIDIA])
        self.alvo_media.connect("notify::selected", lambda *_: self._controles_mudaram())
        self.secao_media = secao(t("Ação"), self.alvo_media)
        painel.append(self.secao_media)
        self.controles = painel
        self.painel.append(painel)

        # lista do que já foi remapeado
        self.lista = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, css_classes=["boxed-list"])
        self.painel.append(secao(t("Teclas remapeadas"), self.lista))
        self.recarregar()

    def teclados(self):
        return [self.teclado]

    def recarregar(self):
        self.atualizar_lista()
        self._tecla_escolhida()

    def ao_sair(self):
        self.debounce.disparar_agora()

    def _tecla(self):
        return next(iter(self.teclado.selecao), None)

    def _tecla_escolhida(self):
        self.debounce.disparar_agora()  # a troca pedida para a tecla anterior
        nome = self._tecla()
        self.controles.set_visible(nome is not None)
        self.titulo.set_label(nome_tecla(nome) if nome else t("Teclas"))
        atual = self.janela.estado.teclas.get(nome)
        self.subtitulo.set_label("→ " + nome_acao(atual) if atual else t("Padrão de fábrica") if nome else
                                 t("Clique numa tecla e escolha o que ela deve fazer."))
        self._carregando = True
        acao = self.janela.estado.teclas.get(nome) if nome else None
        if acao is None:
            self.tipo.set_active_name("padrao")
        elif acao in A.MULTIMIDIA:
            self.tipo.set_active_name("multimidia")
            self.alvo_media.set_selected(list(A.MULTIMIDIA).index(acao))
        else:
            self.tipo.set_active_name("tecla")
            partes = acao.split("+")
            for chave, b in self.mods.items():
                b.set_active(chave in partes)
            alvo = next((p for p in partes if p in A.TECLAS_HID), None)
            if alvo:
                self.alvo_tecla.set_selected(TECLAS_ALVO.index(alvo))
        self._carregando = False
        self._mostrar_secoes()

    def _mostrar_secoes(self):
        tipo = self.tipo.get_active_name()
        self.secao_tecla.set_visible(tipo == "tecla")
        self.secao_media.set_visible(tipo == "multimidia")

    def _acao(self):
        tipo = self.tipo.get_active_name()
        if tipo == "multimidia":
            return list(A.MULTIMIDIA)[self.alvo_media.get_selected()]
        if tipo == "tecla":
            partes = [k for k, b in self.mods.items() if b.get_active()]
            return "+".join(partes + [TECLAS_ALVO[self.alvo_tecla.get_selected()]])
        return A.PADRAO

    def _controles_mudaram(self):
        self._mostrar_secoes()
        if not self._carregando and self._tecla():
            self._pedido = (self._tecla(), self._acao())
            self.debounce.tocar()

    def _gravar(self):
        nome, acao = self._pedido
        self.janela.executar(lambda: S.remapear(self.janela.estado, nome, acao),
                             depois=lambda _e: self.recarregar(), chave=("tecla", nome))

    def _desfazer(self, nome):
        self.janela.executar(lambda: S.remapear(self.janela.estado, nome, A.PADRAO),
                             depois=lambda _e: self.recarregar())

    def atualizar_lista(self):
        self.lista.remove_all()
        self.teclado.marcadas = set(self.janela.estado.teclas)
        self.teclado.queue_draw()
        if not self.janela.estado.teclas:
            self.lista.append(Adw.ActionRow(title=t("Nenhuma tecla remapeada")))
            return
        for nome, acao in sorted(self.janela.estado.teclas.items()):
            linha = Adw.ActionRow(title=nome_tecla(nome), subtitle="→ " + nome_acao(acao))
            b = Gtk.Button(icon_name="edit-undo-symbolic", valign=Gtk.Align.CENTER,
                           tooltip_text=t("Voltar ao padrão"), css_classes=["flat"])
            b.connect("clicked", lambda _b, n=nome: self._desfazer(n))
            linha.add_suffix(b)
            self.lista.append(linha)
