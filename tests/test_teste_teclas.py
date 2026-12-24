from k820_pro.teste_teclas import CODIGOS, TESTAVEIS, Ensaio


def test_todas_as_teclas_menos_fn():
    assert set(CODIGOS.values()) == TESTAVEIS and len(CODIGOS) == 80


def test_repeticao():
    x = Ensaio()
    x.apertar(30, 1000)
    x.apertar(30, 1030)      # segurada
    x.soltar(30, 1100)
    x.apertar(30, 1112)      # contato tremendo
    x.soltar(30, 1200)
    x.apertar(30, 1300)      # outro toque
    assert x.repetidas == {"a": 1} and x.apertadas == x.testadas == {"a"}
    x.apertar(999, 1400)
    x.soltar(999, 1400)
    assert x.testadas == {"a"}
