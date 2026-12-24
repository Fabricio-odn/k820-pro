"""Geometria do AK820 Pro em 3D e a câmera que gira em volta. Sem GTK nem OpenGL.

Unidade: o pixel do desenho do software oficial (37,7 = uma tecla de 19,05 mm). x vai
para a direita, y para cima e z para quem digita. A posição das teclas vem do layout; o
corpo segue a medida anunciada (324 × 136 × 40 mm) e o resto (altura e curva das teclas,
botão, tela e luzes) foi aproximado por fotos.
"""
import math
from array import array

from ..layout import TECLAS

# materiais: 0 a 80 são as teclas, na ordem de TECLAS
CORPO, BOTAO, TELA, LUZES, ARO, CHAPA, MESA = range(len(TECLAS), len(TECLAS) + 7)
MATERIAIS = len(TECLAS) + 7

FOLGA_BASE = 4          # a base da tecla passa do desenho oficial, que mostra só o topo
FOLGA_MOLDURA = 5.6     # do desenho da tecla até a borda do recorte da moldura
CORPO_X = (80.0, 720.0)
CORPO_Z = (6.0, 274.0)
CORPO_ALTURA = 24.0     # na frente; atrás é maior, porque o teclado é inclinado
INCLINACAO = math.radians(6)
CHAPA_Y = -8.0
BASE_Y = -4.5           # onde começa a tecla, um pouco abaixo da moldura
CENTRO = ((CORPO_X[0] + CORPO_X[1]) / 2, -8.0, (CORPO_Z[0] + CORPO_Z[1]) / 2)
MEIA_Z = (CORPO_Z[1] - CORPO_Z[0]) / 2
MESA_Y = -CORPO_ALTURA * math.cos(INCLINACAO) - MEIA_Z * math.sin(INCLINACAO)
BOTAO_CENTRO, BOTAO_RAIO, BOTAO_ALTURA = (691.0, 37.0), 20.0, 25.0
TELA_RET = (669.0, 181.0, 42.0, 40.0)   # x, z, largura, profundidade
LUZES_POS = ((664.0, 90.0), (664.0, 114.0), (664.0, 139.0))

# altura do topo e inclinação (positiva: o fundo da tecla é mais alto) por fileira, perfil Cherry
PERFIL = {0: (19.5, 1.6), 1: (19.5, 1.6), 2: (17, 1.0), 3: (15.5, -0.3), 4: (15.5, -1.6), 5: (15.5, -1.6)}
CANTO = 6               # segmentos por canto arredondado
FLUTUANTES = 8          # por vértice: posição 3, normal 3, material, altura relativa


def inclinar(p):
    """Do sistema do teclado (moldura na horizontal) para o da mesa."""
    c, s = math.cos(INCLINACAO), math.sin(INCLINACAO)
    x, y, z = p
    return x, c * y - s * (z - CENTRO[2]), CENTRO[2] + s * y + c * (z - CENTRO[2])


class Malha:
    def __init__(self):
        self.vertices = array("f")
        self.indices = array("I")

    def vertice(self, p, n, material, h=1.0):
        c = math.sqrt(n[0] ** 2 + n[1] ** 2 + n[2] ** 2) or 1.0
        self.vertices.extend((*p, n[0] / c, n[1] / c, n[2] / c, material, h))
        return len(self.vertices) // FLUTUANTES - 1

    def costurar(self, a, b):
        """Liga dois anéis de mesmo tamanho, `a` embaixo (ou fora) e `b` em cima (ou dentro)."""
        n = len(a)
        for i in range(n):
            j = (i + 1) % n
            self.indices.extend((a[i], b[i], b[j], a[i], b[j], a[j]))

    def tampar(self, anel, centro):
        for i in range(len(anel)):
            self.indices.extend((anel[i], centro, anel[(i + 1) % len(anel)]))

    def quadro(self, pontos, normal, material):
        a, b, c, d = (self.vertice(p, normal, material) for p in pontos)
        self.indices.extend((a, b, c, a, c, d))


def contorno(cx, cz, larg, prof, raio, segmentos=CANTO):
    """Pontos (x, z) e direção para fora de um retângulo de cantos arredondados."""
    raio = min(raio, larg / 2, prof / 2)
    pontos = []
    for quadrante, (sx, sz) in enumerate(((1, 1), (-1, 1), (-1, -1), (1, -1))):
        ox, oz = cx + sx * (larg / 2 - raio), cz + sz * (prof / 2 - raio)
        for i in range(segmentos + 1):
            a = (quadrante + i / segmentos) * math.pi / 2
            dx, dz = math.cos(a), math.sin(a)
            pontos.append((ox + dx * raio, oz + dz * raio, dx, dz))
    return pontos


