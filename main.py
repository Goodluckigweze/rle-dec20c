"""Fastest run-length encoder for one line of lowercase letters.

Reads the only file in /input (<id>.in) and writes the encoding to
/output/<id>.out, e.g. aaabbc -> a3b2c1.

Method (adaptive, chosen by run density sampled from three windows):
  * Boundary mask: XOR the whole line, read as one big integer, with
    itself shifted by one byte.  Byte i of the result is zero exactly
    when letter i repeats letter i-1, and non-zero at every run start.
    That is a C-speed scan with no per-letter Python work.
  * All-singleton lines (no zero byte in the mask) are finished by
    slice-interleaving the letters with '1' counts.
  * Otherwise the mask is translated to '|' run separators, interleaved
    with the letters by slice assignment, split into runs, and each run
    is mapped through a prebuilt table (letter + count) with map/join,
    so the per-run work also stays in C.  Runs longer than the table
    fall through dict.__missing__ and are formatted directly.
  * Mid-density lines (roughly every second to fourth letter starts a
    run) are cheaper with a tight plain loop over the bytes, appending
    prebuilt letter+count pieces; the sampler routes those there.
  * A single run of one letter is answered from a byte count.

Only the table the chosen path needs is built, and only for large
inputs, so tiny tests pay no setup beyond reading the file.
"""

from os import listdir, makedirs

# Translate table for the boundary mask: 0 (same letter as before) stays
# 0, every non-zero byte (a run start) becomes the separator '|'.
_MARK = b"\x00" + b"|" * 255


class _RunTable(dict):
    """Maps an interleaved run key to its encoding.

    Keys look like 'a', 'a\\x00a', 'a\\x00a\\x00a' (the run's letters with
    the zero mask bytes still between them), so a key of length 2L-1 is
    a run of L copies of its first letter.  The table prebuilds L up to
    16; longer runs land here and are formatted on the spot.
    """

    def __missing__(self, key):
        return key[:1] + str((len(key) + 1) // 2)


def _masked(data):
    """Encode via the XOR-shift boundary mask, split and table map."""
    n = len(data)
    x = int.from_bytes(data)
    diff = (x ^ (x >> 8)).to_bytes(n)
    if b"\x00" not in diff:
        # No letter repeats its predecessor: every count is 1.
        buf = bytearray(2 * n)
        buf[0::2] = data
        buf[1::2] = b"1" * n
        return bytes(buf)
    table = _RunTable()
    table[""] = ""
    for code in range(97, 123):
        ch = chr(code)
        key = ch
        table[key] = ch + "1"
        for length in range(2, 17):
            key = key + "\x00" + ch
            table[key] = ch + str(length)
    buf = bytearray(2 * n)
    buf[0::2] = diff.translate(_MARK)
    buf[1::2] = data
    text = bytes(buf).decode("latin1")
    return "".join(map(table.__getitem__, text.split("|"))).encode()


def _plain(data):
    """Encode with a tight loop, appending prebuilt letter+count pieces."""
    table = [None] * 256
    for code in range(97, 123):
        table[code] = [bytes([code]) + str(length).encode()
                       for length in range(17)]
    parts = []
    append = parts.append
    prev = data[0]
    count = 1
    for code in data[1:]:
        if code != prev:
            try:
                append(table[prev][count])
            except (IndexError, TypeError):
                append(bytes([prev]) + str(count).encode())
            prev = code
            count = 1
        else:
            count += 1
    try:
        append(table[prev][count])
    except (IndexError, TypeError):
        append(bytes([prev]) + str(count).encode())
    return b"".join(parts)


def _small(data):
    """Encode a short line directly, building no tables."""
    parts = []
    prev = data[0]
    count = 1
    for code in data[1:]:
        if code != prev:
            parts.append(bytes([prev]) + str(count).encode())
            prev = code
            count = 1
        else:
            count += 1
    parts.append(bytes([prev]) + str(count).encode())
    return b"".join(parts)


def _run_density(data):
    """Estimate runs per letter from the start, middle and end windows."""
    n = len(data)
    runs = 0
    total = 0
    for start in (0, n // 2, n - 4096):
        window = data[start:start + 4096]
        x = int.from_bytes(window)
        diff = (x ^ (x >> 8)).to_bytes(len(window))
        runs += len(window) - diff.count(b"\x00")
        total += len(window)
    return runs / total


def encode(data):
    """Return the run-length encoding of lowercase-letter bytes."""
    n = len(data)
    if n == 0:
        return b""
    if n < 8192:
        return _small(data)
    density = _run_density(data)
    if density < 0.02:
        # Possibly one long run; a single C count settles it.
        if data.count(data[:1]) == n:
            return data[:1] + str(n).encode()
        return _masked(data)
    if density <= 0.28 or density >= 0.80:
        return _masked(data)
    return _plain(data)


def main():
    names = listdir("/input")
    name = next((n for n in names if n.endswith(".in")), names[0])
    stem = name[:-3] if name.endswith(".in") else name
    with open("/input/" + name, "rb") as handle:
        raw = handle.read()
    data = raw.rstrip(b"\r\n")
    answer = encode(data)
    try:
        out = open("/output/" + stem + ".out", "wb")
    except FileNotFoundError:
        makedirs("/output", exist_ok=True)
        out = open("/output/" + stem + ".out", "wb")
    with out:
        out.write(answer)
        out.write(b"\n")


if __name__ == "__main__":
    main()
