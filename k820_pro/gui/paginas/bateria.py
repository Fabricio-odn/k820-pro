"""Página Bateria: carga, situação e tempo estimado."""
import time

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Gtk, PangoCairo  # noqa: E402

from ...bateria import BURACO, texto_duracao  # noqa: E402
from ...i18n import t  # noqa: E402
from ..componentes import cabecalho_pagina, cartao, secao  # noqa: E402


def icone_da_bateria(modo, porcentagem):
    if porcentagem is None:
        return "ac-adapter-symbolic" if modo == "cabo" else "battery-missing-symbolic"
    nivel = round(porcentagem / 10) * 10
    if modo == "cabo":
        return "battery-level-100-charged-symbolic" if nivel == 100 else f"battery-level-{nivel}-charging-symbolic"
    return f"battery-level-{nivel}-symbolic"


def situacao(modo, acordado, leitura):
    """(texto grande, explicação) para o estado atual."""
    if leitura is not None and leitura.porcentagem is not None:
        origem = {"cabo": "Ligado no cabo", "bluetooth": "Em uso, por Bluetooth"}.get(leitura.modo, "Em uso, sem cabo")
        return f"{leitura.porcentagem}%", t(origem)
    if modo is None:
        return t("Desconectado"), t("Conecte o teclado por Bluetooth (Fn + Q) para ler a carga.")
    if modo == "cabo":
        if leitura is None:
            return t("No cabo"), t("O teclado não respondeu à consulta de bateria.")
        return t("No cabo"), t("Ligado no cabo, o teclado não informa a porcentagem. Veja a luz de carga: vermelha fixa é carregando, verde é carregada. Para ver a porcentagem, use o Bluetooth (Fn + Q).")
    if acordado is False:
        return t("Sem resposta"), t("O teclado está dormindo ou desligado. Aperte uma tecla para ler a carga.")
    if leitura is None:
        return "…", t("Lendo a carga")
    return t("Sem leitura"), t("Pelo dongle este teclado não informa a carga. Para ver a porcentagem, mude para o Bluetooth (Fn + Q) e volte com Fn + R.")


def texto_quando(segundos):
    if segundos < 120:
        return t("agora")
    if segundos < 48 * 3600:
        return t("há {d}", d=texto_duracao(segundos))
    return t("há {n} dias", n=round(segundos / 86400))


