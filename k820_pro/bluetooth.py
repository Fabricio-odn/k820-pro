"""Carga do teclado por Bluetooth, lida do BlueZ.

Por Bluetooth o AK820 Pro usa o serviço de bateria padrão, que o sistema já lê sozinho.
Aqui só se pergunta ao BlueZ, pelo busctl (parte do systemd); nada é mandado ao teclado.
"""
import json
import subprocess

NOME = "AK820"
FABRICANTE = "v0C45"
COMANDO = ("busctl", "--system", "--json=short", "call", "org.bluez", "/",
           "org.freedesktop.DBus.ObjectManager", "GetManagedObjects")


def carga():
    """Porcentagem (1 a 100) do teclado conectado por Bluetooth, ou None."""
    try:
        r = subprocess.run(COMANDO, capture_output=True, text=True, timeout=3)
        return interpretar_bluez(json.loads(r.stdout)) if r.returncode == 0 else None
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


def interpretar_bluez(resposta):
    try:
        objetos = resposta["data"][0].values()
        for interfaces in objetos:
            dados = {k: v["data"] for k, v in interfaces.get("org.bluez.Device1", {}).items()}
            if not (dados.get("Connected") and str(dados.get("Name", "")).startswith(NOME)
                    and FABRICANTE in str(dados.get("Modalias", ""))):
                continue
            pct = interfaces.get("org.bluez.Battery1", {}).get("Percentage", {}).get("data")
            if isinstance(pct, int) and 1 <= pct <= 100:
                return pct
    except (KeyError, IndexError, TypeError, AttributeError):
        pass
    return None
