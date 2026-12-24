import json

from k820_pro import protocolo as P
from k820_pro import servico as S
from k820_pro.bateria import Historico, Leitura, interpretar, texto_duracao
from k820_pro.dispositivo import ErroTeclado, Teclado, TecladoSemFio

from .capturas import ler

T0 = 1_800_000_000


def _serie(modo, valores, passo=600, inicio=T0):
    return [(inicio + i * passo, v, modo) for i, v in enumerate(valores)]


def test_interpretar():
    assert interpretar(87, "dongle") == Leitura("dongle", 87)
    assert interpretar(100, "cabo").porcentagem == 100
    for estranho in (0, 101, 0xFF):  # 0: dongle sem dado; ff: resposta vista pelo cabo
        assert interpretar(estranho, "cabo").porcentagem is None


def test_respostas_gravadas_nao_trazem_carga():
    """Na captura do dongle o byte 3 veio sempre 0: não pode virar "0%"."""
    respostas = [d for _t, _i, tp, d in ler("sessao3-dongle.log") if tp == "IN" and d[0] == 0x20]
    assert respostas and all(interpretar(r[3], "dongle").porcentagem is None for r in respostas)


def test_estimativa_de_uso(tmp_path):
    h = Historico(_serie("dongle", [80, 79, 78, 77, 76]), tmp_path / "b.json")
    assert h.segundos_restantes(Leitura("dongle", 76)) == 76 * 600


def test_estimativa_de_carga(tmp_path):
    h = Historico(_serie("cabo", [40, 45, 50]), tmp_path / "b.json")
    assert h.segundos_restantes(Leitura("cabo", 50)) == 50 * 120


def test_sem_dados_suficientes_nao_estima(tmp_path):
    h = Historico(_serie("dongle", [80, 79]), tmp_path / "b.json")
    assert h.segundos_restantes(Leitura("dongle", 79)) is None
    assert h.segundos_restantes(Leitura("cabo", 79)) is None
    assert h.segundos_restantes(Leitura("dongle", None)) is None
    assert h.segundos_restantes(None) is None


def test_recarga_e_app_fechado_ficam_fora_da_conta(tmp_path):
    antes = _serie("dongle", [80, 79, 78])
    depois = _serie("dongle", [100, 99, 98], inicio=T0 + 1800)       # recarregou no meio
    outro_dia = _serie("dongle", [60, 59], inicio=T0 + 86400)        # um dia sem leitura
    h = Historico(antes + depois + outro_dia, tmp_path / "b.json")
    assert h.segundos_restantes(Leitura("dongle", 59)) == 59 * 600


def test_registrar_grava_so_o_que_muda(tmp_path):
    arq = tmp_path / "b.json"
    h = Historico.carregar(arq)
    assert h.registrar(Leitura("dongle", 80), T0)
    assert not h.registrar(Leitura("dongle", 80), T0 + 10)
    assert h.registrar(Leitura("dongle", 79), T0 + 20)
    assert h.registrar(Leitura("dongle", 79), T0 + 700)
    assert not h.registrar(Leitura("dongle", None), T0 + 800)
    assert Historico.carregar(arq).amostras == h.amostras and len(h.amostras) == 3


def test_arquivo_estranho_vira_vazio(tmp_path):
    arq = tmp_path / "b.json"
    for conteudo in ("lixo", "[]", '{"amostras": 3}', '{"amostras": [[1]]}', '{"amostras": [[1, null, "cabo"]]}'):
        arq.write_text(conteudo)
        assert Historico.carregar(arq).amostras == []
    arq.write_text(json.dumps({"amostras": [[5, 50, "cabo"], [6, 200, "cabo"], [7, 50, "x"]]}))
    assert Historico.carregar(arq).amostras == [(5.0, 50, "cabo")]


def test_texto_duracao():
    assert [texto_duracao(s) for s in (10, 2700, 3600, 12000, 34 * 3600 + 900)] == [
        "5 min", "45 min", "1 h", "3 h 20 min", "34 h"]


