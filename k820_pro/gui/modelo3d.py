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
CORPO, BOTAO, TELA, LUZES = range(len(TECLAS), len(TECLAS) + 4)
MATERIAIS = len(TECLAS) + 4

FOLGA_BASE = 4          # a base da tecla passa do desenho oficial, que mostra só o topo
CORPO_X = (80.0, 720.0)
CORPO_Z = (6.0, 274.0)
CORPO_ALTURA = 40.0
CENTRO = ((CORPO_X[0] + CORPO_X[1]) / 2, -8.0, (CORPO_Z[0] + CORPO_Z[1]) / 2)
BOTAO_CENTRO, BOTAO_RAIO, BOTAO_ALTURA = (691.0, 37.0), 20.0, 24.0
TELA_RET = (671.0, 183.0, 40.0, 37.0)   # x, z, largura, profundidade
LUZES_POS = ((664.0, 94.0), (664.0, 121.0), (664.0, 147.0))

# altura do topo e inclinação (positiva: o fundo da tecla é mais alto) por fileira, perfil OEM
PERFIL = {0: (21, 2.5), 1: (21, 2.5), 2: (18, 1.0), 3: (16.5, -0.5), 4: (17, -2.0), 5: (17.5, -2.5)}
CANTO = 6               # segmentos por canto arredondado
FLUTUANTES = 8          # por vértice: posição 3, normal 3, material, altura relativa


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


def _tecla(malha, i, tec):
    cx, cz = tec.x + tec.largura / 2, tec.y + tec.altura / 2
    larg, prof = tec.largura + 2 * FOLGA_BASE, tec.altura + 2 * FOLGA_BASE
    topo, inclinacao = PERFIL[tec.linha]
    cz_topo = cz - 1.5                       # o topo recua um pouco, como nas teclas de verdade
    l_topo, p_topo = larg - 11, prof - 9
    espaco = tec.nome == "espaco"

    def altura(desconto, cova=0.0):
        def y(x, z):
            v = (z - cz_topo) / (p_topo / 2)
            u = (x - cx) / (l_topo / 2)
            curva = (1 - v * v) * 1.2 if espaco else -cova * (1 - u * u)
            return topo - inclinacao * v + curva - desconto
        return y

    base = _anel(malha, i, contorno(cx, cz, larg, prof, 3), 1.0, 0.0, 0.0)
    meio = _anel(malha, i, contorno(cx, cz - 0.2, larg - 0.8, prof - 0.8, 3.2), 4.0, 0.12, 0.2)
    ombro = _anel(malha, i, contorno(cx, cz_topo, l_topo + 2.2, p_topo + 2.2, 5), altura(2.0), 0.3, 0.86)
    quina = _anel(malha, i, contorno(cx, cz_topo, l_topo + 0.7, p_topo + 0.7, 4.6), altura(0.6), 0.75, 0.97)
    borda = _anel(malha, i, contorno(cx, cz_topo, l_topo - 1.4, p_topo - 1.4, 4), altura(0.0), 0.985, 1.0)
    for a, b in ((base, meio), (meio, ombro), (ombro, quina), (quina, borda)):
        malha.costurar(a, b)
    # o topo é côncavo: anéis menores descem até o meio, com a normal virada para dentro
    anterior = borda
    y = altura(0.0, 0.0 if espaco else 1.3)
    for fator in (0.75, 0.5, 0.25):
        pontos = contorno(cx, cz_topo, (l_topo - 1.4) * fator, (p_topo - 1.4) * fator, 4 * fator)
        anel = []
        for x, z, _dx, _dz in pontos:
            u, v = (x - cx) / (l_topo / 2), (z - cz_topo) / (p_topo / 2)
            nx = 0.0 if espaco else -0.16 * u
            nz = 0.12 * v if espaco else inclinacao / (p_topo / 2)
            anel.append(malha.vertice((x, y(x, z), z), (nx, 1.0, nz), i))
        malha.costurar(anterior, anel)
        anterior = anel
    malha.tampar(anterior, malha.vertice((cx, y(cx, cz_topo), cz_topo),
                                         (0, 1, 0 if espaco else inclinacao / (p_topo / 2)), i))


