# boot.py - executado UMA vez quando o Pico e energizado (CircuitPython).
# Alteracoes aqui so valem depois de DESCONECTAR e RECONECTAR o cabo USB.
import usb_cdc
import usb_hid

try:
    import usb_midi
    usb_midi.disable()  # nao usado; libera endpoints USB
except Exception:
    pass

# console = REPL/prints (depuracao) | data = canal exclusivo do protocolo JSON
usb_cdc.enable(console=True, data=True)

# Mouse ABSOLUTO: X e Y de 0 a 32767 (0 = borda esquerda/superior da tela
# principal, 32767 = borda direita/inferior). Relatorio de 6 bytes:
# [botoes][X lo][X hi][Y lo][Y hi][roda]
ABS_MOUSE_REPORT_ID = 11
ABS_MOUSE_DESCRIPTOR = bytes((
    0x05, 0x01,        # Usage Page (Generic Desktop)
    0x09, 0x02,        # Usage (Mouse)
    0xA1, 0x01,        # Collection (Application)
    0x09, 0x01,        #   Usage (Pointer)
    0xA1, 0x00,        #   Collection (Physical)
    0x85, ABS_MOUSE_REPORT_ID,
    0x05, 0x09,        #     Usage Page (Button)
    0x19, 0x01,        #     Usage Minimum (1)
    0x29, 0x05,        #     Usage Maximum (5)
    0x15, 0x00,        #     Logical Minimum (0)
    0x25, 0x01,        #     Logical Maximum (1)
    0x95, 0x05,        #     Report Count (5)
    0x75, 0x01,        #     Report Size (1)
    0x81, 0x02,        #     Input (Data,Var,Abs)
    0x95, 0x01,        #     Report Count (1)
    0x75, 0x03,        #     Report Size (3)
    0x81, 0x03,        #     Input (Const) - preenchimento
    0x05, 0x01,        #     Usage Page (Generic Desktop)
    0x09, 0x30,        #     Usage (X)
    0x09, 0x31,        #     Usage (Y)
    0x15, 0x00,        #     Logical Minimum (0)
    0x26, 0xFF, 0x7F,  #     Logical Maximum (32767)
    0x75, 0x10,        #     Report Size (16)
    0x95, 0x02,        #     Report Count (2)
    0x81, 0x02,        #     Input (Data,Var,Abs)
    0x09, 0x38,        #     Usage (Wheel)
    0x15, 0x81,        #     Logical Minimum (-127)
    0x25, 0x7F,        #     Logical Maximum (127)
    0x75, 0x08,        #     Report Size (8)
    0x95, 0x01,        #     Report Count (1)
    0x81, 0x06,        #     Input (Data,Var,Rel)
    0xC0,              #   End Collection
    0xC0,              # End Collection
))

abs_mouse = usb_hid.Device(
    report_descriptor=ABS_MOUSE_DESCRIPTOR,
    usage_page=0x01,
    usage=0x02,
    report_ids=(ABS_MOUSE_REPORT_ID,),
    in_report_lengths=(6,),
    out_report_lengths=(0,),
)

usb_hid.enable((usb_hid.Device.KEYBOARD, abs_mouse))
