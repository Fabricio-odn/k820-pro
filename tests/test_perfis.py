import pytest

from k820_pro import servico as S
from k820_pro.estado import Estado
from k820_pro.perfis import Perfil, Perfis
from k820_pro.protocolo import Ajustes, Iluminacao


def test_ida_e_volta(tmp_path):
    arq = tmp_path / "perfis.json"
    p = Perfis.carregar(Estado({"capslock": "ctrl_esq"}, {"a": "ff0000"}, Ajustes("30", 4)), "Principal", arq)
    assert p.ativo.teclas == {"capslock": "ctrl_esq"} and not arq.exists()
    p.criar("Jogo", p.ativo)
    p.ativo.luz, p.ativo.modo = Iluminacao("estatico", (1, 2, 3)), "cores"
    p.ativo.teclas["f1"] = "mudo"
    assert "f1" not in p.lista[0].teclas
    p.salvar()
    lido = Perfis.carregar(Estado(), "x", arq)
    assert lido.lista == p.lista and lido.indice == 1


def test_apagar(tmp_path):
    p = Perfis([Perfil("a"), Perfil("b")], 1, tmp_path / "p.json")
    p.apagar_ativo()
    assert [x.nome for x in p.lista] == ["a"] and p.ativo is None
    p.indice = 0
    p.apagar_ativo()
    assert len(p.lista) == 1


@pytest.mark.parametrize("conteudo", ["lixo", "[]", '{"ativo": 0, "perfis": []}', '{"ativo": 0, "perfis": [{"nome": "x"}]}'])
def test_arquivo_invalido_fica_guardado(tmp_path, conteudo):
    arq = tmp_path / "perfis.json"
    arq.write_text(conteudo)
    assert [p.nome for p in Perfis.carregar(Estado(), "Principal", arq).lista] == ["Principal"]
    assert (tmp_path / "perfis.invalido.json").read_text() == conteudo


def test_aplicar_manda_so_o_que_mudou(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    enviados = []
    monkeypatch.setattr(S, "_enviar", lambda cabo, _dongle: enviados.append(len(cabo())))
    estado = Estado({"capslock": "ctrl_esq"}, {}, Ajustes())
    S.aplicar_perfil(estado, Perfil("a", teclas={"capslock": "ctrl_esq"}, cores={"a": "ff0000"}))
    assert len(enviados) == 1 and estado.cores == {"a": "ff0000"}
    S.aplicar_perfil(estado, Perfil("b", modo="cores", cores={"b": "00ff00"}, ajustes=Ajustes("1", 5)))
    assert len(enviados) == 4
    assert (estado.teclas, estado.cores, estado.ajustes) == ({}, {"b": "00ff00"}, Ajustes("1", 5))
