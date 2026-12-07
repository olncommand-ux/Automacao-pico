# code.py - laco principal do firmware (CircuitPython, Raspberry Pi Pico RP2040).
# Recebe comandos JSON (um por linha) pela porta serial de DADOS, executa as
# acoes HID sem bloquear e devolve confirmacoes. Protocolo descrito no README.
import json
import time

import usb_cdc

from command_parser import STEP_COMMANDS, ProtocolError, compile_steps
from hid_controller import HIDController

DEVICE = "pico-hid"
FW_VERSION = "1.0.0"
PROTO = 1
MAX_LINE = 16384          # bytes por mensagem
DEFAULT_HOST_TIMEOUT = 5000  # ms sem mensagens do PC -> solta tudo


def now_ms():
    return time.monotonic_ns() // 1000000


class Runner:
    """Executa UMA sequencia por vez, sem bloquear o laco principal."""

    def __init__(self, hid):
        self.hid = hid
        self.ops = None
        self.pc = 0
        self.run_id = None
        self.wait_until = 0
        self.started = 0
        self.completed = 0

    @property
    def busy(self):
        return self.ops is not None

    def start(self, run_id, ops, now):
        self.ops = ops
        self.pc = 0
        self.run_id = run_id
        self.wait_until = now
        self.started = now

    def _finish(self, reason, now):
        info = {"type": "done", "id": self.run_id, "reason": reason,
                "elapsed_ms": now - self.started}
        self.ops = None
        if reason == "completed":
            self.completed += 1
        else:
            self.hid.release_all()
        return info

    def abort(self, reason, now):
        if self.ops is None:
            self.hid.release_all()
            return None
        return self._finish(reason, now)

    def tick(self, now):
        if self.ops is None or now < self.wait_until:
            return None
        hid = self.hid
        budget = 32  # devolve o controle ao laco para ler a serial
        while budget:
            budget -= 1
            if self.pc >= len(self.ops):
                return self._finish("completed", now)
            op, arg = self.ops[self.pc]
            self.pc += 1
            if op == "w":
                # agenda a partir do instante previsto (evita acumular atraso)
                base = self.wait_until if 0 <= now - self.wait_until < 20 else now
                self.wait_until = base + arg
                return None
            elif op == "kd":
                hid.key_down(arg)
            elif op == "ku":
                hid.key_up(arg)
            elif op == "mv":
                hid.mouse_move(arg[0], arg[1])
            elif op == "md":
                hid.mouse_down(arg)
            elif op == "mu":
                hid.mouse_up(arg)
            elif op == "sc":
                hid.mouse_scroll(arg)
        return None


def main():
    serial = usb_cdc.data
    if serial is None:
        print("ERRO: porta de dados ausente. Copie o boot.py e reconecte o USB.")
        while True:
            time.sleep(1)
    serial.timeout = 0
    serial.write_timeout = 0.2

    led = None
    try:
        import board
        import digitalio
        led = digitalio.DigitalInOut(board.LED)
        led.direction = digitalio.Direction.OUTPUT
    except Exception:
        led = None

    hid = HIDController()
    runner = Runner(hid)
    state = {"host_timeout": DEFAULT_HOST_TIMEOUT}
    buf = b""
    overflow = False
    last_rx = now_ms()
    boot_ms = last_rx

    def send(obj):
        try:
            serial.write((json.dumps(obj) + "\n").encode())
        except Exception:
            pass  # PC nao esta lendo; o watchdog cuida do resto

    def status():
        return {"state": "running" if runner.busy else "idle",
                "run_id": runner.run_id if runner.busy else None,
                "completed": runner.completed, "held": hid.held(),
                "uptime_ms": now_ms() - boot_ms}

    def handle(line):
        try:
            msg = json.loads(line.decode("utf-8"))
            if not isinstance(msg, dict):
                raise ValueError()
        except Exception:
            send({"type": "error", "id": None, "code": "bad_json",
                  "message": "mensagem nao e um objeto JSON valido"})
            return
        mid = msg.get("id")
        cmd = msg.get("command")
        now = now_ms()
        try:
            if cmd == "stop":  # parada de emergencia: prioridade maxima
                info = runner.abort("stopped", now)
                hid.release_all()
                if info:
                    send(info)
                res = status()
            elif cmd == "ping" or cmd == "status":
                res = status()
            elif cmd == "hello":
                if "host_timeout_ms" in msg:
                    t = msg["host_timeout_ms"]
                    if isinstance(t, bool) or not isinstance(t, int) or t < 0:
                        raise ProtocolError("bad_value", "host_timeout_ms invalido")
                    state["host_timeout"] = t
                res = status()
                res["device"] = DEVICE
                res["fw"] = FW_VERSION
                res["proto"] = PROTO
            elif cmd == "release_all":
                if runner.busy:
                    raise ProtocolError("busy", "sequencia em andamento; use stop")
                hid.release_all()
                res = status()
            elif cmd == "seq" or cmd in STEP_COMMANDS:
                if runner.busy:
                    raise ProtocolError("busy", "ja existe uma sequencia em andamento")
                ops = compile_steps(msg.get("steps") if cmd == "seq" else [msg])
                runner.start(mid, ops, now)
                send({"type": "ack", "id": mid})
                return
            else:
                raise ProtocolError("unknown_command",
                                    "comando desconhecido: " + str(cmd))
        except ProtocolError as e:
            send({"type": "error", "id": mid, "code": e.code, "message": e.message})
            return
        except Exception as e:
            hid.release_all()
            send({"type": "error", "id": mid, "code": "internal", "message": str(e)})
            return
        res["type"] = "result"
        res["id"] = mid
        send(res)

    led_on = False
    while True:
        now = now_ms()

        # 1) serial primeiro: um "stop" sempre passa na frente da execucao
        n = serial.in_waiting
        if n:
            buf += serial.read(n)
            last_rx = now
            while True:
                i = buf.find(b"\n")
                if i < 0:
                    break
                line = buf[:i].strip()
                buf = buf[i + 1:]
                if overflow:
                    overflow = False
                    send({"type": "error", "id": None, "code": "too_long",
                          "message": "mensagem maior que %d bytes" % MAX_LINE})
                elif line:
                    handle(line)
            if len(buf) > MAX_LINE:
                buf = b""
                overflow = True

        # 2) watchdog: PC sumiu com algo pressionado/em execucao -> solta tudo
        if runner.busy or hid.held():
            t = state["host_timeout"]
            if (not serial.connected) or (t and now - last_rx > t):
                info = runner.abort("host_lost", now)
                hid.release_all()
                if info:
                    send(info)

        # 3) executa o proximo trecho da sequencia
        try:
            info = runner.tick(now)
        except Exception as e:
            info = runner.abort("error", now_ms())
            if info:
                info["message"] = str(e)
        if info:
            send(info)

        if led is not None and led_on != runner.busy:
            led_on = runner.busy
            led.value = led_on


main()