def _anel(malha, material, pontos, altura, subida, h):
    """`altura` é número ou função (x, z); `subida` é o quanto a normal aponta para cima (0 a 1)."""
    fora = math.sqrt(max(0.0, 1 - subida * subida))
    y = altura if callable(altura) else lambda _x, _z: altura
    return [malha.vertice((x, y(x, z), z), (dx * fora, subida, dz * fora), material, h)
            for x, z, dx, dz in pontos]


def _pele(malha, material, aneis, centro, normal, lisos):
    """Superfície lisa por anéis de pontos (x, y, z, altura relativa), com a normal
    tirada da própria forma: a média das direções entre anéis e pontos vizinhos. Nos
    últimos `lisos` anéis (o topo) vale a normal exata, `normal(x, z)`."""
    n, linhas = len(aneis[0]), []
    for r, anel in enumerate(aneis):
        antes, depois = aneis[max(0, r - 1)], aneis[min(len(aneis) - 1, r + 1)]
        linha = []
        for i, (x, y, z, h) in enumerate(anel):
            p, q = anel[i - 1], anel[(i + 1) % n]
            ux, uy, uz = q[0] - p[0], q[1] - p[1], q[2] - p[2]
            a, b = antes[i], depois[i]
            vx, vy, vz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
            nm = normal(x, z) if r >= len(aneis) - lisos else (vy * uz - vz * uy, vz * ux - vx * uz, vx * uy - vy * ux)
            linha.append(malha.vertice((x, y, z), nm, material, h))
        if linhas:
            malha.costurar(linhas[-1], linha)
        linhas.append(linha)
    malha.tampar(linhas[-1], malha.vertice(centro, normal(centro[0], centro[2]), material))


def _tecla(malha, i, tec):
    cx, cz = tec.x + tec.largura / 2, tec.y + tec.altura / 2
    larg, prof = tec.largura + 2 * FOLGA_BASE - 0.2, tec.altura + 2 * FOLGA_BASE - 0.2
    topo, inclinacao = PERFIL[tec.linha]
    cz_topo = cz - 2.6                       # o topo recua, e a frente da tecla fica mais comprida
    l_topo, p_topo = larg - 11.5, prof - 8.5
    espaco = tec.nome == "espaco"

    def altura(x, z):
        v = (z - cz_topo) / (p_topo / 2)
        u = max(-1.0, min(1.0, (x - cx) / (l_topo / 2)))
        curva = -1.5 * v * v if espaco else -1.5 * (1 - u * u)
        return topo - inclinacao * v + curva

    def normal(x, z):
        v = (z - cz_topo) / (p_topo / 2)
        u = max(-1.0, min(1.0, (x - cx) / (l_topo / 2)))
        return (0.0 if espaco else -3.0 * u / (l_topo / 2), 1.0,
                (inclinacao + (3.0 * v if espaco else 0.0)) / (p_topo / 2))

    aneis = []
    raio = 1.7                               # da quina de cima
    pe = contorno(cx, cz, larg, prof, 2.6)
    ombro = contorno(cx, cz_topo, l_topo + 1.0, p_topo + 1.0, 5.2)
    for t in (0.0, 0.04, 0.3, 0.6, 0.85, 1.0):
        barriga = 0.7 * math.sin(t * math.pi)      # a lateral é um pouco abaulada
        aneis.append([(a[0] + (b[0] - a[0]) * t + a[2] * barriga,
                       BASE_Y + (altura(b[0], b[1]) - raio - BASE_Y) * t,
                       a[1] + (b[1] - a[1]) * t + a[3] * barriga, t * 0.9) for a, b in zip(pe, ombro)])
    for g in (25, 50, 72, 90):
        r = math.radians(g)
        recuo = raio * (1 - math.cos(r))
        aneis.append([(x - dx * recuo, altura(x, z) - raio * (1 - math.sin(r)), z - dz * recuo, 1.0)
                      for x, z, dx, dz in ombro])
    ultimo = contorno(cx, cz_topo, l_topo + 1.0 - 2 * raio, p_topo + 1.0 - 2 * raio, 5.2 - raio)
    for f in (0.9, 0.7, 0.45, 0.2):
        aneis.append([(cx + (x - cx) * f, altura(cx + (x - cx) * f, cz_topo + (z - cz_topo) * f),
                       cz_topo + (z - cz_topo) * f, 1.0) for x, z, _dx, _dz in ultimo])
    _pele(malha, i, aneis, (cx, altura(cx, cz_topo), cz_topo), normal, 4)
    if tec.nome in ("f", "j"):               # o risco que os dedos procuram
        z = cz_topo + p_topo / 2 - 6
        y = altura(cx, z)
        _bloco(malha, i, contorno(cx, z, 8, 1.6, 0.8, 3), ((0, y - 0.3, 0.0), (0, y + 0.3, 0.3), (0.35, y + 0.65, 0.9)))