class _Falso:
    def __init__(self, modo, valor):
        self.modo, self.valor = modo, valor

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass

    def bateria(self):
        if self.valor is None:
            raise ErroTeclado("dormindo")
        return self.valor


def test_consultar(monkeypatch):
    for modo, valor, esperado in (("dongle", 78, (True, Leitura("dongle", 78))),
                                  ("dongle", 0, (True, Leitura("dongle", None))),
                                  ("dongle", None, (False, None)),
                                  ("cabo", 0xFF, (True, Leitura("cabo", None))),
                                  ("cabo", None, (True, None))):
        monkeypatch.setattr(S, "conectar", lambda: _Falso(modo, valor))
        monkeypatch.setattr(S.bluetooth, "carga", lambda: None)
        assert S.consultar() == esperado


def test_consultar_completa_com_o_bluetooth(monkeypatch):
    monkeypatch.setattr(S.bluetooth, "carga", lambda: 98)
    for modo, valor, esperado in (("dongle", None, (False, Leitura("bluetooth", 98))),
                                  ("dongle", 78, (True, Leitura("dongle", 78))),
                                  ("cabo", 0xFF, (True, Leitura("cabo", 98)))):
        monkeypatch.setattr(S, "conectar", lambda: _Falso(modo, valor))
        assert S.consultar() == esperado


def _bluez(**mudancas):
    d = {"Name": "AK820 5.1-1", "Connected": True, "Modalias": "bluetooth:v0C45pFEFEd0138"} | mudancas
    outro = {"org.bluez.Device1": {"Name": {"data": "Fone"}, "Connected": {"data": True}},
             "org.bluez.Battery1": {"Percentage": {"data": 40}}}
    return {"data": [{"/fone": outro, "/teclado": {
        "org.bluez.Device1": {k: {"data": v} for k, v in d.items()},
        "org.bluez.Battery1": {"Percentage": {"data": 98}}}}]}


def test_bluez():
    from k820_pro.bluetooth import interpretar_bluez
    assert interpretar_bluez(_bluez()) == 98
    assert interpretar_bluez(_bluez(Connected=False)) is None
    assert interpretar_bluez(_bluez(Name="Outro")) is None
    for estranho in ({}, {"data": []}, [], {"data": [{"/x": 3}]}):
        assert interpretar_bluez(estranho) is None


def test_consultar_sem_teclado(monkeypatch):
    def falha():
        raise ErroTeclado("nada ligado")
    monkeypatch.setattr(S, "conectar", falha)
    monkeypatch.setattr(S.bluetooth, "carga", lambda: None)
    assert S.consultar() == (None, None)
    monkeypatch.setattr(S.bluetooth, "carga", lambda: 98)
    assert S.consultar() == (None, Leitura("bluetooth", 98))


def test_dongle_le_o_byte_3(monkeypatch):
    tec = TecladoSemFio.__new__(TecladoSemFio)
    pedidos = []
    monkeypatch.setattr(tec, "enviar", lambda q, espera: pedidos.append(q) or bytes([0x20, 1, 0, 78]) + bytes(28))
    assert tec.bateria() == 78 and pedidos == [P.SEM_FIO_PRESENCA]


def test_cabo_le_o_byte_3(monkeypatch):
    from k820_pro import dispositivo as D
    tec = Teclado.__new__(Teclado)
    tec.fd = 9
    enviados = []

    def ioctl(_fd, pedido, buf):
        if pedido == D.HIDIOCSFEATURE(64):
            enviados.append(bytes(buf))
        else:
            buf[:4] = resposta
    monkeypatch.setattr(D.fcntl, "ioctl", ioctl)
    resposta = bytes((0x20, 1, 0, 0xFF))
    assert tec.bateria() == 0xFF
    assert enviados == [bytes((0x20, 1)) + bytes(62)]
    resposta = bytes((0x04, 0xF5, 0, 0))  # resposta de outro comando
    import pytest
    with pytest.raises(ErroTeclado):
        tec.bateria()
