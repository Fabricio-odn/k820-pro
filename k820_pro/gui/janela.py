"""Janela principal: perfis no cabeçalho, seções no trilho da esquerda e a pilha de páginas."""
import threading
import time

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, GObject, Gtk  # noqa: E402

from .. import i18n  # noqa: E402
from .. import servico as S  # noqa: E402
from ..bateria import Historico  # noqa: E402
from ..dispositivo import ErroTeclado, modo_conexao, versao_firmware  # noqa: E402
from ..estado import Estado  # noqa: E402
from ..i18n import t  # noqa: E402
from ..perfis import NOME_MAXIMO, Perfil, Perfis  # noqa: E402
from ..preferencias import TEMAS, Preferencias  # noqa: E402
from .componentes import Palco  # noqa: E402
from .miniaturas import do_perfil  # noqa: E402
from .paginas.ajustes import PaginaAjustes  # noqa: E402
from .paginas.atalhos import PaginaAtalhos  # noqa: E402
from .paginas.bateria import PaginaBateria, icone_da_bateria  # noqa: E402
from .paginas.cores import PaginaCores  # noqa: E402
from .paginas.luz import PaginaLuz  # noqa: E402
from .paginas.tela import PaginaTela  # noqa: E402
from .paginas.teclas import PaginaTeclas  # noqa: E402
from .paginas.teste import PaginaTeste  # noqa: E402
from .versoes import VERSOES  # noqa: E402

# (nome na pilha, rótulo, ícone, classe da página)
SECOES = [
    ("luz", "Luz", "keyboard-brightness-symbolic", PaginaLuz),
    ("cores", "Cores", "color-select-symbolic", PaginaCores),
    ("teclas", "Teclas", "input-keyboard-symbolic", PaginaTeclas),
    ("tela", "Tela", "video-display-symbolic", PaginaTela),
    ("teste", "Teste", "checkbox-checked-symbolic", PaginaTeste),
    ("bateria", "Bateria", "battery-symbolic", PaginaBateria),
    ("ajustes", "Ajustes", "emblem-system-symbolic", PaginaAjustes),
    ("atalhos", "Atalhos", "preferences-desktop-keyboard-shortcuts-symbolic", PaginaAtalhos),
]

# o botão de tema mostra o outro tema
PROXIMO_TEMA = {"escuro": ("weather-clear-night-symbolic", "Tema escuro"),
                "claro": ("weather-clear-symbolic", "Tema claro")}

INTERVALO_CONEXAO_S = 2
# de quanto em quanto tempo pergunta a carga; pelo dongle a resposta também diz se ele está acordado
INTERVALO_CONSULTA_S = {"dongle": 10, "cabo": 60, None: 10}  # None: pode estar no Bluetooth
TAMANHO_MINIMO = (360, 294)
LARGURA_EMPILHAR = "max-width: 860sp"  # o painel lateral desce para baixo do teclado
LARGURA_ESTREITA = "max-width: 620sp"  # o trilho fica só com os ícones


class Trabalhador:
    """Uma operação por vez com o teclado, fora da thread da interface."""

    def __init__(self):
        self.ocupado = False

    def rodar(self, funcao, ao_terminar):
        if self.ocupado:
            return False
        self.ocupado = True

        def alvo():
            try:
                resultado, erro = funcao(), None
            except (ErroTeclado, ValueError, RuntimeError, OSError) as e:
                resultado, erro = None, e
            GLib.idle_add(self._fim, ao_terminar, resultado, erro)

        threading.Thread(target=alvo, daemon=True).start()
        return True

    def _fim(self, ao_terminar, resultado, erro):
        self.ocupado = False
        ao_terminar(resultado, erro)
        return False


