from collections.abc import Sequence

__all__ = ["add_vote_points", "check_record_file", "digest_media"]

def check_record_file(content: bytes, public_key: bytes, previous: bytes) -> list[bytes]: ...
def add_vote_points(
    options: Sequence[int],
    points: Sequence[int],
    option_count: int,
) -> list[int]: ...
def digest_media(content: bytes, count: int = 4) -> tuple[bytes, ...]: ...
