"""Abrir o programa e passear pelas páginas não pode gravar nada no teclado."""
import time

import pytest


def test_abrir_nao_grava_no_teclado(tmp_path, monkeypatch):
    gi = pytest.importorskip("gi")
    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gio, GLib, Gtk
    if not Gtk.init_check():
        pytest.skip("sem display")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    from k820_pro import servico as S
    from k820_pro.gui import janela as J
    monkeypatch.setattr(S, "consultar", lambda: (None, None))
    pedidos = []
    monkeypatch.setattr(J.Janela, "executar", lambda self, funcao, *a, **k: pedidos.append(funcao))
    app = Adw.Application(application_id="io.github.k820pro.Teste", flags=Gio.ApplicationFlags.NON_UNIQUE)
    app.register()
    w = J.Janela(app)
    ctx = GLib.MainContext.default()
    for nome in w.paginas:
        w.mostrar(nome)
    fim = time.monotonic() + 0.6  # mais que o atraso das gravações automáticas
    while time.monotonic() < fim:
        ctx.iteration(False)
        time.sleep(0.005)
    w.close()
    assert pedidos == []
