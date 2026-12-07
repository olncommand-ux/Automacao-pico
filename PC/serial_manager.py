"""serial_manager.py - conexao com o Pico: deteccao da porta, handshake,
envio de comandos com confirmacao, timeout e reconexao automatica."""
import json
import logging
import queue
import threading
import time

import serial
from serial.tools import list_ports

import config

log = logging.getLogger("serial")


class PicoError(Exception):
    """Erro devolvido pelo Pico (comando invalido, ocupado, etc.)."""

    def __init__(self, code, message):
        super().__init__("%s: %s" % (code, message))
        self.code = code


class NotConnected(Exception):
    pass


class SerialManager:
    def __init__(self, on_connection=None):
        self._on_connection = on_connection or (lambda ok, info: None)
        self._ser = None
        self._write_lock = threading.Lock()
        self._state_lock = threading.Lock()
        self._pending = {}
        self._next_id = 1
        self._closing = threading.Event()
        self._thread = None
        self.info = None

    @property
    def connected(self):
        return self._ser is not None

    def start(self):
        self._thread = threading.Thread(target=self._run, daemon=True, name="serial")
        self._thread.start()

    def close(self):
        self._closing.set()
        self._drop()
        if self._thread:
            self._thread.join(timeout=2)

    # ------------------------------------------------------------ comandos
    def request(self, command, timeout=None, **params):
        """Comando de resposta imediata (ping, status, stop...)."""
        return self._call(command, params, False, timeout or config.ACK_TIMEOUT_S)

    def execute(self, command, done_timeout, **params):
        """Comando de acao: espera o 'ack' e depois o 'done'. Retorna o 'done'."""
        return self._call(command, params, True, done_timeout)

    def _call(self, command, params, wait_done, timeout):
        q = queue.Queue()
        with self._write_lock:
            ser = self._ser
            if ser is None:
                raise NotConnected("Pico desconectado")
            mid = self._next_id
            self._next_id += 1
            self._pending[mid] = q
            payload = dict(params, id=mid, command=command)
            try:
                ser.write((json.dumps(payload) + "\n").encode())
            except (serial.SerialException, OSError) as e:
                self._pending.pop(mid, None)
                self._drop()
                raise NotConnected("falha ao enviar: %s" % e)
        try:
            msg = self._wait(q, config.ACK_TIMEOUT_S if wait_done else timeout, command)
            if wait_done:
                if msg.get("type") != "ack":
                    return msg
                msg = self._wait(q, timeout, command)
            return msg
        finally:
            self._pending.pop(mid, None)

    @staticmethod
    def _wait(q, timeout, command):
        try:
            msg = q.get(timeout=timeout)
        except queue.Empty:
            raise TimeoutError("sem resposta do Pico para '%s'" % command)
        if msg is None:
            raise NotConnected("conexao perdida durante '%s'" % command)
        if msg.get("type") == "error":
            raise PicoError(msg.get("code", "?"), msg.get("message", ""))
        return msg

    # ------------------------------------------------------------ leitura
    def _run(self):
        buf = b""
        while not self._closing.is_set():
            ser = self._ser
            if ser is None:
                buf = b""
                if not self._connect():
                    self._closing.wait(config.RECONNECT_S)
                continue
            try:
                data = ser.read(ser.in_waiting or 1)
            except (serial.SerialException, OSError, TypeError, AttributeError):
                self._drop()
                continue
            if not data:
                continue
            buf += data
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                self._dispatch(line)

    def _dispatch(self, line):
        try:
            msg = json.loads(line.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return
        if not isinstance(msg, dict):
            return
        q = self._pending.get(msg.get("id"))
        if q is not None:
            q.put(msg)
        elif msg.get("type") == "error":
            log.warning("erro do Pico sem destinatario: %s", msg)

    def _candidates(self):
        if config.PORT:
            return [config.PORT]
        return [p.device for p in list_ports.comports() if p.vid in config.PICO_VIDS]

    def _connect(self):
        for port in self._candidates():
            ser = None
            try:
                ser = serial.Serial(port, 115200, timeout=0.2, write_timeout=1)
                info = self._handshake(ser)
                if info:
                    self.info = dict(info, port=port)
                    self._ser = ser
                    log.info("conectado em %s: %s", port, info)
                    self._on_connection(True, self.info)
                    return True
                ser.close()
            except (serial.SerialException, OSError) as e:
                log.debug("porta %s indisponivel: %s", port, e)
                if ser is not None:
                    try:
                        ser.close()
                    except Exception:
                        pass
        return False

    @staticmethod
    def _handshake(ser):
        """Identifica a placa: so aceita quem responder 'hello' corretamente."""
        ser.reset_input_buffer()
        hello = {"id": 0, "command": "hello", "host_timeout_ms": config.HOST_TIMEOUT_MS}
        ser.write(("\n" + json.dumps(hello) + "\n").encode())
        buf = b""
        end = time.time() + 1.5
        while time.time() < end:
            buf += ser.read(ser.in_waiting or 1)
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                try:
                    msg = json.loads(line.decode("utf-8"))
                except (ValueError, UnicodeDecodeError):
                    continue
                if isinstance(msg, dict) and msg.get("device") == config.DEVICE_NAME:
                    return msg
        return None

    def _drop(self):
        with self._state_lock:
            ser, self._ser = self._ser, None
            if ser is None:
                return
            try:
                ser.close()
            except Exception:
                pass
            for q in list(self._pending.values()):
                q.put(None)
        log.warning("conexao com o Pico perdida")
        self._on_connection(False, None)
