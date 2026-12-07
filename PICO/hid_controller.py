# hid_controller.py - camada fisica: unica parte do firmware que toca o USB HID.
import usb_hid
from adafruit_hid.keyboard import Keyboard

_FIRST_MODIFIER = 0xE0  # keycodes >= 0xE0 sao modificadores (CTRL, SHIFT, ALT, GUI)
_MAX_KEYS = 6           # limite do relatorio HID padrao (6 teclas + modificadores)


class HIDController:
    def __init__(self):
        self._kbd = Keyboard(usb_hid.devices)
        self._mouse = None
        for dev in usb_hid.devices:
            if dev.usage_page == 0x01 and dev.usage == 0x02:
                self._mouse = dev
        if self._mouse is None:
            raise RuntimeError("mouse absoluto ausente: copie o boot.py e reconecte o USB")
        self._keys = set()
        self._buttons = 0
        self._x = 16384
        self._y = 16384
        self._report = bytearray(6)

    # ---------------- teclado ----------------
    def key_down(self, codes):
        new = self._keys | set(codes)
        if sum(1 for c in new if c < _FIRST_MODIFIER) > _MAX_KEYS:
            raise ValueError("mais de 6 teclas simultaneas (limite do HID)")
        self._kbd.press(*codes)
        self._keys = new

    def key_up(self, codes):
        self._kbd.release(*codes)
        for c in codes:
            self._keys.discard(c)

    # ---------------- mouse absoluto ----------------
    def _send_mouse(self, wheel=0):
        r = self._report
        r[0] = self._buttons
        r[1] = self._x & 0xFF
        r[2] = (self._x >> 8) & 0xFF
        r[3] = self._y & 0xFF
        r[4] = (self._y >> 8) & 0xFF
        r[5] = wheel & 0xFF
        self._mouse.send_report(r)

    def mouse_move(self, x, y):
        """Posicao ABSOLUTA, 0..32767 em cada eixo."""
        self._x = x
        self._y = y
        self._send_mouse()

    def mouse_down(self, mask):
        self._buttons |= mask
        self._send_mouse()

    def mouse_up(self, mask):
        self._buttons &= ~mask
        self._send_mouse()

    def mouse_scroll(self, amount):
        self._send_mouse(amount)

    # ---------------- estado / seguranca ----------------
    def held(self):
        return len(self._keys) + (1 if self._buttons else 0)

    def release_all(self):
        """Solta tudo. Nunca propaga excecao: e o ultimo recurso em falhas."""
        try:
            self._kbd.release_all()
        except Exception:
            pass
        self._keys = set()
        self._buttons = 0
        try:
            self._send_mouse()
        except Exception:
            pass
