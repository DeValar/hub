"""The frame of a JPEG file: its width and height in pixels and whether it is shown turned a quarter (the EXIF mark). One reading
for everyone who needs it (the feed's picture boxes, the "Files" thumbnails): only the head of the file is read — the frame
header comes right after the tables and the EXIF block, a few KB in — never the whole picture."""

WINDOW = 64 * 1024   # how much of the head is read; a frame header further in is "not found", not a longer read


def frame(data):
    """(width, height, turned) from the head of a JPEG (its bytes from the start of the file), or None when there is no frame
    header in it: not a JPEG, cut short, or further than the bytes given. turned — the EXIF block says orientation 5-8: the
    browser shows the picture with width and height swapped, they are given as the file's frame has them."""
    if data[:2] != b"\xff\xd8":
        return None
    i, turned = 2, False
    while i + 4 <= len(data):   # segments up to the frame header (SOF0-SOF15 but DHT, JPG, DAC)
        if data[i] != 0xFF:
            i += 1
            continue
        marker = data[i + 1]
        if marker == 0xFF:
            i += 1
        elif marker in (0x01, 0xD8) or 0xD0 <= marker <= 0xD7:
            i += 2
        elif 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
            if i + 9 > len(data):
                return None
            return int.from_bytes(data[i + 7:i + 9], "big"), int.from_bytes(data[i + 5:i + 7], "big"), turned
        else:
            end = i + 2 + int.from_bytes(data[i + 2:i + 4], "big")
            if marker == 0xE1 and data[i + 4:i + 10] == b"Exif\0\0":
                turned = _turned(data[i + 10:end])
            i = end
    return None


def read(f):
    """frame() of an open binary file, reading no more than WINDOW bytes from its start."""
    f.seek(0)
    return frame(f.read(WINDOW))


def _turned(tiff):
    """Whether the EXIF block (a TIFF) says the picture is shown turned a quarter (orientation 5-8)."""
    try:
        order = "little" if tiff[:2] == b"II" else "big"
        at = int.from_bytes(tiff[4:8], order)
        for n in range(int.from_bytes(tiff[at:at + 2], order)):
            entry = tiff[at + 2 + 12 * n:at + 14 + 12 * n]
            if len(entry) < 12:   # the block ends before the count it claims (up to 65535): nothing more to read
                break
            if int.from_bytes(entry[:2], order) == 0x0112:
                return int.from_bytes(entry[8:10], order) in (5, 6, 7, 8)
    except (ValueError, IndexError):
        pass
    return False
