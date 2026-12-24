"""O teclado em 3D da prévia: gira com o mouse e mostra a luz de cada tecla.

Tem os mesmos atributos do desenho plano (cores, versao, tema) e se atualiza com
queue_draw(). Se o OpenGL não estiver disponível, chama `ao_falhar`.
"""
import ctypes
import time

import cairo
import gi

gi.require_version("Gtk", "4.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Gdk, GLib, Gtk, Pango, PangoCairo  # noqa: E402

from ..i18n import t  # noqa: E402
from ..layout import TECLAS  # noqa: E402
from . import gl as G  # noqa: E402
from . import modelo3d as M  # noqa: E402
from .teclado import rotulo  # noqa: E402
from .versoes import VERSOES, cor_da_tecla  # noqa: E402

CORPO_NEUTRO = {"escuro": (0x34, 0x35, 0x3A), "claro": (0xD6, 0xD7, 0xDC)}
METAL = (0xA4, 0xA6, 0xAC)
AMOSTRAGEM = 2          # desenha com o dobro do tamanho e reduz, para suavizar as bordas
ESCALA_LEGENDA = 3      # pixels da textura das legendas por unidade do modelo
GRAUS = 0.0087          # radianos por pixel arrastado
PASSO_TECLA = 0.12

_COMUM = """
uniform sampler2D paleta;
vec4 material(float i, int linha) { return texelFetch(paleta, ivec2(int(i + 0.5), linha), 0); }
"""

_VERTICE = """
in vec3 pos; in vec3 normal; in vec2 dados;
uniform mat4 mvp;
out vec3 v_pos; out vec3 v_normal; out float v_altura; flat out float v_id;
void main() {
    v_pos = pos; v_normal = normal; v_id = dados.x; v_altura = dados.y;
    gl_Position = mvp * vec4(pos, 1.0);
}
"""

# paleta: linha 0 = cor do material, 1 = luz da tecla, 2 = cor da legenda
_FRAGMENTO = _COMUM + """
in vec3 v_pos; in vec3 v_normal; in float v_altura; flat in float v_id;
uniform sampler2D legendas;
uniform vec3 olho;
uniform vec4 area;      // x, z, largura e profundidade cobertos pelas legendas
uniform vec3 especiais; // índices do corpo, do botão e da tela
out vec4 saida;
void main() {
    vec3 n = normalize(v_normal);
    vec3 v = normalize(olho - v_pos);
    vec3 base = pow(material(v_id, 0).rgb, vec3(2.2));
    vec3 luz = pow(material(v_id, 1).rgb, vec3(2.2));
    bool tecla = v_id < especiais.x - 0.5;
    bool botao = abs(v_id - especiais.y) < 0.5;
    bool tela = abs(v_id - especiais.z) < 0.5;

    float topo = smoothstep(0.80, 0.95, n.y);
    float legenda = 0.0;
    if (tecla || tela) {
        legenda = texture(legendas, (v_pos.xz - area.xy) / area.zw).r * topo;
        vec3 tinta = pow(material(v_id, 2).rgb, vec3(2.2));
        base = mix(base, tinta, legenda);
    }

    vec3 l1 = normalize(vec3(-0.45, 1.0, 0.35));
    vec3 l2 = normalize(vec3(0.8, 0.45, 0.5));
    float brilho = botao ? 60.0 : 28.0;
    float reflexo = botao ? 0.55 : (tela ? 0.35 : 0.09);
    vec3 ceu = mix(vec3(0.16), vec3(0.42), 0.5 + 0.5 * n.y);
    vec3 cor = base * (ceu + 0.72 * max(dot(n, l1), 0.0) + 0.16 * max(dot(n, l2), 0.0));
    cor += reflexo * pow(max(dot(n, normalize(l1 + v)), 0.0), brilho);
    cor += 0.05 * pow(1.0 - max(dot(n, v), 0.0), 3.0);
    if (tecla) {
        // a base da tecla fica na sombra das vizinhas e recebe a luz que sai de baixo dela
        cor *= mix(0.35, 1.0, smoothstep(0.0, 0.8, v_altura));
        float vaza = 1.0 - v_altura;
        cor += luz * (1.5 * vaza * vaza + 0.35 * vaza + 0.05 * topo);
        // legenda clara acende junto; a escura precisa continuar escura para ser lida
        cor += luz * legenda * 0.35 * smoothstep(0.2, 0.7, base.g);
    }
    if (tela) cor += base * legenda * 0.8;
    saida = vec4(pow(clamp(cor, 0.0, 1.0), vec3(1.0 / 2.2)), 1.0);
}
"""

_VERTICE_DECALQUE = """
in vec3 pos; in vec2 local; in vec2 meia; in float id;
uniform mat4 mvp;
out vec2 v_local; out vec2 v_meia; flat out float v_id;
void main() { v_local = local; v_meia = meia; v_id = id; gl_Position = mvp * vec4(pos, 1.0); }
"""

_FRAGMENTO_DECALQUE = _COMUM + """
in vec2 v_local; in vec2 v_meia; flat in float v_id;
uniform float etapa;    // 0 = vão escuro em volta da tecla, 1 = luz
out vec4 saida;
void main() {
    vec2 d = abs(v_local) - v_meia + 3.0;
    float fora = length(max(d, 0.0)) + min(max(d.x, d.y), 0.0) - 3.0;
    if (etapa < 0.5) {
        float a = 1.0 - smoothstep(1.6, 2.4, fora);
        saida = vec4(vec3(0.035) * a, a);
        return;
    }
    vec3 luz = material(v_id, 1).rgb;
    float forca = max(luz.r, max(luz.g, luz.b));
    float a = exp(-max(fora, 0.0) * 0.30) * (1.0 - smoothstep(10.0, 16.0, fora)) * forca * 0.9;
    saida = vec4(luz / max(forca, 0.001) * a, a);
}
"""

_VERTICE_TELA = """
in vec2 pos; out vec2 uv;
void main() { uv = pos * 0.5 + 0.5; gl_Position = vec4(pos, 0.0, 1.0); }
"""
_FRAGMENTO_TELA = """
in vec2 uv; uniform sampler2D imagem; out vec4 saida;
void main() { saida = texture(imagem, uv); }
"""


class Teclado3D(Gtk.GLArea):
    def __init__(self, ao_falhar=None):
        super().__init__(hexpand=True, focusable=True, has_depth_buffer=False,
                         tooltip_text=t("Arraste para girar. Clique duas vezes para voltar à posição inicial."))
        self.cores = {}
        self.versao = VERSOES["neutro"]
        self.tema = "escuro"
        self.camera = M.Camera()
        self.ao_falhar = ao_falhar
        self._gl = None
        self._alvo = None           # (largura, altura) do quadro ampliado
        self._minuto = None
        self.set_required_version(3, 2)
        self.set_cursor(Gdk.Cursor.new_from_name("grab"))
        self.connect("realize", self._preparar)
        self.connect("unrealize", self._soltar)
        self.connect("render", self._renderizar)

        arrasto = Gtk.GestureDrag()
        arrasto.connect("drag-begin", self._comecar_arrasto)
        arrasto.connect("drag-update", self._arrastar)
        arrasto.connect("drag-end", lambda *_: self.set_cursor(Gdk.Cursor.new_from_name("grab")))
        self.add_controller(arrasto)
        clique = Gtk.GestureClick()
        clique.connect("pressed", lambda _g, n, _x, _y: n == 2 and self.voltar())
        self.add_controller(clique)
        teclas = Gtk.EventControllerKey()
        teclas.connect("key-pressed", self._tecla)
        self.add_controller(teclas)

    # movimento -----------------------------------------------------------------------
    def voltar(self):
        self.camera.voltar()
        self.queue_draw()

    def _comecar_arrasto(self, gesto, _x, _y):
        gesto.set_state(Gtk.EventSequenceState.CLAIMED)
        self.grab_focus()
        self.set_cursor(Gdk.Cursor.new_from_name("grabbing"))
        self._ultimo = (0.0, 0.0)

    def _arrastar(self, _gesto, dx, dy):
        ax, ay = self._ultimo
        self._ultimo = (dx, dy)
        self.camera.girar(-(dx - ax) * GRAUS, (dy - ay) * GRAUS)
        self.queue_draw()

    def _tecla(self, _c, tecla, _codigo, _estado):
        passo = {Gdk.KEY_Left: (PASSO_TECLA, 0), Gdk.KEY_Right: (-PASSO_TECLA, 0),
                 Gdk.KEY_Up: (0, -PASSO_TECLA), Gdk.KEY_Down: (0, PASSO_TECLA)}.get(tecla)
        if passo:
            self.camera.girar(*passo)
            self.queue_draw()
        elif tecla == Gdk.KEY_Home:
            self.voltar()
        return bool(passo) or tecla == Gdk.KEY_Home

    # OpenGL --------------------------------------------------------------------------
    def _falhar(self, erro):
        self._gl = None
        if self.ao_falhar:
            GLib.idle_add(lambda: self.ao_falhar(erro) and False)

    def _preparar(self, _area):
        self.make_current()
        if self.get_error():
            return self._falhar(self.get_error().message)
        try:
            gl = G.GL()
            cabeca = G.cabecalho(self.get_context())
            self._prog = gl.programa(cabeca + _VERTICE, cabeca + _FRAGMENTO, ("pos", "normal", "dados"))
            self._prog_dec = gl.programa(cabeca + _VERTICE_DECALQUE, cabeca + _FRAGMENTO_DECALQUE,
                                         ("pos", "local", "meia", "id"))
            self._prog_tela = gl.programa(cabeca + _VERTICE_TELA, cabeca + _FRAGMENTO_TELA, ("pos",))
        except G.ErroGL as e:
            return self._falhar(str(e))
        malha, dec = M.construir(), M.decalques()
        self._n_indices, self._n_dec = len(malha.indices), len(dec) // 8
        self._malha = gl.malha(malha.vertices, (3, 3, 2), malha.indices)
        self._decalques = gl.malha(dec, (3, 2, 2, 1))
        self._quadro = gl.malha(M.array("f", (-1, -1, 3, -1, -1, 3)), (2,))
        self._paleta = gl.textura(G.NEAREST, G.NEAREST)
        self._legendas = gl.textura(G.LINEAR_MIPMAP_LINEAR, G.LINEAR)
        self._alvo, self._minuto = None, None
        self._gl = gl

    def _soltar(self, _area):
        gl, self._gl = self._gl, None
        if gl is None:
            return
        self.make_current()
        for vao, buffers in (self._malha, self._decalques, self._quadro):
            gl.apagar("VertexArrays", vao)
            for b in buffers:
                gl.apagar("Buffers", b)
        for prog in (self._prog, self._prog_dec, self._prog_tela):
            gl.DeleteProgram(prog)
        for tex in (self._paleta, self._legendas):
            gl.apagar("Textures", tex)
        self._soltar_alvo(gl)

    def _soltar_alvo(self, gl):
        if self._alvo:
            gl.apagar("Framebuffers", self._fbo)
            gl.apagar("Textures", self._imagem)
            gl.apagar("Renderbuffers", self._profundidade)
            self._alvo = None

    def _definir_alvo(self, gl, w, h):
        if self._alvo == (w, h):
            return
        self._soltar_alvo(gl)
        self._imagem = gl.textura(G.LINEAR, G.LINEAR)
        gl.TexImage2D(G.TEXTURE_2D, 0, G.RGBA8, w, h, 0, G.RGBA, G.UNSIGNED_BYTE, None)
        self._profundidade = gl.novo("Renderbuffers")
        gl.BindRenderbuffer(G.RENDERBUFFER, self._profundidade)
        gl.RenderbufferStorage(G.RENDERBUFFER, G.DEPTH_COMPONENT24, w, h)
        self._fbo = gl.novo("Framebuffers")
        gl.BindFramebuffer(G.FRAMEBUFFER, self._fbo)
        gl.FramebufferTexture2D(G.FRAMEBUFFER, G.COLOR_ATTACHMENT0, G.TEXTURE_2D, self._imagem, 0)
        gl.FramebufferRenderbuffer(G.FRAMEBUFFER, G.DEPTH_ATTACHMENT, G.RENDERBUFFER, self._profundidade)
        self._alvo = (w, h)
        if gl.CheckFramebufferStatus(G.FRAMEBUFFER) != G.FRAMEBUFFER_COMPLETE:
            raise G.ErroGL("framebuffer incompleto")

    def _mandar_paleta(self, gl):
        corpo = self.versao.corpo or CORPO_NEUTRO[self.tema]
        extras = (corpo, METAL, (6, 6, 8), (0x20, 0x20, 0x22))
        pares = [cor_da_tecla(self.versao, tec.nome) for tec in TECLAS]
        dados = bytearray()
        for linha in ([p[0] for p in pares] + list(extras),
                      [self.cores.get(tec.nome, (0, 0, 0)) for tec in TECLAS] + [(0, 0, 0)] * 4,
                      [p[1] for p in pares] + [(0xE8, 0xF0, 0xFF)] * 4):
            for c in linha:
                dados += bytes((*c, 255))
        gl.BindTexture(G.TEXTURE_2D, self._paleta)
        gl.TexImage2D(G.TEXTURE_2D, 0, G.RGBA8, M.MATERIAIS, 3, 0, G.RGBA, G.UNSIGNED_BYTE,
                      ctypes.addressof(ctypes.c_char.from_buffer(dados)))

    def _mandar_legendas(self, gl):
        """Refaz a textura quando o minuto muda, porque a telinha mostra a hora."""
        hora = time.strftime("%H:%M")
        if hora == self._minuto:
            return
        self._minuto = hora
        sup = legendas(hora)
        dados = sup.get_data()
        gl.BindTexture(G.TEXTURE_2D, self._legendas)
        gl.PixelStorei(G.UNPACK_ALIGNMENT, 4)
        gl.PixelStorei(G.UNPACK_ROW_LENGTH, sup.get_stride())
        gl.TexImage2D(G.TEXTURE_2D, 0, G.R8, sup.get_width(), sup.get_height(), 0, G.RED, G.UNSIGNED_BYTE,
                      ctypes.addressof(ctypes.c_char.from_buffer(dados)))
        gl.PixelStorei(G.UNPACK_ROW_LENGTH, 0)
        gl.GenerateMipmap(G.TEXTURE_2D)

    def _renderizar(self, _area, _contexto):
        gl = self._gl
        if gl is None:
            return True
        destino = gl.inteiro(G.FRAMEBUFFER_BINDING)
        escala = self.get_scale_factor()
        w, h = max(1, self.get_width() * escala), max(1, self.get_height() * escala)
        ampliar = AMOSTRAGEM if max(w, h) * AMOSTRAGEM <= gl.inteiro(G.MAX_TEXTURE_SIZE) else 1
        try:
            self._definir_alvo(gl, w * ampliar, h * ampliar)
        except G.ErroGL as e:
            self._falhar(str(e))
            return True
        gl.ActiveTexture(G.TEXTURE0)
        self._mandar_paleta(gl)
        self._mandar_legendas(gl)

        gl.BindFramebuffer(G.FRAMEBUFFER, self._fbo)
        gl.Viewport(0, 0, *self._alvo)
        gl.ClearColor(0, 0, 0, 0)
        gl.DepthMask(1)
        gl.Clear(G.COLOR_BUFFER_BIT | G.DEPTH_BUFFER_BIT)
        gl.Enable(G.DEPTH_TEST)
        gl.Disable(G.CULL_FACE)
        gl.Disable(G.BLEND)
        mvp, olho = self.camera.matriz(w / h)
        self._desenhar_malha(gl, mvp, olho)
        self._desenhar_decalques(gl, mvp)

        gl.BindFramebuffer(G.FRAMEBUFFER, destino)
        gl.Viewport(0, 0, w, h)
        gl.Disable(G.DEPTH_TEST)
        gl.Disable(G.BLEND)
        gl.Clear(G.COLOR_BUFFER_BIT)
        gl.UseProgram(self._prog_tela)
        self._textura(gl, self._prog_tela, "imagem", 0, self._imagem)
        gl.BindVertexArray(self._quadro[0])
        gl.DrawArrays(G.TRIANGLES, 0, 3)
        gl.BindVertexArray(0)
        gl.UseProgram(0)
        return True

    def _textura(self, gl, prog, nome, unidade, textura):
        gl.ActiveTexture(G.TEXTURE0 + unidade)
        gl.BindTexture(G.TEXTURE_2D, textura)
        gl.Uniform1i(gl.GetUniformLocation(prog, nome.encode()), unidade)
        gl.ActiveTexture(G.TEXTURE0)

    def _desenhar_malha(self, gl, mvp, olho):
        p = self._prog
        gl.UseProgram(p)
        gl.UniformMatrix4fv(gl.GetUniformLocation(p, b"mvp"), 1, 0, mvp.buffer_info()[0])
        gl.Uniform3f(gl.GetUniformLocation(p, b"olho"), *olho)
        gl.Uniform4f(gl.GetUniformLocation(p, b"area"), M.CORPO_X[0], M.CORPO_Z[0],
                     M.CORPO_X[1] - M.CORPO_X[0], M.CORPO_Z[1] - M.CORPO_Z[0])
        gl.Uniform3f(gl.GetUniformLocation(p, b"especiais"), M.CORPO, M.BOTAO, M.TELA)
        self._textura(gl, p, "paleta", 0, self._paleta)
        self._textura(gl, p, "legendas", 1, self._legendas)
        gl.BindVertexArray(self._malha[0])
        gl.DrawElements(G.TRIANGLES, self._n_indices, G.UNSIGNED_INT, None)

    def _desenhar_decalques(self, gl, mvp):
        p = self._prog_dec
        gl.UseProgram(p)
        gl.UniformMatrix4fv(gl.GetUniformLocation(p, b"mvp"), 1, 0, mvp.buffer_info()[0])
        self._textura(gl, p, "paleta", 0, self._paleta)
        gl.Enable(G.BLEND)
        gl.BlendFunc(G.ONE, G.ONE_MINUS_SRC_ALPHA)
        gl.DepthMask(0)
        gl.BindVertexArray(self._decalques[0])
        for etapa in (0.0, 1.0):
            gl.Uniform1f(gl.GetUniformLocation(p, b"etapa"), etapa)
            gl.DrawArrays(G.TRIANGLES, 0, self._n_dec)
        gl.DepthMask(1)


def legendas(hora):
    """Superfície A8 vista de cima com o texto das teclas e a telinha (hora e carga)."""
    e = ESCALA_LEGENDA
    sup = cairo.ImageSurface(cairo.FORMAT_A8, int((M.CORPO_X[1] - M.CORPO_X[0]) * e),
                             int((M.CORPO_Z[1] - M.CORPO_Z[0]) * e))
    cr = cairo.Context(sup)
    cr.scale(e, e)
    cr.translate(-M.CORPO_X[0], -M.CORPO_Z[0])

    def escrever(texto, tamanho, cx, cy, maximo):
        camada = PangoCairo.create_layout(cr)
        fonte = Pango.FontDescription.from_string("Sans Semi-Bold")
        fonte.set_absolute_size(tamanho * Pango.SCALE)
        camada.set_font_description(fonte)
        camada.set_text(texto, -1)
        _tinta, caixa = camada.get_extents()
        larg, alt = caixa.width / Pango.SCALE, caixa.height / Pango.SCALE
        f = min(1.0, maximo / larg) if larg else 1.0
        cr.save()
        cr.translate(cx - larg * f / 2, cy - alt * f / 2)
        cr.scale(f, f)
        PangoCairo.show_layout(cr, camada)
        cr.restore()

    for tec in TECLAS:
        texto = rotulo(tec)
        if texto:
            escrever(texto, 11.5 if len(texto) == 1 else 9, tec.x + tec.largura / 2,
                     tec.y + tec.altura / 2 - 1.5, tec.largura - 6)
    x, z, larg, prof = M.TELA_RET
    escrever(hora, 11, x + larg / 2, z + prof / 2, larg - 6)
    sup.flush()
    return sup
