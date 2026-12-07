"""teclas_vk.py - converte nomes de tecla (os mesmos usados no funcoes.json,
ex.: "F12", "A", "KEYPAD_ONE", "SPACE") no codigo virtual do Windows (VK).
Usado pelo atalho global START/PAUSE e para reconhecer as teclas que a
propria placa esta enviando."""

_ALIASES = {
    "ESC": "ESCAPE", "SPACEBAR": "SPACE", "RETURN": "ENTER", "DEL": "DELETE",
    "INS": "INSERT", "PGUP": "PAGE_UP", "PGDN": "PAGE_DOWN", "BREAK": "PAUSE", "SCROLL": "SCROLL_LOCK", "SCROLLLOCK": "SCROLL_LOCK",
    "CTRL": "CONTROL", "UP": "UP_ARROW", "DOWN": "DOWN_ARROW",
    "LEFT": "LEFT_ARROW", "RIGHT": "RIGHT_ARROW",
}

_VK = {
    "BACKSPACE": 0x08, "TAB": 0x09, "ENTER": 0x0D, "SHIFT": 0x10, "CONTROL": 0x11,
    "ALT": 0x12, "PAUSE": 0x13, "CAPS_LOCK": 0x14, "ESCAPE": 0x1B, "SPACE": 0x20,
    "PAGE_UP": 0x21, "PAGE_DOWN": 0x22, "END": 0x23, "HOME": 0x24,
    "LEFT_ARROW": 0x25, "UP_ARROW": 0x26, "RIGHT_ARROW": 0x27, "DOWN_ARROW": 0x28,
    "INSERT": 0x2D, "DELETE": 0x2E, "SCROLL_LOCK": 0x91,
}
for _i in range(1, 25):
    _VK["F%d" % _i] = 0x6F + _i                     # F1 = 0x70
for _c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
    _VK[_c] = ord(_c)
for _n, _nome in enumerate(("ZERO", "ONE", "TWO", "THREE", "FOUR",
                            "FIVE", "SIX", "SEVEN", "EIGHT", "NINE")):
    _VK[str(_n)] = 0x30 + _n
    _VK[_nome] = 0x30 + _n
    _VK["KEYPAD_" + _nome] = 0x60 + _n                # teclado numerico


def normalizar(nome):
    n = str(nome or "").strip().upper().replace(" ", "_")
    return _ALIASES.get(n, n)


def vk(nome):
    """Codigo VK da tecla, ou None se o nome nao for conhecido."""
    return _VK.get(normalizar(nome))


def conhecida(nome):
    return vk(nome) is not None
