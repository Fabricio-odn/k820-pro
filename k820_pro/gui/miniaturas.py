"""Miniaturas do teclado: uma por efeito (animada) e uma por perfil (parada)."""
import cairo
import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gdk, GLib, Gtk  # noqa: E402

from ..layout import TECLAS  # noqa: E402
from .efeitos import ALT, LARG, X0, Y0, cor_da_tecla  # noqa: E402

QUADROS = 24
PASSO_S = 0.12           # tempo do efeito entre dois quadros
FUNDO = (0x0A, 0x0A, 0x0C)
APAGADA = (0x1E, 0x1E, 0x22)
_cache = {}


def desenhar(cores, largura=248):
    """Textura do teclado visto de cima; cores: {nome: (r, g, b)}."""
    margem = 6
    e = (largura - 2 * margem) / LARG
    altura = round(ALT * e) + 2 * margem
    sup = cairo.ImageSurface(cairo.FORMAT_ARGB32, largura, altura)
    cr = cairo.Context(sup)
    cr.set_source_rgb(*(c / 255 for c in FUNDO))
    cr.paint()
    for tec in TECLAS:
        cor = tuple(max(a, b) for a, b in zip(cores.get(tec.nome, APAGADA), APAGADA))
        cr.set_source_rgb(*(c / 255 for c in cor))
        cr.rectangle(margem + (tec.x - X0) * e, margem + (tec.y - Y0) * e, tec.largura * e + 1, tec.altura * e)
        cr.fill()
    sup.flush()
    return Gdk.MemoryTexture.new(largura, altura, Gdk.MemoryFormat.B8G8R8A8_PREMULTIPLIED,
                                 GLib.Bytes.new(bytes(sup.get_data())), sup.get_stride())


def _cores(il, tempo):
    return {tec.nome: cor_da_tecla(tec, tempo, il.efeito, il.cor, il.arco_iris, il.brilho, il.velocidade, il.direcao)
            for tec in TECLAS}


def quadro(efeito, i):
    """Quadro i do efeito, desenhado na primeira vez que aparece."""
    chave = (efeito, i % QUADROS)
    if chave not in _cache:
        _cache[chave] = desenhar({tec.nome: cor_da_tecla(tec, 0.7 + chave[1] * PASSO_S, efeito, arco_iris=True,
                                                        velocidade=4) for tec in TECLAS}, 208)
    return _cache[chave]


def do_perfil(perfil):
    if perfil.modo == "cores":
        return desenhar({n: tuple(int(c[i:i + 2], 16) for i in (0, 2, 4)) for n, c in perfil.cores.items()}, 104)
    # o instante mais aceso, para o efeito que apaga não virar um retângulo preto
    return desenhar(max((_cores(perfil.luz, 0.7 + i * 0.4) for i in range(6)),
                        key=lambda c: sum(map(sum, c.values()))), 104)


class FaixaEfeitos(Gtk.ScrolledWindow):
    """Os efeitos lado a lado, um marcado por vez. ao_mudar(efeito)."""

    def __init__(self, efeitos, ao_mudar):
        super().__init__(vscrollbar_policy=Gtk.PolicyType.NEVER)
        caixa = Gtk.Box(spacing=10, margin_bottom=14)
        self.botoes, self._figuras, self._i, primeiro = {}, {}, 0, None
        for chave, rotulo in efeitos:
            figura = Gtk.Picture(paintable=quadro(chave, 0), can_shrink=True, content_fit=Gtk.ContentFit.FILL)
            figura.set_size_request(104, 42)
            texto = Gtk.Label(label=rotulo, xalign=0)
            texto.add_css_class("caption")
            dentro = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            dentro.append(figura)
            dentro.append(texto)
            b = Gtk.ToggleButton(child=dentro, group=primeiro)
            b.add_css_class("efeito")
            b.connect("toggled", lambda w, k=chave: w.get_active() and ao_mudar(k))
            primeiro = primeiro or b
            self.botoes[chave], self._figuras[chave] = b, figura
            caixa.append(b)
        self.set_child(caixa)
        roda = Gtk.EventControllerScroll(flags=Gtk.EventControllerScrollFlags.VERTICAL)
        roda.connect("scroll", self._rolar)
        self.add_controller(roda)
        self.connect("map", lambda *_: GLib.timeout_add(100, self._mostrar_marcado))
        GLib.timeout_add(130, self._animar)

    def marcar(self, efeito):
        """Marca o efeito em uso; None desmarca todos (luz por tecla)."""
        for chave, b in self.botoes.items():
            if b.get_active() != (chave == efeito):
                b.set_active(chave == efeito)
        if efeito:
            GLib.idle_add(self._mostrar, self.botoes[efeito])

    def _mostrar(self, botao):
        """Rola a faixa só o bastante para o botão aparecer inteiro."""
        ok, r = botao.compute_bounds(self.get_child().get_child())
        if ok and self.get_mapped():
            self.get_hadjustment().clamp_page(r.get_x() - 40, r.get_x() + r.get_width() + 40)
        return GLib.SOURCE_REMOVE

    def _mostrar_marcado(self):
        for b in self.botoes.values():
            if b.get_active():
                self._mostrar(b)
        return GLib.SOURCE_REMOVE

    def _rolar(self, _c, _dx, dy):
        a = self.get_hadjustment()
        a.set_value(a.get_value() + dy * 90)
        return True

    def _animar(self):
        if self.get_mapped() and self.get_settings().get_property("gtk-enable-animations"):
            self._i += 1
            a = self.get_hadjustment()
            ini, fim = a.get_value(), a.get_value() + a.get_page_size()
            for chave, b in self.botoes.items():
                ok, r = b.compute_bounds(self.get_child())
                if not ok or r.get_x() + r.get_width() > 0 and r.get_x() < fim - ini:
                    self._figuras[chave].set_paintable(quadro(chave, self._i))
        return GLib.SOURCE_CONTINUE
