"""O pouco de OpenGL que o teclado 3D usa, pela libepoxy (que já vem com o GTK 4).

Evita depender do PyOpenGL. Cada função da libepoxy é um ponteiro exportado como
epoxy_glNome; os tipos abaixo dizem como chamá-lo.
"""
import ctypes
from ctypes import c_char_p, c_float, c_int, c_ssize_t, c_ubyte, c_uint, c_void_p

VERTEX_SHADER, FRAGMENT_SHADER = 0x8B31, 0x8B30
COMPILE_STATUS, LINK_STATUS = 0x8B81, 0x8B82
ARRAY_BUFFER, ELEMENT_ARRAY_BUFFER, STATIC_DRAW = 0x8892, 0x8893, 0x88E4
TRIANGLES, FLOAT, UNSIGNED_INT, UNSIGNED_BYTE = 0x0004, 0x1406, 0x1405, 0x1401
TEXTURE_2D, TEXTURE0, RGBA, RGBA8, R8, RED = 0x0DE1, 0x84C0, 0x1908, 0x8058, 0x8229, 0x1903
TEXTURE_MIN_FILTER, TEXTURE_MAG_FILTER = 0x2801, 0x2800
TEXTURE_WRAP_S, TEXTURE_WRAP_T, CLAMP_TO_EDGE = 0x2802, 0x2803, 0x812F
NEAREST, LINEAR, LINEAR_MIPMAP_LINEAR = 0x2600, 0x2601, 0x2703
UNPACK_ALIGNMENT, UNPACK_ROW_LENGTH = 0x0CF5, 0x0CF2
FRAMEBUFFER, RENDERBUFFER, COLOR_ATTACHMENT0 = 0x8D40, 0x8D41, 0x8CE0
DEPTH_ATTACHMENT, DEPTH_COMPONENT24, FRAMEBUFFER_COMPLETE = 0x8D00, 0x81A6, 0x8CD5
FRAMEBUFFER_BINDING, MAX_TEXTURE_SIZE = 0x8CA6, 0x0D33
DEPTH_TEST, BLEND, CULL_FACE = 0x0B71, 0x0BE2, 0x0B44
ONE, ONE_MINUS_SRC_ALPHA = 1, 0x0303
DEPTH_COMPONENT, LEQUAL = 0x1902, 0x0203
TEXTURE_COMPARE_MODE, TEXTURE_COMPARE_FUNC, COMPARE_REF_TO_TEXTURE = 0x884C, 0x884D, 0x884E
COLOR_BUFFER_BIT, DEPTH_BUFFER_BIT = 0x4000, 0x0100

_U, _I, _F, _P = c_uint, c_int, c_float, c_void_p
_ASSINATURAS = {
    "CreateShader": (_U, _U), "ShaderSource": (None, _U, _I, _P, _P), "CompileShader": (None, _U),
    "GetShaderiv": (None, _U, _U, _P), "GetShaderInfoLog": (None, _U, _I, _P, _P), "DeleteShader": (None, _U),
    "CreateProgram": (_U,), "AttachShader": (None, _U, _U), "BindAttribLocation": (None, _U, _U, c_char_p),
    "LinkProgram": (None, _U), "GetProgramiv": (None, _U, _U, _P), "GetProgramInfoLog": (None, _U, _I, _P, _P),
    "UseProgram": (None, _U), "DeleteProgram": (None, _U), "GetUniformLocation": (_I, _U, c_char_p),
    "Uniform1i": (None, _I, _I), "Uniform1f": (None, _I, _F),
    "Uniform2f": (None, _I, _F, _F), "Uniform3f": (None, _I, _F, _F, _F),
    "Uniform4f": (None, _I, _F, _F, _F, _F), "UniformMatrix4fv": (None, _I, _I, c_ubyte, _P),
    "GenVertexArrays": (None, _I, _P), "BindVertexArray": (None, _U), "DeleteVertexArrays": (None, _I, _P),
    "GenBuffers": (None, _I, _P), "BindBuffer": (None, _U, _U), "DeleteBuffers": (None, _I, _P),
    "BufferData": (None, _U, c_ssize_t, _P, _U), "EnableVertexAttribArray": (None, _U),
    "VertexAttribPointer": (None, _U, _I, _U, c_ubyte, _I, _P),
    "GenTextures": (None, _I, _P), "BindTexture": (None, _U, _U), "DeleteTextures": (None, _I, _P),
    "ActiveTexture": (None, _U), "TexParameteri": (None, _U, _U, _I), "PixelStorei": (None, _U, _I),
    "TexImage2D": (None, _U, _I, _I, _I, _I, _I, _U, _U, _P), "GenerateMipmap": (None, _U),
    "GenFramebuffers": (None, _I, _P), "BindFramebuffer": (None, _U, _U), "DeleteFramebuffers": (None, _I, _P),
    "FramebufferTexture2D": (None, _U, _U, _U, _U, _I), "CheckFramebufferStatus": (_U, _U),
    "GenRenderbuffers": (None, _I, _P), "BindRenderbuffer": (None, _U, _U), "DeleteRenderbuffers": (None, _I, _P),
    "RenderbufferStorage": (None, _U, _U, _I, _I), "FramebufferRenderbuffer": (None, _U, _U, _U, _U),
    "GetIntegerv": (None, _U, _P), "Viewport": (None, _I, _I, _I, _I), "Enable": (None, _U), "Disable": (None, _U),
    "BlendFunc": (None, _U, _U), "DepthMask": (None, c_ubyte), "ClearColor": (None, _F, _F, _F, _F),
    "Clear": (None, _U), "DrawArrays": (None, _U, _I, _I), "DrawElements": (None, _U, _I, _U, _P),
}


