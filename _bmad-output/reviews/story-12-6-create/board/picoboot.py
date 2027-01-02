"""Save and program an RP2040 in BOOTSEL mode over USB, without its drive (macOS does not always mount it).

  python3 -I picoboot.py save <file>      the whole flash (2 MB)
  python3 -I picoboot.py flash <uf2>      erases the sectors of the program, writes, compares, starts it
Uses libusb of Homebrew and the PICOBOOT interface of the boot ROM. Exactly one board may be in BOOTSEL mode.
"""
import ctypes as c, struct, sys

usb = c.CDLL("/opt/homebrew/lib/libusb-1.0.dylib")
usb.libusb_open_device_with_vid_pid.restype = c.c_void_p
usb.libusb_open_device_with_vid_pid.argtypes = [c.c_void_p, c.c_uint16, c.c_uint16]
usb.libusb_get_device_list.argtypes = [c.c_void_p, c.POINTER(c.POINTER(c.c_void_p))]
usb.libusb_get_device_list.restype = c.c_ssize_t
usb.libusb_get_device_descriptor.argtypes = [c.c_void_p, c.c_char_p]
usb.libusb_claim_interface.argtypes = [c.c_void_p, c.c_int]
usb.libusb_clear_halt.argtypes = [c.c_void_p, c.c_ubyte]
usb.libusb_control_transfer.argtypes = [c.c_void_p, c.c_uint8, c.c_uint8, c.c_uint16, c.c_uint16, c.c_char_p, c.c_uint16, c.c_uint]
usb.libusb_bulk_transfer.argtypes = [c.c_void_p, c.c_ubyte, c.c_char_p, c.c_int, c.POINTER(c.c_int), c.c_uint]
FLASH, SIZE, SECTOR, OUT, IN = 0x10000000, 2 * 1024 * 1024, 4096, 3, 0x84

assert usb.libusb_init(None) == 0
found = c.POINTER(c.c_void_p)()
boards = 0
for i in range(usb.libusb_get_device_list(None, c.byref(found))):
    d = c.create_string_buffer(18)
    usb.libusb_get_device_descriptor(found[i], d)
    boards += struct.unpack_from("<HH", d.raw, 8) == (0x2E8A, 0x0003)
if boards != 1:
    sys.exit(f"{boards} boards in BOOTSEL mode, one is needed")
dev = usb.libusb_open_device_with_vid_pid(None, 0x2E8A, 0x0003)
if not dev or usb.libusb_claim_interface(dev, 1):
    sys.exit("the board cannot be opened")
for end in (OUT, IN):
    usb.libusb_clear_halt(dev, end)
usb.libusb_control_transfer(dev, 0x41, 0x41, 0, 1, None, 0, 1000)  # interface reset
token = 0


def bulk(end, data, size):
    buf, n = c.create_string_buffer(data, max(size, 1)) if data is not None else c.create_string_buffer(max(size, 1)), c.c_int()
    error = usb.libusb_bulk_transfer(dev, end, buf, size, c.byref(n), 10000)
    if error or n.value != size:
        sys.exit(f"USB error {error}, {n.value} of {size} B")
    return buf.raw[:size]


def command(code, args=b"", data=None, read=0):
    global token
    token += 1
    bulk(OUT, struct.pack("<IIBBHI16s", 0x431FD10B, token, code, len(args), 0, len(data or b"") or read, args), 32)
    if read:
        got = bulk(IN, None, read)
        bulk(OUT, b"", 0)
        return got
    if data:
        bulk(OUT, data, len(data))
    bulk(IN, None, 0)


def read(address, size):
    return b"".join(command(0x84, struct.pack("<II", a, min(4096, address + size - a)), read=min(4096, address + size - a))
                    for a in range(address, address + size, 4096))


command(0x01, b"\x01")  # exclusive access
command(0x06)           # leave XIP
if sys.argv[1] == "save":
    image = read(FLASH, SIZE)
    open(sys.argv[2], "wb").write(image)
    print(f"saved {len(image)} B, {sum(image[i:i + SECTOR] != bytes([255]) * SECTOR for i in range(0, SIZE, SECTOR))} sectors in use")
elif sys.argv[1] == "flash":
    raw, pages = open(sys.argv[2], "rb").read(), {}
    for i in range(0, len(raw), 512):
        m0, m1, _, address, size = struct.unpack_from("<5I", raw, i)
        assert (m0, m1, size) == (0x0A324655, 0x9E5D5157, 256) and FLASH <= address < FLASH + SIZE
        pages[address] = raw[i + 32:i + 32 + size]
    sectors = sorted({a // SECTOR * SECTOR for a in pages})
    for s in sectors:
        command(0x03, struct.pack("<II", s, SECTOR))
        data = b"".join(pages.get(s + k, b"\xff" * 256) for k in range(0, SECTOR, 256))
        command(0x05, struct.pack("<II", s, SECTOR), data)
        if read(s, SECTOR) != data:
            sys.exit(f"{s:#x} differs after writing")
    command(0x02, struct.pack("<III", 0, 0x20042000, 500))  # restart
    print(f"{len(sectors)} sectors written and compared, the board restarts")
