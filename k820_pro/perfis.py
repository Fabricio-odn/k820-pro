"""Perfis: conjuntos de luz, cores, teclas e ajustes, em ~/.config/k820-pro/perfis.json.

O teclado não guarda perfis; trocar de perfil grava nele o conteúdo do escolhido
(servico.aplicar_perfil). O perfil ativo acompanha as mudanças feitas na interface.
`ativo` é None quando o teclado não corresponde a nenhum, como depois de restaurar o
padrão de fábrica.
"""
import json
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path

from .estado import Estado
from .estado import caminho_padrao as _caminho_estado
from .protocolo import BRILHO_MAX, Ajustes, Iluminacao

LUZ_INICIAL = Iluminacao("onda", (255, 0, 0), True, BRILHO_MAX, 3, "esquerda")
NOME_MAXIMO = 24


def caminho_padrao():
    return _caminho_estado().with_name("perfis.json")


@dataclass
class Perfil:
    nome: str
    modo: str = "efeito"                      # "efeito" (usa luz) ou "cores" (uma cor por tecla)
    luz: Iluminacao = LUZ_INICIAL
    cores: dict = field(default_factory=dict)
    brilho_cores: int = BRILHO_MAX
    teclas: dict = field(default_factory=dict)
    ajustes: Ajustes = field(default_factory=Ajustes)

    def copiar_estado(self, estado):
        self.teclas, self.cores = dict(estado.teclas), dict(estado.cores)
        self.ajustes = replace(estado.ajustes)

    def copia(self, nome):
        return replace(self, nome=nome, cores=dict(self.cores), teclas=dict(self.teclas),
                       ajustes=replace(self.ajustes))

    @classmethod
    def _ler(cls, dados, caminho):
        nome, modo, brilho = dados["nome"], dados["modo"], dados["brilho_cores"]
        if not isinstance(nome, str) or not nome.strip() or modo not in ("efeito", "cores"):
            raise ValueError("perfil sem nome ou com modo desconhecido")
        if type(brilho) is not int or not 0 <= brilho <= BRILHO_MAX:
            raise ValueError("brilho fora da faixa")
        luz = Iluminacao(**{**dados["luz"], "cor": tuple(dados["luz"]["cor"])})
        luz.validar()
        e = Estado._validar({k: dados[k] for k in ("teclas", "cores", "ajustes")}, caminho)
        return cls(nome.strip()[:NOME_MAXIMO], modo, luz, e.cores, brilho, e.teclas, e.ajustes)


class Perfis:
    def __init__(self, lista, ativo=0, caminho=None):
        self.lista = lista
        self.indice = ativo
        self.caminho = Path(caminho or caminho_padrao())

    @property
    def ativo(self):
        return None if self.indice is None else self.lista[self.indice]

    @classmethod
    def carregar(cls, estado, nome_inicial, caminho=None):
        """Sem arquivo, começa com um perfil feito do estado atual. Um arquivo ilegível é
        guardado como perfis.invalido.json, para não ser perdido na próxima gravação."""
        caminho = Path(caminho or caminho_padrao())
        try:
            dados = json.loads(caminho.read_text())
            lista = [Perfil._ler(p, caminho) for p in dados["perfis"]]
            ativo = dados["ativo"]
            if not lista or not (ativo is None or type(ativo) is int and 0 <= ativo < len(lista)):
                raise ValueError("lista de perfis inválida")
            return cls(lista, ativo, caminho)
        except FileNotFoundError:
            pass
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            try:
                caminho.replace(caminho.with_name("perfis.invalido.json"))
            except OSError:
                pass
        inicial = Perfil(nome_inicial)
        inicial.copiar_estado(estado)
        return cls([inicial], 0, caminho)

    def criar(self, nome, base):
        self.lista.append(base.copia(nome))
        self.indice = len(self.lista) - 1

    def apagar_ativo(self):
        """Só tira da lista; o teclado fica como está."""
        if self.indice is not None and len(self.lista) > 1:
            del self.lista[self.indice]
            self.indice = None

    def salvar(self):
        self.caminho.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.caminho.with_suffix(".tmp")
        dados = {"ativo": self.indice, "perfis": [asdict(p) for p in self.lista]}
        tmp.write_text(json.dumps(dados, ensure_ascii=False, indent=2) + "\n")
        tmp.replace(self.caminho)