class Janela(Adw.ApplicationWindow):
    def __init__(self, app, tema=None):
        super().__init__(application=app, title="K820 Pro Studio", default_width=1200, default_height=820)
        self.tema = tema
        self.trabalho = Trabalhador()
        self._fila = []  # operações pedidas enquanto outra rodava
        self._modo = None
        self._acordado = None  # pelo dongle: True/False depois da primeira pergunta
        self._ultima_pergunta = None
        self.leitura = None  # última resposta sobre a bateria nesta conexão
        self.historico = Historico.carregar()
        self.prefs = Preferencias.carregar()
        try:
            self.estado = Estado.carregar()
        except ValueError as e:
            self.estado = Estado()
            GLib.idle_add(self.avisar, str(e))
        self.perfis = Perfis.carregar(self.estado, t("Principal"))

        # cabeçalho
        cabecalho = Adw.HeaderBar(title_widget=Gtk.Box())
        self.caixa_perfis = Gtk.Box(spacing=8)
        cabecalho.pack_start(Gtk.ScrolledWindow(child=self.caixa_perfis, vscrollbar_policy=Gtk.PolicyType.NEVER,
                                                hscrollbar_policy=Gtk.PolicyType.EXTERNAL,
                                                propagate_natural_width=True))
        self.conexao = Gtk.Label()
        self.conexao.add_css_class("secundario")
        self.icone_bateria = Gtk.Image()
        self.texto_bateria = Gtk.Label()
        caixa_bateria = Gtk.Box(spacing=6)
        caixa_bateria.append(self.icone_bateria)
        caixa_bateria.append(self.texto_bateria)
        self.botao_bateria = Gtk.Button(child=caixa_bateria, visible=False, tooltip_text=t("Bateria"))
        self.botao_bateria.add_css_class("flat")
        self.botao_bateria.connect("clicked", lambda *_: self.mostrar("bateria"))
        self.botao_tema = Gtk.Button()
        self.botao_tema.connect("clicked", lambda *_: self._alternar_tema())
        for w in (self._menu(), self.botao_tema, self.botao_bateria, self.conexao):
            cabecalho.pack_end(w)

        # trilho com as seções
        self.lista = Gtk.ListBox(selection_mode=Gtk.SelectionMode.SINGLE, valign=Gtk.Align.START)
        self._linhas, self._rotulos = {}, []
        for nome, rotulo, icone, _ in SECOES:
            caixa = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, valign=Gtk.Align.CENTER)
            caixa.append(Gtk.Image(icon_name=icone, pixel_size=20))
            texto = Gtk.Label(label=t(rotulo))
            caixa.append(texto)
            self._rotulos.append(texto)
            linha = Gtk.ListBoxRow(child=caixa, tooltip_text=t(rotulo))
            linha.nome = nome
            self.lista.append(linha)
            self._linhas[nome] = linha
        self.lista.connect("row-selected", self._secao_escolhida)
        self.rodape = Gtk.Label(margin_bottom=10, justify=Gtk.Justification.CENTER)
        self.rodape.add_css_class("secundario")
        self._rotulos.append(self.rodape)
        trilho = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        trilho.add_css_class("trilho")
        trilho.append(Gtk.ScrolledWindow(child=self.lista, hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True))
        trilho.append(self.rodape)

        # páginas: as de edição ocupam a janela toda, as de leitura ficam numa coluna
        self.pilha = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE, hexpand=True, vexpand=True)
        self.paginas, self._colunas = {}, []
        for nome, _, _, classe in SECOES:
            pagina = classe(self)
            self.paginas[nome] = pagina
            if not isinstance(pagina, Palco):
                pagina = Adw.Clamp(maximum_size=900, child=pagina, margin_top=28, margin_bottom=28,
                                   margin_start=24, margin_end=24)
                self._colunas.append(pagina)
            self.pilha.add_named(Gtk.ScrolledWindow(child=pagina, hscrollbar_policy=Gtk.PolicyType.NEVER), nome)

        self.aviso = Adw.Banner()
        direita = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        direita.append(self.aviso)
        direita.append(self.pilha)
        corpo = Gtk.Box()
        corpo.append(trilho)
        corpo.append(direita)
        self.toasts = Adw.ToastOverlay(child=corpo)
        vista = Adw.ToolbarView(content=self.toasts)
        vista.add_top_bar(cabecalho)
        self.set_content(vista)
        self.set_size_request(*TAMANHO_MINIMO)

        empilhar = Adw.Breakpoint.new(Adw.BreakpointCondition.parse(LARGURA_EMPILHAR))
        empilhar.connect("apply", lambda *_: self._empilhar(True))
        empilhar.connect("unapply", lambda *_: self._empilhar(False))
        estreita = Adw.Breakpoint.new(Adw.BreakpointCondition.parse(LARGURA_ESTREITA))
        estreita.connect("apply", lambda *_: self._estreitar(True))
        estreita.connect("unapply", lambda *_: self._estreitar(False))
        self.add_breakpoint(empilhar)
        self.add_breakpoint(estreita)

        for kb in self.teclados():
            kb.versao = VERSOES[self.prefs.versao]
            kb.tema = self.prefs.tema
        self._atualizar_botao_tema()
        self._mostrar_perfis()
        self.mostrar("luz")
        self._checar_conexao()
        self._fonte = GLib.timeout_add_seconds(INTERVALO_CONEXAO_S, self._checar_conexao)
        self.connect("close-request", self._fechando)

    # utilidades usadas pelas páginas ------------------------------------------------
    def pagina(self, nome):
        return self.paginas[nome]

    def teclados(self):
        return [kb for p in self.paginas.values() for kb in p.teclados()]

    def avisar(self, texto):
        self.toasts.add_toast(Adw.Toast(title=texto, timeout=5))
        return False

    def executar(self, funcao, sucesso=None, depois=None, chave=None):
        """Roda `funcao` fora da interface. Erros viram aviso; `sucesso` (texto ou função do
        resultado) só aparece quando é dado. Se outra operação estiver rodando, esta espera a
        vez; um pedido novo com a mesma `chave` toma o lugar do que ainda esperava."""
        def fim(resultado, erro):
            if self._modo == "dongle":  # o resultado já diz se o teclado está acordado
                self._acordado = not isinstance(erro, ErroTeclado)
                self._atualizar_conexao()
            if erro:
                self.avisar(t("Erro: {erro}", erro=erro))
            elif sucesso:
                self.avisar(sucesso(resultado) if callable(sucesso) else sucesso)
            if depois:
                depois(erro)
            if not erro:
                self._guardar_perfil()
            self._proxima()

        if not self.trabalho.rodar(funcao, fim):
            if chave is not None:
                self._fila = [p for p in self._fila if p[3] != chave]
            self._fila.append((funcao, sucesso, depois, chave))

    def _proxima(self):
        if self._fila:
            self.executar(*self._fila.pop(0))

    def mostrar(self, nome):
        self.lista.select_row(self._linhas[nome])

    def definir_vista(self, vista):
        self.prefs.vista = vista
        self._salvar_prefs()

    def trocar_versao(self, chave):
        self.prefs.versao = chave
        self._salvar_prefs()
        for kb in self.teclados():
            kb.versao = VERSOES[chave]
            kb.queue_draw()

    # internos ------------------------------------------------------------------------
    def _empilhar(self, empilhado):
        for p in self.paginas.values():
            p.definir_empilhado(empilhado)

    def _estreitar(self, estreito):
        for w in (*self._rotulos, self.conexao):
            w.set_visible(not estreito)
        self.paginas["ajustes"].definir_estreito(estreito)
        for clamp in self._colunas:
            clamp.set_margin_start(12 if estreito else 24)
            clamp.set_margin_end(12 if estreito else 24)
        self._empilhar(True)  # nos dois casos a janela ainda está abaixo do outro limite

    # perfis --------------------------------------------------------------------------
    def _guardar_perfil(self):
        """O perfil em uso acompanha o que acabou de ser gravado no teclado."""
        perfil = self.perfis.ativo
        if perfil:
            perfil.copiar_estado(self.estado)
        self._salvar_perfis()

    def _salvar_perfis(self):
        try:
            self.perfis.salvar()
        except OSError as e:
            self.avisar(t("Não consegui salvar os perfis: {erro}", erro=e))
        self._mostrar_perfis()

    def _mostrar_perfis(self):
        while (filho := self.caixa_perfis.get_first_child()) is not None:
            self.caixa_perfis.remove(filho)
        for i, perfil in enumerate(self.perfis.lista):
            em_uso = i == self.perfis.indice
            dentro = Gtk.Box(spacing=10)
            figura = Gtk.Picture(paintable=do_perfil(perfil), can_shrink=True, valign=Gtk.Align.CENTER)
            figura.set_size_request(52, 21)
            dentro.append(figura)
            dentro.append(Gtk.Label(label=perfil.nome))
            b = Gtk.Button(child=dentro, tooltip_text=t("Gravar este perfil no teclado"))
            b.connect("clicked", lambda _b, n=i: self._usar_perfil(n))
            grupo = Gtk.Box(valign=Gtk.Align.CENTER)
            grupo.add_css_class("perfil")
            grupo.append(b)
            if em_uso:
                grupo.add_css_class("em-uso")
                menu = Gio.Menu()
                menu.append(t("Renomear"), "win.renomear-perfil")
                menu.append(t("Apagar"), "win.apagar-perfil")
                grupo.append(Gtk.MenuButton(icon_name="view-more-symbolic", menu_model=menu,
                                            tooltip_text=t("Opções do perfil")))
            self.caixa_perfis.append(grupo)
        novo = Gtk.Button(icon_name="list-add-symbolic", valign=Gtk.Align.CENTER,
                          tooltip_text=t("Novo perfil, copiado do que está em uso"))
        novo.connect("clicked", lambda *_: self._novo_perfil())
        self.caixa_perfis.append(novo)
        self.lookup_action("apagar-perfil").set_enabled(len(self.perfis.lista) > 1)

    def _usar_perfil(self, i):
        for p in self.paginas.values():
            p.ao_sair()  # grava antes o que ainda estava esperando, no perfil de agora
        perfil, antes = self.perfis.lista[i], {}

        def trocar():
            antes["estado"] = (self.estado.teclas, self.estado.ajustes)
            S.aplicar_perfil(self.estado, perfil)

        def depois(erro):
            if not erro:
                self.perfis.indice = self.perfis.lista.index(perfil)
            elif (self.estado.teclas, self.estado.ajustes) != antes["estado"]:
                self.perfis.indice = None  # ficou no meio: o teclado não é nem um nem outro
                self._salvar_perfis()
            self._recarregar()

        self.executar(trocar, t("Perfil {nome} no teclado", nome=perfil.nome), depois, chave="perfil")

    def _recarregar(self):
        for p in self.paginas.values():
            if hasattr(p, "recarregar"):
                p.recarregar()

    def _pedir_nome(self, titulo, inicial, ao_confirmar):
        campo = Gtk.Entry(text=inicial, max_length=NOME_MAXIMO, activates_default=True)
        d = Adw.AlertDialog(heading=titulo, extra_child=campo, default_response="salvar", close_response="cancelar")
        d.add_response("cancelar", t("Cancelar"))
        d.add_response("salvar", t("Salvar"))
        d.set_response_appearance("salvar", Adw.ResponseAppearance.SUGGESTED)
        campo.connect("changed", lambda c: d.set_response_enabled("salvar", bool(c.get_text().strip())))
        d.set_response_enabled("salvar", bool(inicial))

        def resposta(_d, r):
            if r == "salvar":
                ao_confirmar(campo.get_text().strip())
                self._salvar_perfis()
                self.paginas["luz"].recarregar()

        d.connect("response", resposta)
        d.present(self)
        campo.grab_focus()

    def _novo_perfil(self):
        def criar(nome):
            base = self.perfis.ativo or Perfil(nome, luz=self.paginas["luz"].il)
            self.perfis.criar(nome, base)
            self.perfis.ativo.copiar_estado(self.estado)
        self._pedir_nome(t("Novo perfil"), "", criar)

    def _renomear_perfil(self):
        perfil = self.perfis.ativo
        self._pedir_nome(t("Renomear perfil"), perfil.nome, lambda nome: setattr(perfil, "nome", nome))

    def _apagar_perfil(self):
        d = Adw.AlertDialog(heading=t("Apagar o perfil {nome}?", nome=self.perfis.ativo.nome),
                            body=t("O teclado continua como está."))
        d.add_response("cancelar", t("Cancelar"))
        d.add_response("apagar", t("Apagar"))
        d.set_response_appearance("apagar", Adw.ResponseAppearance.DESTRUCTIVE)

        def resposta(_d, r):
            if r == "apagar":
                self.perfis.apagar_ativo()
                self._salvar_perfis()
                self.paginas["luz"].recarregar()

        d.connect("response", resposta)
        d.present(self)

    def _secao_escolhida(self, _lista, linha):
        if linha is None:
            return
        anterior = self.pilha.get_visible_child_name()
        if anterior and anterior != linha.nome:
            self.paginas[anterior].ao_sair()
        self.pilha.set_visible_child_name(linha.nome)

    def _checar_conexao(self):
        modo = modo_conexao()
        if modo != self._modo:
            self._modo, self._acordado, self._ultima_pergunta, self.leitura = modo, None, None, None
            self._atualizar_bateria()
        agora = time.monotonic()
        if self._ultima_pergunta is None or agora - self._ultima_pergunta >= INTERVALO_CONSULTA_S[modo]:
            # se o teclado estiver ocupado com outra operação, pergunta na próxima volta
            if self.trabalho.rodar(S.consultar, self._resposta_consulta):
                self._ultima_pergunta = agora
        self._atualizar_conexao()
        self.paginas["tela"].definir_modo(modo)
        versao = versao_firmware()
        if versao:
            self.rodape.set_label(t("Firmware\n{v}", v=versao))
        return GLib.SOURCE_CONTINUE

    def _resposta_consulta(self, resultado, _erro):
        acordado, leitura = resultado or (None, None)
        if self._modo == "dongle":
            self._acordado = acordado
        # se a conexão mudou no meio da pergunta, a resposta é da anterior
        self.leitura = leitura if leitura and leitura.modo in (self._modo, "bluetooth") else None
        self._atualizar_conexao()
        try:
            self.historico.registrar(self.leitura)
        except OSError:
            pass  # sem gravar, só a estimativa de tempo perde precisão
        self._atualizar_bateria()
        self._proxima()

    def _atualizar_bateria(self):
        pct = self.leitura.porcentagem if self.leitura else None
        self.botao_bateria.set_visible(pct is not None or self._modo == "cabo")
        self.icone_bateria.set_from_icon_name(icone_da_bateria(self._modo, pct))
        self.texto_bateria.set_label(f"{pct}%" if pct is not None else t("No cabo"))
        self.paginas["bateria"].atualizar(self._modo, self._acordado, self.leitura, self.historico)

    def _atualizar_conexao(self):
        aviso = None
        if self._modo == "cabo":
            texto = t("Cabo USB")
        elif self.leitura and self.leitura.modo == "bluetooth":
            texto, aviso = t("Bluetooth"), t("No Bluetooth: para mudar algo, use o cabo ou o dongle")
        elif self._modo == "dongle":
            texto = t("Dongle 2.4 GHz")
            if self._acordado is False:
                aviso = t("Dongle conectado, teclado dormindo ou desligado: aperte uma tecla")
        else:
            texto, aviso = t("Desconectado"), t("Desconectado: ligue o cabo USB ou o dongle")
        self.conexao.set_label(texto)
        if aviso:
            self.aviso.set_title(aviso)
        self.aviso.set_revealed(aviso is not None)

    def _salvar_prefs(self):
        """A mudança já vale na tela; se não der para gravar, avisa em vez de quebrar."""
        try:
            self.prefs.salvar()
        except OSError as e:
            self.avisar(t("Não consegui salvar a preferência: {erro}", erro=e))

    def _menu(self):
        idiomas = Gio.Menu()
        for codigo, nome in i18n.IDIOMAS.items():
            idiomas.append(nome, f"win.idioma::{codigo}")
        acao = Gio.SimpleAction.new_stateful("idioma", GLib.VariantType.new("s"),
                                             GLib.Variant.new_string(i18n.ativo()))
        acao.connect("activate", self._trocar_idioma)
        self.add_action(acao)
        for nome, funcao in (("restaurar", self._confirmar_restaurar), ("renomear-perfil", self._renomear_perfil),
                             ("apagar-perfil", self._apagar_perfil)):
            a = Gio.SimpleAction.new(nome, None)
            a.connect("activate", lambda *_x, f=funcao: f())
            self.add_action(a)
        menu = Gio.Menu()
        menu.append_submenu(t("Idioma"), idiomas)
        menu.append(t("Restaurar padrão"), "win.restaurar")
        return Gtk.MenuButton(icon_name="open-menu-symbolic", menu_model=menu, tooltip_text=t("Menu"))

    def _trocar_idioma(self, acao, valor):
        acao.set_state(valor)
        self.prefs.idioma = valor.get_string()
        self._salvar_prefs()
        self.avisar(t("Reinicie o programa para trocar o idioma."))

    def _atualizar_botao_tema(self):
        icone, dica = PROXIMO_TEMA[self._proximo_tema()]
        self.botao_tema.set_icon_name(icone)
        self.botao_tema.set_tooltip_text(t(dica))

    def _proximo_tema(self):
        return TEMAS[(TEMAS.index(self.prefs.tema) + 1) % len(TEMAS)]

    def _alternar_tema(self):
        self.prefs.tema = self._proximo_tema()
        if self.tema:
            self.tema.aplicar(self.prefs.tema)
        self._salvar_prefs()
        self._atualizar_botao_tema()
        for kb in self.teclados():
            kb.tema = self.prefs.tema
            kb.queue_draw()

    def _confirmar_restaurar(self):
        d = Adw.AlertDialog(heading=t("Restaurar o padrão de fábrica?"),
                            body=t("Apaga do teclado a luz, as cores, as teclas remapeadas e os ajustes. Os perfis continuam salvos no computador."))
        d.add_response("cancelar", t("Cancelar"))
        d.add_response("restaurar", t("Restaurar"))
        d.set_response_appearance("restaurar", Adw.ResponseAppearance.DESTRUCTIVE)

        def resposta(_d, r):
            if r == "restaurar":
                self.executar(restaurar, t("Teclado restaurado"), lambda _e: self._recarregar())

        def restaurar():
            S.restaurar(self.estado)
            self.perfis.indice = None

        d.connect("response", resposta)
        d.present(self)

    def _fechando(self, *_):
        for p in self.paginas.values():
            p.ao_sair()
        GLib.source_remove(self._fonte)
        return False