def _bloco(malha, material, pontos, camadas, tampa=None):
    """Sólido por anéis: camadas = [(encolhe, y, subida)], de baixo para cima, com tampa plana."""
    cx = sum(p[0] for p in pontos) / len(pontos)
    cz = sum(p[1] for p in pontos) / len(pontos)
    anterior = None
    for encolhe, y, subida in camadas:
        anel = _anel(malha, material, [(x - dx * encolhe, z - dz * encolhe, dx, dz) for x, z, dx, dz in pontos],
                     y, subida, 1.0)
        if anterior:
            malha.costurar(anterior, anel)
        anterior = anel
    if tampa is None:
        tampa = material
    y = camadas[-1][1]
    borda = [malha.vertice(tuple(malha.vertices[k * FLUTUANTES:k * FLUTUANTES + 3]), (0, 1, 0), tampa)
             for k in anterior]
    malha.tampar(borda, malha.vertice((cx, y, cz), (0, 1, 0), tampa))


def recortes():
    """Retângulos (x0, x1, z0, z1) abertos na moldura, um por grupo de teclas."""
    por_nome = {tec.nome: tec for tec in TECLAS}
    grupos = (("esc", "esc"), ("f1", "f4"), ("f5", "f8"), ("f9", "f12"), ("delete", "delete"),
              ("grave", "backspace"), ("tab", "barra_invertida"), ("capslock", "enter"), ("shift_esq", "shift_dir"),
              ("ctrl_esq", "ctrl_dir"), ("home", "pgdn"), ("cima", "cima"), ("esquerda", "direita"))
    f = FOLGA_MOLDURA
    return [(a.x - f, b.x + b.largura + f, a.y - f, b.y + b.altura + f)
            for a, b in ((por_nome[p], por_nome[u]) for p, u in grupos)]


def _moldura(m, x0, x1, z0, z1):
    """Topo da carcaça com os recortes: uma grade nas bordas deles, e as paredes até a chapa."""
    furos = recortes()
    xs = sorted({x0, x1, *(v for f in furos for v in f[:2])})
    zs = sorted({z0, z1, *(v for f in furos for v in f[2:])})

    def aberto(i, j):
        if not (0 <= i < len(xs) - 1 and 0 <= j < len(zs) - 1):
            return False
        x, z = (xs[i] + xs[i + 1]) / 2, (zs[j] + zs[j + 1]) / 2
        return any(a < x < b and c < z < d for a, b, c, d in furos)

    y = CHAPA_Y
    for i in range(len(xs) - 1):
        for j in range(len(zs) - 1):
            a, b, c, d = xs[i], xs[i + 1], zs[j], zs[j + 1]
            if not aberto(i, j):
                m.quadro(((a, 0, c), (a, 0, d), (b, 0, d), (b, 0, c)), (0, 1, 0), CORPO)
                continue
            for lado, normal, (px, pz), (qx, qz) in (((i - 1, j), (1, 0, 0), (a, c), (a, d)),
                                                     ((i + 1, j), (-1, 0, 0), (b, c), (b, d)),
                                                     ((i, j - 1), (0, 0, 1), (a, c), (b, c)),
                                                     ((i, j + 1), (0, 0, -1), (a, d), (b, d))):
                if not aberto(*lado):
                    m.quadro(((px, y, pz), (qx, y, qz), (qx, 0, qz), (px, 0, pz)), normal, CORPO)
    m.quadro(((x0, y, z0), (x0, y, z1), (x1, y, z1), (x1, y, z0)), (0, 1, 0), CHAPA)


