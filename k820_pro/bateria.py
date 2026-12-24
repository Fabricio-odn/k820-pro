"""Carga da bateria: interpreta a resposta do teclado, guarda as leituras e estima o tempo.

O teclado só informa a porcentagem. O tempo de uso restante e o de carga são contas
feitas sobre as leituras guardadas em ~/.config/k820-pro/bateria.json, e só aparecem
quando já houve variação suficiente para medir.
"""
import json
import time
from dataclasses import dataclass
from pathlib import Path

from .estado import caminho_padrao as _caminho_estado

SEM_PORCENTAGEM = 0xFF        # resposta vista pelo cabo no firmware 1.10
INTERVALO_AMOSTRA = 600       # guarda uma leitura igual à anterior só depois disto (s)
BURACO = 1200                 # intervalo maior que isto (app fechado, teclado dormindo) não conta
JANELA = 14 * 86400           # leituras mais velhas não entram na conta
MAX_AMOSTRAS = 2000
MIN_VARIACAO = 3              # pontos percentuais
MIN_TEMPO = {"dongle": 1800, "bluetooth": 1800, "cabo": 300}
OSCILACAO = 2                 # subida de até 2 pontos em uso é ruído da medição, não recarga


@dataclass(frozen=True)
class Leitura:
    modo: str                 # "cabo", "dongle" ou "bluetooth"
    porcentagem: int | None   # None: o teclado respondeu, mas sem dizer a carga


def interpretar(valor, modo):
    """Leitura a partir do byte 3 da resposta ao comando 0x20."""
    return Leitura(modo, valor if 1 <= valor <= 100 else None)


def caminho_padrao():
    return _caminho_estado().with_name("bateria.json")


class Historico:
    def __init__(self, amostras=(), caminho=None):
        self.amostras = list(amostras)  # (instante unix, porcentagem, modo), em ordem
        self.caminho = Path(caminho or caminho_padrao())

    @classmethod
    def carregar(cls, caminho=None):
        """Arquivo ausente ou estranho vira histórico vazio: ele só serve para a estimativa."""
        caminho = Path(caminho or caminho_padrao())
        try:
            brutas = json.loads(caminho.read_text())["amostras"]
            amostras = [(float(q), int(p), str(m)) for q, p, m in brutas
                        if m in MIN_TEMPO and 1 <= int(p) <= 100]
        except (OSError, ValueError, TypeError, KeyError, OverflowError):
            amostras = []
        return cls(sorted(amostras), caminho)

    def registrar(self, leitura, agora=None):
        """Guarda a leitura se ela trouxer algo novo. True se gravou."""
        if leitura is None or leitura.porcentagem is None:
            return False
        agora = time.time() if agora is None else agora
        if self.amostras:
            quando, pct, modo = self.amostras[-1]
            if (pct, modo) == (leitura.porcentagem, leitura.modo) and 0 <= agora - quando < INTERVALO_AMOSTRA:
                return False
        self.amostras = [a for a in self.amostras if agora - JANELA <= a[0] <= agora]
        self.amostras.append((agora, leitura.porcentagem, leitura.modo))
        self.amostras = self.amostras[-MAX_AMOSTRAS:]
        self.salvar()
        return True

    def salvar(self):
        self.caminho.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.caminho.with_suffix(".tmp")
        tmp.write_text(json.dumps({"amostras": self.amostras}) + "\n")
        tmp.replace(self.caminho)

    def ultima(self):
        return self.amostras[-1] if self.amostras else None

    def segundos_restantes(self, leitura):
        """Sem cabo, tempo de uso até acabar; pelo cabo, tempo até 100%. None sem dados."""
        if leitura is None or leitura.porcentagem is None:
            return None
        sinal = 1 if leitura.modo == "cabo" else -1
        variacao = duracao = 0
        for (q1, p1, m1), (q2, p2, m2) in zip(self.amostras, self.amostras[1:]):
            passo = (p2 - p1) * sinal
            if m1 != leitura.modo or m2 != leitura.modo or q2 - q1 > BURACO or passo < -OSCILACAO:
                continue
            variacao += passo
            duracao += q2 - q1
        if variacao < MIN_VARIACAO or duracao < MIN_TEMPO[leitura.modo]:
            return None
        falta = 100 - leitura.porcentagem if leitura.modo == "cabo" else leitura.porcentagem
        return falta * duracao / variacao


def texto_duracao(segundos):
    """"45 min", "3 h 20 min" ou "34 h", com precisão compatível com uma estimativa."""
    minutos = max(5, round(segundos / 300) * 5)
    if minutos < 60:
        return f"{minutos} min"
    if minutos >= 600:
        return f"{round(minutos / 60)} h"
    h, m = divmod(round(minutos / 10) * 10, 60)
    return f"{h} h {m} min" if m else f"{h} h"
