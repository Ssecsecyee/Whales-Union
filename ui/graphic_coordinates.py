"""Read only bounded, packed numeric arrays from version-1 saved graphic boxes."""

import base64
import math
import struct
import zlib

from saved_graphic import MAX_COORDINATE, MAX_SAVED_LINES, MAX_SAVED_POINTS


MAX_INDICES = 40000


def _array(payload: str, header: bytes, item_bytes: int, limit: int, ranks: tuple[int, ...]):
    # The packed representation is a file-format subset, not an expression evaluator.
    if len(payload) > 512 * 1024:
        raise ValueError("Saved array exceeds the encoded size limit")
    compact = "".join(payload.split())
    if not compact.startswith("1:"):
        raise ValueError("Unknown saved array version")
    try:
        packed = base64.b64decode(compact[2:], validate=True)
        stream = zlib.decompressobj()
        data = stream.decompress(packed, 10 + max(ranks) * 4 + limit * item_bytes)
    except zlib.error as exc:
        raise ValueError("Invalid compressed array") from exc
    if not stream.eof or stream.unused_data or stream.unconsumed_tail or not data.startswith(header):
        raise ValueError("Incomplete or unsupported saved array")
    if len(data) < 9:
        raise ValueError("Missing array rank")
    rank = struct.unpack_from("<I", data, 5)[0]
    offset = 9 + 4 * rank
    if rank not in ranks or len(data) < offset:
        raise ValueError("Invalid saved array rank")
    shape = struct.unpack_from(f"<{rank}I", data, 9)
    if not all(shape) or not 1 <= math.prod(shape) <= limit or len(data) != offset + math.prod(shape) * item_bytes:
        raise ValueError("Invalid saved array shape")
    return shape, memoryview(data)[offset:]


def decode_coordinates(payload: str, dimension: int) -> tuple:
    if dimension not in (2, 3):
        raise ValueError("Invalid coordinate dimension")
    shape, values = _array(payload, b"!boRe", 8, MAX_SAVED_POINTS * dimension, (2, 3))
    if shape[-1] != dimension or (len(shape) == 3 and shape[0] > MAX_SAVED_LINES):
        raise ValueError("Coordinate dimension or path count mismatch")
    points = tuple(struct.iter_unpack(f"<{dimension}d", values))
    if any(not -MAX_COORDINATE <= value <= MAX_COORDINATE for point in points for value in point):
        raise ValueError("Invalid coordinate")
    if len(shape) == 2:
        return points
    return tuple(points[i:i + shape[1]] for i in range(0, len(points), shape[1]))


def decode_indices(payload: str) -> tuple:
    shape, values = _array(payload, b"!boRn", 4, MAX_INDICES, (1, 2))
    if len(shape) == 2 and not 3 <= shape[1] <= 8:
        raise ValueError("Unsupported polygon size")
    indices = tuple(index for (index,) in struct.iter_unpack("<i", values))
    if min(indices) < 1 or max(indices) > MAX_SAVED_POINTS:
        raise ValueError("Index out of range")
    if len(shape) == 1:
        return indices
    return tuple(indices[i:i + shape[1]] for i in range(0, len(indices), shape[1]))
