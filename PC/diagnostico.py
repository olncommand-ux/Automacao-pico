"""diagnostico.py - descobre por que o painel mostra "Pico desconectado".
Feche o painel (main.py) antes de rodar:   python diagnostico.py
Copie tudo o que aparecer e envie para analise."""
import json
import time

import serial
from serial.tools import list_ports

VIDS = {0x239A, 0x2E8A}


def ler(ser, segundos):
    dados = b""
    fim = time.time() + segundos
    while time.time() < fim:
        dados += ser.read(ser.in_waiting or 1)
    return dados.decode(errors="replace")


portas = list(list_ports.comports())
print("=== 1. Portas seriais encontradas ===")
if not portas:
    print("  NENHUMA porta serial no computador.")
for p in portas:
    marca = "  <-- parece o Pico" if p.vid in VIDS else ""
    print("  %s | VID=%s PID=%s | %s%s" % (
        p.device, hex(p.vid) if p.vid else None,
        hex(p.pid) if p.pid else None, p.description, marca))

pico = [p.device for p in portas if p.vid in VIDS]
print("\n=== 2. Resultado ===")
if not pico:
    print("  O Windows nao esta vendo o Pico. Verifique o cabo USB (precisa ser")
    print("  cabo de dados) e se a unidade CIRCUITPY aparece no Explorador.")
elif len(pico) == 1:
    print("  So UMA porta do Pico apareceu (deveriam ser duas).")
    print("  -> O boot.py novo nao esta valendo: confira se ele foi copiado para")
    print("     a raiz da CIRCUITPY e DESCONECTE e RECONECTE o cabo USB.")
else:
    print("  Duas portas do Pico encontradas: o boot.py esta valendo.")

print("\n=== 3. Teste de comunicacao ===")
respondeu = False
for porta in pico:
    try:
        ser = serial.Serial(porta, 115200, timeout=0.2, write_timeout=1)
    except Exception as e:
        print("  %s: NAO ABRIU (%s)" % (porta, e))
        print("     -> outro programa esta usando a porta (script antigo, Thonny, Mu).")
        continue
    try:
        ser.write(b'\n{"id":0,"command":"hello"}\n')
        resp = ler(ser, 1.5)
        ok = False
        for linha in resp.splitlines():
            try:
                if json.loads(linha).get("device") == "pico-hid":
                    ok = True
            except Exception:
                pass
        if ok:
            respondeu = True
            print("  %s: firmware respondeu corretamente. %s" % (porta, resp.strip()))
        else:
            print("  %s: sem resposta do firmware. Reiniciando o code.py para ler o erro..." % porta)
            ser.write(b"\x03")          # Ctrl+C
            time.sleep(0.3)
            ser.write(b"\x04")          # Ctrl+D: recarrega o code.py
            texto = ler(ser, 4).strip()
            print("  ---- saida da placa ----")
            print("  " + (texto.replace("\n", "\n  ") if texto else "(nada)"))
            print("  ------------------------")
    finally:
        ser.close()

print("\n=== 4. Conclusao ===")
if respondeu:
    print("  A placa esta funcionando. Abra o main.py de novo; se continuar")
    print("  desconectado, feche qualquer outro programa que use a placa.")
else:
    print("  A placa nao respondeu. Envie todo o texto acima para analise.")
input("\nPressione Enter para sair...")