def construir():
    """A malha do teclado inteiro."""
    m = Malha()
    cx, cz = CENTRO[0], CENTRO[2]
    corpo = contorno(cx, cz, CORPO_X[1] - CORPO_X[0], CORPO_Z[1] - CORPO_Z[0], 5, 8)

    def chao(_x, z):                         # a mesa, vista do teclado
        return -CORPO_ALTURA - (CORPO_Z[1] - z) * math.tan(INCLINACAO)

    def faixa(encolhe, y, subida):
        return _anel(m, CORPO, [(x - dx * encolhe, z - dz * encolhe, dx, dz) for x, z, dx, dz in corpo], y, subida, 1.0)

    # de baixo para cima: o pé recuado, em cunha, e a moldura reta com as quinas quebradas
    for camadas in (((9, chao, -0.1), (5, -19, -0.1)), ((5, -19, -1.0), (1, -19, -0.95)),
                    ((1, -19, -0.6), (0, -18, 0.0), (0, -1.3, 0.0), (0.35, -0.45, 0.45), (1.2, 0, 0.9))):
        aneis = [faixa(*c) for c in camadas]
        for a, b in zip(aneis, aneis[1:]):
            m.costurar(a, b)
    fora = [m.vertice((x - dx * 1.2, 0, z - dz * 1.2), (0, 1, 0), CORPO) for x, z, dx, dz in corpo]
    x0, x1, z0, z1 = CORPO_X[0] + 5, CORPO_X[1] - 5, CORPO_Z[0] + 5, CORPO_Z[1] - 5
    dentro = [m.vertice((x1 if x > cx else x0, 0, z1 if z > cz else z0), (0, 1, 0), CORPO) for x, z, _dx, _dz in corpo]
    m.costurar(fora, dentro)
    _moldura(m, x0, x1, z0, z1)
    for i, tec in enumerate(TECLAS):
        _tecla(m, i, tec)
    bx, bz = BOTAO_CENTRO
    r, h = BOTAO_RAIO, BOTAO_ALTURA
    volta = contorno(bx, bz, 2 * r, 2 * r, r, 24)
    _bloco(m, BOTAO, volta, ((2, 0, 0.0), (2, 2.5, 0.0), (0.4, 2.6, -0.5), (0, 3.2, 0.0), (0, h - 2.2, 0.0)))
    _bloco(m, ARO, volta, ((0, h - 2.2, 0.0), (0, h - 1.6, 0.25), (1.5, h - 0.1, 0.72), (1.8, h, 0.95)))
    _bloco(m, BOTAO, volta, ((1.8, h, 0.9), (2.1, h + 0.05, 1.0)))
    x, z, larg, prof = TELA_RET
    _bloco(m, TELA, contorno(x + larg / 2, z + prof / 2, larg, prof, 3), ((0, 0, 0.0), (0, 0.5, 0.3), (0.5, 0.9, 0.9)))
    for lx, lz in LUZES_POS:
        _bloco(m, LUZES, contorno(lx, lz, 2.6, 2.6, 1.3, 3), ((0, 0, 0.0), (0.1, 0.1, 0.95)))
    c, s = math.cos(INCLINACAO), math.sin(INCLINACAO)
    cantos = []
    for px, pz in ((-1, -1), (-1, 1), (1, 1), (1, -1)):   # a mesa, desfazendo a inclinação
        dy, dz = MESA_Y, pz * 480
        cantos.append((cx + px * 680, c * dy + s * dz, cz - s * dy + c * dz))
    m.quadro(cantos, (0, c, s), MESA)
    return m


def decalques():
    """Quadriláteros em volta de cada tecla, para o mapa da luz que sai de baixo dela.

    Devolve floats: x, y, z, posição local (2), meia medida da tecla (2) e o índice da tecla.
    """
    v = array("f")
    alcance = 34
    for i, tec in enumerate(TECLAS):
        cx, cz = tec.x + tec.largura / 2, tec.y + tec.altura / 2
        ml, mp = tec.largura / 2 + FOLGA_BASE, tec.altura / 2 + FOLGA_BASE
        cantos = [(sx * (ml + alcance), sz * (mp + alcance)) for sx, sz in ((-1, -1), (-1, 1), (1, 1), (1, -1))]
        for k in (0, 1, 2, 0, 2, 3):
            lx, lz = cantos[k]
            v.extend((cx + lx, 0.0, cz + lz, lx, lz, ml, mp, i))
    return v


