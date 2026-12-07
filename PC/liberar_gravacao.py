"""liberar_gravacao.py - tira a protecao contra gravacao da unidade CIRCUITPY
quando ela foi ativada pelo boot.py antigo da placa.
O boot.py antigo NAO e apagado: vira boot_antigo.py.
Feche o painel e o script antigo antes de rodar:   python liberar_gravacao.py"""
import time

import serial
from serial.tools import list_ports

VIDS = {0x239A, 0x2E8A}

CODIGO = b'''
import os
print("ARQUIVOS", os.listdir("/"))
try:
    os.rename("/boot.py", "/boot_antigo.py")
    print("RESULTADO_OK")
except OSError as e:
    print("RESULTADO_ERRO", e)
'''


def ler(ser, segundos):
    dados = b""
    fim = time.time() + segundos
    while time.time() < fim:
        dados += ser.read(ser.in_waiting or 1)
    return dados.decode(errors="replace")


portas = [p.device for p in list_ports.comports() if p.vid in VIDS]
if not portas:
    print("Nao encontrei a placa. Confira o cabo USB.")
resolvido = False
for porta in portas:
    try:
        ser = serial.Serial(porta, 115200, timeout=0.2, write_timeout=1)
    except Exception as e:
        print("%s: nao abriu (%s). Feche outros programas que usam a placa." % (porta, e))
        continue
    try:
        ser.write(b"\r\x03\x03")           # Ctrl+C: interrompe o code.py
        time.sleep(0.5)
        ser.write(b"\r\x03")
        time.sleep(0.3)
        ser.reset_input_buffer()
        ser.write(b"\r\x01")               # Ctrl+A: modo de execucao direta
        if "raw REPL" not in ler(ser, 2):
            print("%s: a placa nao entrou no modo de comandos." % porta)
            continue
        ser.write(CODIGO)
        ser.write(b"\x04")                 # Ctrl+D: executa
        resp = ler(ser, 2)
        ser.write(b"\x02")                 # Ctrl+B: sai do modo direto
        print("%s respondeu:\n%s" % (porta, resp.replace("\x04", "").strip()))
        if "RESULTADO_OK" in resp:
            resolvido = True
            break
    finally:
        ser.close()

print()
if resolvido:
    print("PRONTO. Agora DESCONECTE e RECONECTE o cabo USB.")
    print("A unidade CIRCUITPY deve aceitar gravacao: copie os 4 arquivos da pasta PICO.")
else:
    print("Nao consegui liberar. Copie todo o texto acima e envie para analise.")
input("\nPressione Enter para sair...")