class ErroGL(RuntimeError):
    pass


def cabecalho(contexto):
    """Primeiras linhas dos shaders, conforme o contexto seja OpenGL ES ou OpenGL."""
    if contexto.get_use_es():
        return "#version 300 es\nprecision highp float;\nprecision highp int;\nprecision highp sampler2DShadow;\n"
    return "#version 150\n"


class GL:
    """gl.CreateShader(...) etc. Só vale com um contexto OpenGL ativo."""

    def __init__(self):
        try:
            lib = ctypes.CDLL("libepoxy.so.0")
            for nome, (retorno, *argumentos) in _ASSINATURAS.items():
                endereco = c_void_p.in_dll(lib, "epoxy_gl" + nome).value
                setattr(self, nome, ctypes.CFUNCTYPE(retorno, *argumentos)(endereco))
        except (OSError, ValueError) as e:
            raise ErroGL(f"libepoxy: {e}") from None

    def novo(self, tipo):
        """Cria um objeto: novo("Textures"), novo("Buffers")…"""
        n = c_uint()
        getattr(self, "Gen" + tipo)(1, ctypes.byref(n))
        return n.value

    def apagar(self, tipo, n):
        getattr(self, "Delete" + tipo)(1, ctypes.byref(c_uint(n)))

    def inteiro(self, nome):
        n = c_int()
        self.GetIntegerv(nome, ctypes.byref(n))
        return n.value

    def _conferir(self, objeto, consulta, situacao, registro):
        ok = c_int()
        consulta(objeto, situacao, ctypes.byref(ok))
        if not ok.value:
            texto = ctypes.create_string_buffer(2048)
            registro(objeto, len(texto), None, texto)
            raise ErroGL(texto.value.decode(errors="replace").strip())

    def programa(self, vertice, fragmento, atributos):
        prog = self.CreateProgram()
        for tipo, fonte in ((VERTEX_SHADER, vertice), (FRAGMENT_SHADER, fragmento)):
            s = self.CreateShader(tipo)
            self.ShaderSource(s, 1, ctypes.byref(c_char_p(fonte.encode())), None)
            self.CompileShader(s)
            self._conferir(s, self.GetShaderiv, COMPILE_STATUS, self.GetShaderInfoLog)
            self.AttachShader(prog, s)
            self.DeleteShader(s)
        for i, nome in enumerate(atributos):
            self.BindAttribLocation(prog, i, nome.encode())
        self.LinkProgram(prog)
        self._conferir(prog, self.GetProgramiv, LINK_STATUS, self.GetProgramInfoLog)
        return prog

    def malha(self, vertices, tamanhos, indices=None):
        """VAO com os floats intercalados; tamanhos = componentes de cada atributo."""
        vao = self.novo("VertexArrays")
        self.BindVertexArray(vao)
        buffers = [self.novo("Buffers")]
        self.BindBuffer(ARRAY_BUFFER, buffers[0])
        self._dados(ARRAY_BUFFER, vertices)
        passo, desloc = sum(tamanhos) * 4, 0
        for i, n in enumerate(tamanhos):
            self.EnableVertexAttribArray(i)
            self.VertexAttribPointer(i, n, FLOAT, 0, passo, desloc)
            desloc += n * 4
        if indices is not None:
            buffers.append(self.novo("Buffers"))
            self.BindBuffer(ELEMENT_ARRAY_BUFFER, buffers[1])
            self._dados(ELEMENT_ARRAY_BUFFER, indices)
        self.BindVertexArray(0)
        return vao, buffers

    def _dados(self, alvo, dados):
        endereco, n = dados.buffer_info()
        self.BufferData(alvo, n * dados.itemsize, endereco, STATIC_DRAW)

    def textura(self, filtro_menor, filtro_maior):
        n = self.novo("Textures")
        self.BindTexture(TEXTURE_2D, n)
        for nome, valor in ((TEXTURE_MIN_FILTER, filtro_menor), (TEXTURE_MAG_FILTER, filtro_maior),
                            (TEXTURE_WRAP_S, CLAMP_TO_EDGE), (TEXTURE_WRAP_T, CLAMP_TO_EDGE)):
            self.TexParameteri(TEXTURE_2D, nome, valor)
        return n
