from enum import IntEnum


class CloseCode(IntEnum):
    """Same meanings as the Voice platform where they overlap, so clients share one error table."""

    NORMAL = 1000
    PROTOCOL = 4400  # first message wasn't session_start
    BAD_TICKET = 4401
    OUT_OF_MINUTES = 4402  # allowance or the 1-hour session cap reached
    START_TIMEOUT = 4408
    DUPLICATE = 4409
    BAD_REFERENCE = 4422  # no usable face in the reference photo
    BUSY = 4429
