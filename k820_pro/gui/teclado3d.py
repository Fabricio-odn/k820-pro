"""O teclado em 3D da prévia: gira com o mouse e mostra a luz de cada tecla.

Tem os mesmos atributos do desenho plano (cores, versao, tema) e se atualiza com
queue_draw(). Se o OpenGL não estiver disponível, chama `ao_falhar`.
"""
import ctypes
import time

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gdk, GLib, Gtk  # noqa: E402

from ..i18n import t  # noqa: E402
from ..layout import TECLAS  # noqa: E402
from . import gl as G  # noqa: E402
from . import modelo3d as M  # noqa: E402
from . import shaders3d as S  # noqa: E402
from .legendas3d import legendas, visor  # noqa: E402
from .versoes import VERSOES, cor_da_tecla  # noqa: E402

CORPO_NEUTRO = {"escuro": (0x1E, 0x1F, 0x22), "claro": (0xD6, 0xD7, 0xDC)}
LADO_SOMBRA, LADO_ALTURAS, LADO_LUZES = 2048, (1280, 536), (320, 134)
AMOSTRAGEM = 2          # desenha com o dobro do tamanho e reduz, para suavizar as bordas
GRAUS = 0.0087          # radianos por pixel arrastado
PASSO_TECLA = 0.12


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
            malha3 = ("pos", "normal", "dados")
            self._prog = gl.programa(cabeca + S.VERTICE, cabeca + S.FRAGMENTO, malha3)
            self._prog_fundo = gl.programa(cabeca + S.VERTICE_FUNDO, cabeca + S.FRAGMENTO_FUNDO, malha3)
            self._prog_luzes = gl.programa(cabeca + S.VERTICE_LUZES, cabeca + S.FRAGMENTO_LUZES,
                                           ("pos", "local", "meia", "id"))
            self._prog_tela = gl.programa(cabeca + S.VERTICE_TELA, cabeca + S.FRAGMENTO_TELA, ("pos",))
        except G.ErroGL as e:
            return self._falhar(str(e))
        malha, dec = M.construir(), M.decalques()
        self._n_indices, self._n_dec = len(malha.indices), len(dec) // 8
        self._malha = gl.malha(malha.vertices, (3, 3, 2), malha.indices)
        self._decalques = gl.malha(dec, (3, 2, 2, 1))
        self._quadro = gl.malha(M.array("f", (-1, -1, 3, -1, -1, 3)), (2,))
        self._paleta = gl.textura(G.NEAREST, G.NEAREST)
        self._legendas = gl.textura(G.LINEAR_MIPMAP_LINEAR, G.LINEAR)
        self._visor = gl.textura(G.LINEAR_MIPMAP_LINEAR, G.LINEAR)
        self._alvo, self._minuto = None, None
        self._gl = gl
        gl.ActiveTexture(G.TEXTURE0)
        self._vista_luz = M.matriz_luz()
        self._sombras = self._mapa(gl, LADO_SOMBRA, LADO_SOMBRA, self._vista_luz, 1.0)
        self._alturas = self._mapa(gl, *LADO_ALTURAS, M.matriz_alturas(), 0.0)
        self._luzes = gl.textura(G.LINEAR, G.LINEAR)
        gl.TexImage2D(G.TEXTURE_2D, 0, G.RGBA8, *LADO_LUZES, 0, G.RGBA, G.UNSIGNED_BYTE, None)
        self._fbo_luzes = gl.novo("Framebuffers")
        gl.BindFramebuffer(G.FRAMEBUFFER, self._fbo_luzes)
        gl.FramebufferTexture2D(G.FRAMEBUFFER, G.COLOR_ATTACHMENT0, G.TEXTURE_2D, self._luzes, 0)

    def _mapa(self, gl, w, h, matriz, inclina):
        """Profundidade da malha vista pela luz (sombras) ou de cima (alturas). Feito uma vez só."""
        cor = gl.textura(G.NEAREST, G.NEAREST)
        gl.TexImage2D(G.TEXTURE_2D, 0, G.RGBA8, w, h, 0, G.RGBA, G.UNSIGNED_BYTE, None)
        filtro = G.LINEAR if inclina else G.NEAREST
        fundo = gl.textura(filtro, filtro)
        gl.TexImage2D(G.TEXTURE_2D, 0, G.DEPTH_COMPONENT24, w, h, 0, G.DEPTH_COMPONENT, G.UNSIGNED_INT, None)
        if inclina:
            gl.TexParameteri(G.TEXTURE_2D, G.TEXTURE_COMPARE_MODE, G.COMPARE_REF_TO_TEXTURE)
            gl.TexParameteri(G.TEXTURE_2D, G.TEXTURE_COMPARE_FUNC, G.LEQUAL)
        fbo = gl.novo("Framebuffers")
        gl.BindFramebuffer(G.FRAMEBUFFER, fbo)
        gl.FramebufferTexture2D(G.FRAMEBUFFER, G.COLOR_ATTACHMENT0, G.TEXTURE_2D, cor, 0)
        gl.FramebufferTexture2D(G.FRAMEBUFFER, G.DEPTH_ATTACHMENT, G.TEXTURE_2D, fundo, 0)
        gl.Viewport(0, 0, w, h)
        gl.Enable(G.DEPTH_TEST)
        gl.Disable(G.BLEND)
        gl.Disable(G.CULL_FACE)
        gl.DepthMask(1)
        gl.Clear(G.COLOR_BUFFER_BIT | G.DEPTH_BUFFER_BIT)
        p = self._prog_fundo
        gl.UseProgram(p)
        gl.UniformMatrix4fv(gl.GetUniformLocation(p, b"mvp"), 1, 0, matriz.buffer_info()[0])
        gl.Uniform1f(gl.GetUniformLocation(p, b"inclina"), inclina)
        gl.BindVertexArray(self._malha[0])
        gl.DrawElements(G.TRIANGLES, self._n_indices, G.UNSIGNED_INT, None)
        gl.BindVertexArray(0)
        gl.apagar("Framebuffers", fbo)
        gl.apagar("Textures", cor)
        return fundo

    def _soltar(self, _area):
        gl, self._gl = self._gl, None
        if gl is None:
            return
        self.make_current()
        for vao, buffers in (self._malha, self._decalques, self._quadro):
            gl.apagar("VertexArrays", vao)
            for b in buffers:
                gl.apagar("Buffers", b)
        for prog in (self._prog, self._prog_fundo, self._prog_luzes, self._prog_tela):
            gl.DeleteProgram(prog)
        for tex in (self._paleta, self._legendas, self._visor, self._sombras, self._alturas, self._luzes):
            gl.apagar("Textures", tex)
        gl.apagar("Framebuffers", self._fbo_luzes)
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
        extras = (corpo, (0x18, 0x19, 0x1B), (6, 6, 8), (0x0C, 0x0C, 0x0E), (0xD8, 0xDA, 0xDE), (0x90, 0x90, 0x96), (0, 0, 0))
        pares = [cor_da_tecla(self.versao, tec.nome) for tec in TECLAS]
        dados = bytearray()
        for linha in ([p[0] for p in pares] + list(extras),
                      [self.cores.get(tec.nome, (0, 0, 0)) for tec in TECLAS] + [(0, 0, 0)] * len(extras),
                      [p[1] for p in pares] + [(0xE8, 0xF0, 0xFF)] * len(extras)):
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
        self._mandar_superficie(gl, self._legendas, legendas(), G.R8, G.RED, 1)
        self._mandar_superficie(gl, self._visor, visor(hora), G.RGBA8, G.RGBA, 4)

    def _mandar_superficie(self, gl, textura, sup, interno, formato, bytes_por_pixel):
        dados = sup.get_data()
        gl.BindTexture(G.TEXTURE_2D, textura)
        gl.PixelStorei(G.UNPACK_ALIGNMENT, 4)
        gl.PixelStorei(G.UNPACK_ROW_LENGTH, sup.get_stride() // bytes_por_pixel)
        gl.TexImage2D(G.TEXTURE_2D, 0, interno, sup.get_width(), sup.get_height(), 0, formato, G.UNSIGNED_BYTE,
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
        self._desenhar_luzes(gl)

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
        gl.Uniform3f(gl.GetUniformLocation(p, b"dir_luz"), *M.LUZ)
        gl.Uniform2f(gl.GetUniformLocation(p, b"tamanho"), *self._alvo)
        gl.Uniform1f(gl.GetUniformLocation(p, b"claro"), 1.0 if self.tema == "claro" else 0.0)
        gl.UniformMatrix4fv(gl.GetUniformLocation(p, b"vista_luz"), 1, 0, self._vista_luz.buffer_info()[0])
        for i, (nome, tex) in enumerate((("paleta", self._paleta), ("legendas", self._legendas), ("visor", self._visor),
                                         ("alturas", self._alturas), ("luzes", self._luzes), ("sombras", self._sombras))):
            self._textura(gl, p, nome, i, tex)
        gl.Enable(G.BLEND)
        gl.BlendFunc(G.ONE, G.ONE_MINUS_SRC_ALPHA)
        gl.BindVertexArray(self._malha[0])
        gl.DrawElements(G.TRIANGLES, self._n_indices, G.UNSIGNED_INT, None)

    def _desenhar_luzes(self, gl):
        """O mapa, visto de cima, da luz que cada tecla espalha em volta."""
        gl.BindFramebuffer(G.FRAMEBUFFER, self._fbo_luzes)
        gl.Viewport(0, 0, *LADO_LUZES)
        gl.Disable(G.DEPTH_TEST)
        gl.Enable(G.BLEND)
        gl.BlendFunc(G.ONE, G.ONE)
        gl.ClearColor(0, 0, 0, 1)
        gl.Clear(G.COLOR_BUFFER_BIT)
        gl.UseProgram(self._prog_luzes)
        self._textura(gl, self._prog_luzes, "paleta", 0, self._paleta)
        gl.BindVertexArray(self._decalques[0])
        gl.DrawArrays(G.TRIANGLES, 0, self._n_dec)
        gl.BindVertexArray(0)
