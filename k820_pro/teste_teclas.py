"""Teste de teclas: quais já responderam e quais escreveram duas vezes num toque só.

Recebe os eventos da janela, com o código físico da tecla no Linux (evdev). A tecla Fn
é tratada dentro do teclado e nunca chega ao computador.
"""
from .layout import TECLAS

# código evdev -> nome da tecla
CODIGOS = {
    1: "esc", 14: "backspace", 15: "tab", 28: "enter", 57: "espaco", 58: "capslock", 12: "menos", 13: "igual",
    26: "colchete_esq", 27: "colchete_dir", 43: "barra_invertida", 39: "ponto_virgula", 40: "aspas",
    41: "grave", 51: "virgula", 52: "ponto", 53: "barra", 87: "f11", 88: "f12", 102: "home", 104: "pgup",
    109: "pgdn", 111: "delete", 103: "cima", 108: "baixo", 105: "esquerda", 106: "direita",
    29: "ctrl_esq", 97: "ctrl_dir", 42: "shift_esq", 54: "shift_dir", 56: "alt_esq", 100: "alt_dir", 125: "win",
    **{59 + i: f"f{i + 1}" for i in range(10)},
    **{2 + i: n for i, n in enumerate("1234567890")},
    **{16 + i: n for i, n in enumerate("qwertyuiop")},
    **{30 + i: n for i, n in enumerate("asdfghjkl")},
    **{44 + i: n for i, n in enumerate("zxcvbnm")},
}
TESTAVEIS = frozenset(t.nome for t in TECLAS) - {"fn"}
REPETICAO_MS = 50  # soltar e apertar de novo antes disto é o contato tremendo, não o dedo


class Ensaio:
    def __init__(self):
        self.limpar()

    def limpar(self):
        self.apertadas, self.testadas = set(), set()
        self.repetidas = {}   # nome -> quantas vezes repetiu
        self._soltas = {}     # nome -> instante em que foi solta (ms)
        self.ultima = None

    def apertar(self, codigo, instante):
        nome = CODIGOS.get(codigo)
        if nome is None or nome in self.apertadas:  # tecla segurada: repetição do sistema
            return
        solta = self._soltas.get(nome)
        if solta is not None and 0 <= instante - solta < REPETICAO_MS:
            self.repetidas[nome] = self.repetidas.get(nome, 0) + 1
        self.apertadas.add(nome)
        self.testadas.add(nome)
        self.ultima = nome

    def soltar(self, codigo, instante):
        nome = CODIGOS.get(codigo)
        if nome in self.apertadas:
            self.apertadas.discard(nome)
            self._soltas[nome] = instante