LUZ = (-0.52, 1.0, -0.42)       # de onde vem a luz principal: de trás, à esquerda


def _ortogonal(direita, cima, frente, centro, meia_l, meia_a, perto, longe):
    """Matriz (ordem de coluna) de uma vista sem perspectiva; `frente` aponta para quem olha."""
    linhas = []
    for eixo, escala in ((direita, 1 / meia_l), (cima, 1 / meia_a), (frente, -2 / (longe - perto))):
        d = -sum(e * c for e, c in zip(eixo, centro)) * escala
        if escala < 0:
            d += -(longe + perto) / (longe - perto)
        linhas.append([e * escala for e in eixo] + [d])
    linhas.append([0, 0, 0, 1])
    return array("f", [linhas[l][c] for c in range(4) for l in range(4)])


def matriz_luz():
    """Vista a partir da luz, no sistema da mesa, para o mapa de sombras."""
    n = math.sqrt(sum(v * v for v in LUZ))
    f = tuple(v / n for v in LUZ)
    h = math.hypot(f[0], f[2])
    direita = (f[2] / h, 0.0, -f[0] / h)
    cima = (f[1] * direita[2], f[2] * direita[0] - f[0] * direita[2], -f[1] * direita[0])
    return _ortogonal(direita, cima, f, CENTRO, 370, 370, -420, 420)


ALTURAS = (-40.0, 40.0)


def matriz_alturas():
    """Vista de cima, no sistema do teclado: a profundidade vira o mapa de alturas."""
    return _ortogonal((1, 0, 0), (0, 0, 1), (0, 1, 0), (CENTRO[0], 0, CENTRO[2]),
                      (CORPO_X[1] - CORPO_X[0]) / 2, MEIA_Z, -ALTURAS[1], -ALTURAS[0])


class Camera:
    """Gira em volta do teclado; a distância se ajusta para ele caber inteiro."""
    PADRAO = (-0.16, 0.80)               # giro e elevação, em radianos
    ELEVACAO = (0.12, math.pi / 2)
    ABERTURA = math.radians(24)

    def __init__(self):
        self.giro, self.elevacao = self.PADRAO

    def girar(self, dx, dy):
        self.giro = math.remainder(self.giro + dx, 2 * math.pi)
        self.elevacao = min(self.ELEVACAO[1], max(self.ELEVACAO[0], self.elevacao + dy))

    def voltar(self):
        self.giro, self.elevacao = self.PADRAO

    def _eixos(self):
        cg, sg = math.cos(self.giro), math.sin(self.giro)
        ce, se = math.cos(self.elevacao), math.sin(self.elevacao)
        direita = (cg, 0.0, -sg)
        frente = (sg * ce, se, cg * ce)       # do teclado para a câmera
        cima = (-sg * se, ce, -cg * se)
        return direita, cima, frente

    def distancia(self, proporcao, folga=1.08):
        direita, cima, frente = self._eixos()
        tv = math.tan(self.ABERTURA / 2)
        th = tv * proporcao
        d = 0.0
        for x in CORPO_X:
            for z in CORPO_Z:
                for y in (-CORPO_ALTURA, BOTAO_ALTURA):
                    p = tuple(a - b for a, b in zip(inclinar((x, y, z)), CENTRO))
                    px, py, pz = (sum(a * b for a, b in zip(p, e)) for e in (direita, cima, frente))
                    d = max(d, pz + abs(px) * folga / th, pz + abs(py) * folga / tv)
        return d

    def matriz(self, proporcao):
        """(projeção × vista em ordem de coluna, posição da câmera)."""
        direita, cima, frente = self._eixos()
        d = self.distancia(proporcao)
        olho = tuple(c + f * d for c, f in zip(CENTRO, frente))
        f = 1 / math.tan(self.ABERTURA / 2)
        perto, longe = max(10.0, d - 500), d + 500
        a, b = (longe + perto) / (perto - longe), 2 * longe * perto / (perto - longe)
        t = [-sum(e * o for e, o in zip(eixo, olho)) for eixo in (direita, cima, frente)]
        linhas = ([f / proporcao * v for v in (*direita, t[0])],
                  [f * v for v in (*cima, t[1])],
                  [a * v for v in frente] + [a * t[2] + b],
                  [-v for v in (*frente, t[2])])
        return array("f", [linhas[l][c] for c in range(4) for l in range(4)]), olho