class PaginaBateria(Gtk.Box):
    def __init__(self, janela):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=24)
        self.append(cabecalho_pagina(t("Bateria"), t("A carga é lida enquanto o programa está aberto.")))

        self.valor = Gtk.Label(xalign=0)
        self.valor.add_css_class("carga")
        self.explicacao = Gtk.Label(xalign=0, wrap=True)
        self.explicacao.add_css_class("secundario")
        self.barra = Gtk.ProgressBar(margin_top=8)
        self.barra.add_css_class("barra-carga")
        caixa = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        for w in (self.valor, self.explicacao, self.barra):
            caixa.append(w)
        self.append(cartao(caixa))

        self._amostras = []
        self.grafico = Gtk.DrawingArea(content_height=170, hexpand=True)
        self.grafico.set_draw_func(self._desenhar)
        self.sem_grafico = Gtk.Label(label=t("O gráfico começa com a segunda leitura por Bluetooth."), xalign=0, wrap=True)
        self.sem_grafico.add_css_class("secundario")
        quadro = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        quadro.append(self.grafico)
        quadro.append(self.sem_grafico)
        self.append(secao(t("Histórico"), cartao(quadro), t("Leituras das últimas duas semanas. Tracejado é o tempo sem leitura.")))

        self.tempo = Gtk.Label(xalign=1, hexpand=True, wrap=True)
        self.ultima = Gtk.Label(xalign=1, hexpand=True, wrap=True)
        self.nome_tempo = Gtk.Label(xalign=0)
        linhas = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        for nome, valor in ((self.nome_tempo, self.tempo), (Gtk.Label(label=t("Última porcentagem lida"), xalign=0), self.ultima)):
            linha = Gtk.Box(spacing=16)
            valor.add_css_class("secundario")
            linha.append(nome)
            linha.append(valor)
            linhas.append(linha)
        self.append(secao(t("Tempo estimado"), cartao(linhas),
                          t("O teclado só informa a porcentagem. O tempo é calculado pelo ritmo das leituras das últimas duas semanas e muda com o brilho da luz.")))

    def _desenhar(self, area, cr, w, h):
        """Porcentagem no tempo, de 0 a 100, com a escala do eixo ajustada ao período lido."""
        texto = area.get_color()
        esquerda, base, topo = 44, h - 24, 8
        ini, fim = self._amostras[0][0], self._amostras[-1][0]
        x = lambda q: esquerda + (w - esquerda - 8) * (q - ini) / max(1, fim - ini)
        y = lambda p: base - (base - topo) * p / 100

        def escrever(s, px, py, alinhar=0.0):
            camada = area.create_pango_layout(s)
            larg, alt = camada.get_pixel_size()
            cr.move_to(px - larg * alinhar, py - alt / 2)
            PangoCairo.show_layout(cr, camada)

        cr.set_line_width(1)
        for p in (0, 50, 100):
            cr.set_source_rgba(texto.red, texto.green, texto.blue, 0.15)
            cr.move_to(esquerda, round(y(p)) + 0.5)
            cr.line_to(w - 8, round(y(p)) + 0.5)
            cr.stroke()
            cr.set_source_rgba(texto.red, texto.green, texto.blue, 0.65)
            escrever(f"{p}%", esquerda - 8, y(p), 1.0)
        formato = "%H:%M" if fim - ini < 86400 else "%d/%m"
        escrever(time.strftime(formato, time.localtime(ini)), esquerda, h - 8)
        escrever(time.strftime(formato, time.localtime(fim)), w - 8, h - 8, 1.0)

        cr.set_source_rgba(texto.red, texto.green, texto.blue, 1)
        cr.set_line_width(2)
        for (q1, p1, _a), (q2, p2, _b) in zip(self._amostras, self._amostras[1:]):
            cr.set_dash([4, 4] if q2 - q1 > BURACO else [])
            cr.move_to(x(q1), y(p1))
            cr.line_to(x(q2), y(p2))
            cr.stroke()
        cr.arc(x(fim), y(self._amostras[-1][1]), 4, 0, 6.3)
        cr.fill()

    def atualizar(self, modo, acordado, leitura, historico):
        grande, explicacao = situacao(modo, acordado, leitura)
        self.valor.set_label(grande)
        self.explicacao.set_label(explicacao)
        pct = leitura.porcentagem if leitura else None
        self.barra.set_visible(pct is not None)
        self.barra.set_fraction((pct or 0) / 100)

        self.nome_tempo.set_label(t("Até carregar por completo") if modo == "cabo" else t("Uso restante"))
        resta = historico.segundos_restantes(leitura)
        if resta is not None:
            self.tempo.set_label(t("cerca de {d}", d=texto_duracao(resta)))
        elif pct is None:
            self.tempo.set_label(t("precisa da porcentagem"))
        else:
            self.tempo.set_label(t("medindo: aparece depois de a carga variar 3 pontos"))
        self._amostras = list(historico.amostras)
        self.grafico.set_visible(len(self._amostras) > 1)
        self.sem_grafico.set_visible(len(self._amostras) < 2)
        self.grafico.queue_draw()
        ultima = historico.ultima()
        self.ultima.set_label(f"{ultima[1]}%, {texto_quando(max(0, time.time() - ultima[0]))}" if ultima
                              else t("nenhuma até agora"))

    def teclados(self):
        return []

    def definir_empilhado(self, _empilhado):
        pass

    def ao_sair(self):
        pass
