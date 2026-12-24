import math

from k820_pro.gui import modelo3d as M
from k820_pro.layout import TECLAS


def _vertices():
    m = M.construir()
    n = M.FLUTUANTES
    return m, [m.vertices[i:i + n] for i in range(0, len(m.vertices), n)]


def test_malha_valida():
    m, vs = _vertices()
    assert len(m.indices) % 3 == 0 and max(m.indices) < len(vs)
    assert {int(v[6]) for v in vs} == set(range(M.MATERIAIS))
    assert all(math.isclose(math.hypot(*v[3:6]), 1, abs_tol=1e-4) for v in vs)


def test_teclas_dentro_do_corpo_e_sem_encostar():
    _m, vs = _vertices()
    caixas = {}
    for v in vs:
        i = int(v[6])
        x0, x1, z0, z1 = caixas.get(i, (1e9, -1e9, 1e9, -1e9))
        caixas[i] = (min(x0, v[0]), max(x1, v[0]), min(z0, v[2]), max(z1, v[2]))
    soltas = [caixas[i] for i in range(len(TECLAS))] + [caixas[M.BOTAO], caixas[M.TELA]]
    for x0, x1, z0, z1 in soltas:
        assert M.CORPO_X[0] < x0 and x1 < M.CORPO_X[1] and M.CORPO_Z[0] < z0 and z1 < M.CORPO_Z[1]
    for i, a in enumerate(soltas):
        for b in soltas[i + 1:]:
            assert a[1] <= b[0] or b[1] <= a[0] or a[3] <= b[2] or b[3] <= a[2], (a, b)


def test_teclado_cabe_na_vista_em_qualquer_angulo():
    c = M.Camera()
    for proporcao in (0.8, 1.8, 3.2):
        for passo in range(40):
            c.giro, c.elevacao = passo * 0.37, 0.12 + (passo % 7) * 0.24
            m, _olho = c.matriz(proporcao)
            for x in M.CORPO_X:
                for z in M.CORPO_Z:
                    for y in (-M.CORPO_ALTURA, M.BOTAO_ALTURA):
                        px, py, pz = M.inclinar((x, y, z))
                        cx, cy, cz, cw = (m[l] * px + m[l + 4] * py + m[l + 8] * pz + m[l + 12] for l in range(4))
                        assert cw > 0 and max(abs(cx), abs(cy), abs(cz)) <= cw


def test_camera_limita_a_elevacao_e_volta():
    c = M.Camera()
    c.girar(10, 10)
    assert c.elevacao == M.Camera.ELEVACAO[1] and -math.pi <= c.giro <= math.pi
    c.girar(0, -10)
    assert c.elevacao == M.Camera.ELEVACAO[0]
    c.voltar()
    assert (c.giro, c.elevacao) == M.Camera.PADRAO


def test_teclas_cabem_nos_recortes_da_moldura():
    furos, f = M.recortes(), M.FOLGA_BASE
    for tec in TECLAS:
        assert any(a <= tec.x - f and tec.x + tec.largura + f <= b and c <= tec.y - f and tec.y + tec.altura + f <= d
                   for a, b, c, d in furos), tec.nome


def test_teclado_apoia_na_mesa():
    """O fundo da carcaça, depois de inclinado, fica rente à mesa e nada passa para baixo dela."""
    _m, vs = _vertices()
    alturas = [M.inclinar(v[:3])[1] for v in vs if int(v[6]) != M.MESA]
    assert math.isclose(min(alturas), M.MESA_Y, abs_tol=0.6)


def test_toda_tecla_tem_legenda_menos_o_espaco():
    from k820_pro.gui.legendas3d import ESCALA, legendas
    sup = legendas()
    dados, passo = bytes(sup.get_data()), sup.get_stride()
    for tec in TECLAS:
        x0, x1 = (int((v - M.CORPO_X[0]) * ESCALA) for v in (tec.x, tec.x + tec.largura))
        z0, z1 = (int((v - M.CORPO_Z[0]) * ESCALA) for v in (tec.y, tec.y + tec.altura))
        tem = any(any(dados[z * passo + x0:z * passo + x1]) for z in range(z0, z1))
        assert tem == (tec.nome != "espaco"), tec.nome
