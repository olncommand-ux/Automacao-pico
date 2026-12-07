# command_parser.py - valida os comandos recebidos e os converte em operacoes
# primitivas. Nada do que chega pela serial e executado como codigo: so os
# comandos desta lista existem.
from adafruit_hid.keycode import Keycode

MAX_STEPS = 400        # passos por sequencia
MAX_MS = 600000        # 10 min por espera/pressionamento
ABS_MAX = 32767
DEFAULT_PRESS_MS = 60

STEP_COMMANDS = (
    "key_down", "key_up", "key_press",
    "mouse_move", "mouse_down", "mouse_up", "mouse_click", "mouse_scroll",
    "wait",
)

_ALIASES = {
    "CTRL": "CONTROL", "LCTRL": "LEFT_CONTROL", "RCTRL": "RIGHT_CONTROL",
    "LSHIFT": "LEFT_SHIFT", "RSHIFT": "RIGHT_SHIFT",
    "LALT": "LEFT_ALT", "RALT": "RIGHT_ALT", "ALTGR": "RIGHT_ALT",
    "WIN": "GUI", "ESC": "ESCAPE", "DEL": "DELETE", "INS": "INSERT",
    "PGUP": "PAGE_UP", "PGDN": "PAGE_DOWN", "PRTSC": "PRINT_SCREEN",
    "UP": "UP_ARROW", "DOWN": "DOWN_ARROW",
    "LEFT": "LEFT_ARROW", "RIGHT": "RIGHT_ARROW",
    "SPACE": "SPACEBAR", "CAPS": "CAPS_LOCK",
    "0": "ZERO", "1": "ONE", "2": "TWO", "3": "THREE", "4": "FOUR",
    "5": "FIVE", "6": "SIX", "7": "SEVEN", "8": "EIGHT", "9": "NINE",
}

_BUTTONS = {"LEFT": 1, "RIGHT": 2, "MIDDLE": 4}


class ProtocolError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
        self.message = message


def _int(d, name, default=None, lo=0, hi=MAX_MS):
    v = d.get(name, default)
    if v is None:
        raise ProtocolError("missing_field", "campo obrigatorio: " + name)
    if isinstance(v, float) and v == int(v):
        v = int(v)
    if isinstance(v, bool) or not isinstance(v, int):
        raise ProtocolError("bad_value", name + " deve ser inteiro")
    if v < lo or v > hi:
        raise ProtocolError("bad_value", "%s fora da faixa %d..%d" % (name, lo, hi))
    return v


def _keycode(name):
    if not isinstance(name, str) or not name:
        raise ProtocolError("bad_key", "nome de tecla invalido")
    n = name.strip().upper().replace(" ", "_")
    n = _ALIASES.get(n, n)
    code = None if n.startswith("_") else getattr(Keycode, n, None)
    if isinstance(code, bool) or not isinstance(code, int):
        raise ProtocolError("bad_key", "tecla desconhecida: " + name)
    return code


def _keys(d):
    v = d.get("keys", d.get("key"))
    if isinstance(v, str):
        v = [v]
    if not isinstance(v, list) or not 1 <= len(v) <= 10:
        raise ProtocolError("bad_key", "informe 'key' ou 'keys' (1 a 10 teclas)")
    return tuple(_keycode(k) for k in v)


def _button(d):
    name = d.get("button", "LEFT")
    mask = _BUTTONS.get(name.upper()) if isinstance(name, str) else None
    if mask is None:
        raise ProtocolError("bad_button", "botao deve ser LEFT, RIGHT ou MIDDLE")
    return mask


def compile_steps(steps):
    """Lista de passos JSON -> lista de tuplas (op, arg). Levanta ProtocolError."""
    if not isinstance(steps, list) or not steps:
        raise ProtocolError("bad_steps", "'steps' deve ser uma lista nao vazia")
    if len(steps) > MAX_STEPS:
        raise ProtocolError("bad_steps", "maximo de %d passos" % MAX_STEPS)
    ops = []
    for s in steps:
        if not isinstance(s, dict):
            raise ProtocolError("bad_steps", "cada passo deve ser um objeto")
        cmd = s.get("command")
        if cmd == "wait":
            ops.append(("w", _int(s, "ms")))
        elif cmd == "key_down":
            ops.append(("kd", _keys(s)))
        elif cmd == "key_up":
            ops.append(("ku", _keys(s)))
        elif cmd == "key_press":
            k = _keys(s)
            ops.append(("kd", k))
            ops.append(("w", _int(s, "duration_ms", DEFAULT_PRESS_MS)))
            ops.append(("ku", k))
        elif cmd == "mouse_move":
            ops.append(("mv", (_int(s, "x", hi=ABS_MAX), _int(s, "y", hi=ABS_MAX))))
        elif cmd == "mouse_down":
            ops.append(("md", _button(s)))
        elif cmd == "mouse_up":
            ops.append(("mu", _button(s)))
        elif cmd == "mouse_click":
            b = _button(s)
            ops.append(("md", b))
            ops.append(("w", _int(s, "duration_ms", DEFAULT_PRESS_MS)))
            ops.append(("mu", b))
        elif cmd == "mouse_scroll":
            ops.append(("sc", _int(s, "amount", lo=-127, hi=127)))
        else:
            raise ProtocolError("unknown_command", "comando desconhecido: " + str(cmd))
        after = _int(s, "after_ms", 0)
        if after:
            ops.append(("w", after))
    return ops