def _bloco(malha, material, pontos, camadas):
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
    y = camadas[-1][1]
    tampa = [malha.vertice(tuple(malha.vertices[k * FLUTUANTES:k * FLUTUANTES + 3]), (0, 1, 0), material)
             for k in anterior]
    malha.tampar(tampa, malha.vertice((cx, y, cz), (0, 1, 0), material))


def construir():
    """A malha do teclado inteiro."""
    m = Malha()
    cx, cz = (CORPO_X[0] + CORPO_X[1]) / 2, (CORPO_Z[0] + CORPO_Z[1]) / 2
    corpo = contorno(cx, cz, CORPO_X[1] - CORPO_X[0], CORPO_Z[1] - CORPO_Z[0], 12, 10)
    a = CORPO_ALTURA
    _bloco(m, CORPO, corpo, ((7, -a, -0.7), (4, -a + 4, -0.4), (0, -a + 16, 0.0), (0, -3, 0.0),
                             (0.6, -1.2, 0.5), (2.2, 0, 0.95)))
    # tampa de baixo, para quando a câmera passa rente à mesa
    chao = [m.vertice((x - dx * 7, -a, z - dz * 7), (0, -1, 0), CORPO) for x, z, dx, dz in reversed(corpo)]
    m.tampar(chao, m.vertice((cx, -a, cz), (0, -1, 0), CORPO))
    for i, tec in enumerate(TECLAS):
        _tecla(m, i, tec)
    bx, bz = BOTAO_CENTRO
    r, h = BOTAO_RAIO, BOTAO_ALTURA
    _bloco(m, BOTAO, contorno(bx, bz, 2 * r, 2 * r, r, 16),
           ((1.5, 0, 0.0), (1.5, 3, 0.0), (0, 3.2, 0.0), (0, h - 1.5, 0.0), (0.5, h - 0.4, 0.6), (1.8, h, 0.95)))
    x, z, larg, prof = TELA_RET
    _bloco(m, TELA, contorno(x + larg / 2, z + prof / 2, larg, prof, 3), ((0, 0, 0.0), (0, 1.0, 0.3), (0.6, 1.5, 0.9)))
    for lx, lz in LUZES_POS:
        _bloco(m, LUZES, contorno(lx, lz, 3, 3, 1.5, 3), ((0, 0, 0.0), (0.3, 0.5, 0.9)))
    return m


def decalques():
    """Quadriláteros rentes ao corpo, embaixo de cada tecla: o vão escuro e a luz que vaza.

    Devolve floats: x, y, z, posição local (2), meia medida da tecla (2) e o índice da tecla.
    """
    v = array("f")
    alcance = 16
    for i, tec in enumerate(TECLAS):
        cx, cz = tec.x + tec.largura / 2, tec.y + tec.altura / 2
        ml, mp = tec.largura / 2 + FOLGA_BASE, tec.altura / 2 + FOLGA_BASE
        cantos = [(sx * (ml + alcance), sz * (mp + alcance)) for sx, sz in ((-1, -1), (-1, 1), (1, 1), (1, -1))]
        for k in (0, 1, 2, 0, 2, 3):
            lx, lz = cantos[k]
            v.extend((cx + lx, 0.15, cz + lz, lx, lz, ml, mp, i))
    return v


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

    def distancia(self, proporcao, folga=1.03):
        direita, cima, frente = self._eixos()
        tv = math.tan(self.ABERTURA / 2)
        th = tv * proporcao
        d = 0.0
        for x in CORPO_X:
            for z in CORPO_Z:
                for y in (-CORPO_ALTURA, BOTAO_ALTURA):
                    p = (x - CENTRO[0], y - CENTRO[1], z - CENTRO[2])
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
