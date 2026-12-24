"""Os textos impressos nas teclas e a telinha, desenhados para virar textura no modelo 3D.

A posição de cada texto segue as fotos do teclado: letras no canto de cima, à esquerda.
"""
import math
import time

import cairo
import gi

gi.require_version("Pango", "1.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Pango, PangoCairo  # noqa: E402

from ..layout import TECLAS  # noqa: E402
from . import modelo3d as M  # noqa: E402

ESCALA = 5              # pixels por unidade do modelo
FONTE = "Nimbus Sans, Liberation Sans, Arial, Sans"
DUPLAS = {"grave": "~`", "1": "!1", "2": "@2", "3": "#3", "4": "$4", "5": "%5", "6": "^6", "7": "&7", "8": "*8",
          "9": "(9", "0": ")0", "menos": "_-", "igual": "+=", "colchete_esq": "{[", "colchete_dir": "}]",
          "barra_invertida": "|\\", "ponto_virgula": ":;", "aspas": "\"'", "virgula": "<,", "ponto": ">.", "barra": "?/"}
PALAVRAS = {"esc": "Esc", "delete": "Delete", "home": "Home", "pgup": "PgUp", "pgdn": "PgDn", "capslock": "Caps Lock",
            "ctrl_esq": "Ctrl", "win": "Win", "alt_esq": "Alt", "alt_dir": "Alt", "fn": "Fn", "ctrl_dir": "Ctrl"}
SETAS = {"cima": -90, "baixo": 90, "esquerda": 180, "direita": 0}


def _texto(cr, texto, tamanho, x, y, peso=Pango.Weight.BOLD, centro=False, espaco=0.0):
    """Escreve com o meio das maiúsculas em `y` e a borda esquerda (ou o centro) em `x`."""
    camada = PangoCairo.create_layout(cr)
    fonte = Pango.FontDescription.from_string(FONTE)
    fonte.set_weight(peso)
    fonte.set_absolute_size(tamanho * Pango.SCALE)
    camada.set_font_description(fonte)
    if espaco:
        atributos = Pango.AttrList()
        atributos.insert(Pango.attr_letter_spacing_new(int(espaco * Pango.SCALE)))
        camada.set_attributes(atributos)
    camada.set_text(texto, -1)
    larg = camada.get_extents()[1].width / Pango.SCALE
    cr.move_to(x - larg / 2 if centro else x, y + tamanho * 0.36 - camada.get_baseline() / Pango.SCALE)
    PangoCairo.show_layout(cr, camada)
    return larg


def _seta(cr, x, y, comprimento, graus, ponta=2.4, traco=1.0):
    cr.save()
    cr.translate(x, y)
    cr.rotate(math.radians(graus))
    cr.set_line_width(traco)
    cr.move_to(-comprimento / 2, 0)
    cr.line_to(comprimento / 2 - ponta, 0)
    cr.stroke()
    cr.move_to(comprimento / 2, 0)
    cr.line_to(comprimento / 2 - ponta * 1.5, -ponta * 0.85)
    cr.line_to(comprimento / 2 - ponta * 1.5, ponta * 0.85)
    cr.close_path()
    cr.fill()
    cr.restore()


def _legenda(cr, tec):
    esq, meio = tec.x + 4.6, tec.y + 7.8            # borda do topo da tecla e altura da primeira linha
    cx, cz = tec.x + tec.largura / 2, tec.y + tec.altura / 2 - 2.6
    nome = tec.nome
    if len(nome) == 1 and nome.isalpha():
        _texto(cr, nome.upper(), 9.4, esq, meio)
    elif nome in DUPLAS:
        cima, baixo = DUPLAS[nome]
        _texto(cr, cima, 7.0, esq, meio - 1.0)
        _texto(cr, baixo, 7.0, esq, meio + 8.0)
    elif nome in PALAVRAS:
        _texto(cr, PALAVRAS[nome], 5.6, esq, cz - 1.5, espaco=0.25)
    elif nome[0] == "f" and nome[1:].isdigit():
        _texto(cr, nome.upper(), 5.4, esq, cz - 1.5, espaco=0.25)
    elif nome in SETAS:
        _seta(cr, cx - 1.5, cz - 1.0, 10.5, SETAS[nome], 2.8, 1.1)
    elif nome == "tab":
        _texto(cr, "Tab", 5.6, esq + 1, cz, espaco=0.25)
        for y, graus, barra in ((cz - 6.5, 180, -1), (cz + 6.5, 0, 1)):
            _seta(cr, esq + 6, y, 9, graus, 2.2, 0.9)
            cr.rectangle(esq + 6 + barra * 5.2 - 0.45, y - 2.4, 0.9, 4.8)
            cr.fill()
    elif nome == "backspace":
        _seta(cr, esq + 4, cz - 1.5, 6, 180, 2.2, 1.0)
        _texto(cr, "Backspace", 5.8, esq + 10, cz - 1.5, espaco=0.3)
    elif nome == "enter":
        _seta(cr, esq + 6, cz + 0.5, 12, 180, 2.6, 1.0)
        cr.rectangle(esq + 11.3, cz - 3.5, 1.0, 4.5)
        cr.fill()
        _texto(cr, "Enter", 5.8, esq + 16, cz - 1.0, espaco=0.3)
    elif nome.startswith("shift"):
        x, y = esq + 5.5, cz - 1
        cr.set_line_width(0.95)
        for i, (px, py) in enumerate(((0, -6), (5, -0.6), (2.4, -0.6), (2.4, 5), (-2.4, 5), (-2.4, -0.6), (-5, -0.6))):
            (cr.line_to if i else cr.move_to)(x + px, y + py)
        cr.close_path()
        cr.stroke()
        _texto(cr, "Shift", 5.8, esq + 14, cz - 1, espaco=0.3)


def legendas():
    """Superfície A8 do teclado inteiro visto de cima."""
    sup = cairo.ImageSurface(cairo.FORMAT_A8, int((M.CORPO_X[1] - M.CORPO_X[0]) * ESCALA),
                             int((M.CORPO_Z[1] - M.CORPO_Z[0]) * ESCALA))
    cr = cairo.Context(sup)
    cr.scale(ESCALA, ESCALA)
    cr.translate(-M.CORPO_X[0], -M.CORPO_Z[0])
    for tec in TECLAS:
        _legenda(cr, tec)
    for (x, z), letra in zip(M.LUZES_POS, "CW"):
        _texto(cr, letra, 5.2, x, z + 6.5, Pango.Weight.NORMAL, centro=True)
    x, z = M.LUZES_POS[2]
    cr.set_line_width(0.6)
    cr.rectangle(x - 1.6, z + 4.4, 3.2, 5)
    cr.stroke()
    cr.rectangle(x - 0.8, z + 3.4, 1.6, 0.8)
    for i in range(3):
        cr.rectangle(x - 1, z + 5.2 + i * 1.3, 2, 0.8)
    cr.fill()
    sup.flush()
    return sup


def visor(hora):
    """A telinha, como na foto: data, carga, hora e os cinco avisos embaixo."""
    lado = 256
    sup = cairo.ImageSurface(cairo.FORMAT_ARGB32, lado, lado)
    cr = cairo.Context(sup)
    # o OpenGL lê os canais na ordem RGBA e o cairo grava BGRA: troca vermelho e azul aqui
    cor = lambda r, g, b: cr.set_source_rgb(b / 255, g / 255, r / 255)  # noqa: E731
    cor(20, 22, 26)
    cr.paint()
    ciano, amarelo = (90, 235, 235), (240, 205, 60)
    cor(*ciano)
    _texto(cr, time.strftime("%m/%d"), 34, 10, 28)
    cr.rectangle(186, 14, 52, 28)
    cr.fill()
    cr.rectangle(240, 21, 7, 14)
    cr.fill()
    cor(245, 248, 255)
    _texto(cr, hora, 66, lado / 2, 124, centro=True)
    cr.set_line_width(4)
    for i, (letra, c) in enumerate((("U", ciano), ("B", ciano), ("L", amarelo), ("A", amarelo), ("1", amarelo))):
        cor(*c)
        cr.rectangle(10 + i * 48, 206, 40, 38)
        cr.stroke()
        _texto(cr, letra, 28, 30 + i * 48, 225, centro=True)
    sup.flush()
    return sup
