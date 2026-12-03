"""Stable artist-aware ordering for explicitly selected playlists."""

import heapq
import re
import unicodedata
from collections import deque

_NAME = re.compile(
    r"(?:mundart|charts-[a-z0-9-]{1,48}|"
    r"mundart-szene-[a-z0-9-]{1,48}-[a-f0-9]{10}|"
    r"energy-[a-z0-9-]+)\.m3u"
)


def valid_mix_names(value: object) -> bool:
    return (isinstance(value, list)
            and all(isinstance(name, str) and _NAME.fullmatch(name) for name in value)
            and len(value) == len(set(value)))


def mix_by_artist(matched: list[tuple[int, str, str, str]]) -> list[tuple[int, str, str, str]]:
    groups: dict[str, deque] = {}
    first: dict[str, int] = {}
    for index, entry in enumerate(matched):
        artist = " ".join(unicodedata.normalize("NFKC", entry[1]).casefold().split())
        artist = re.split(r"\s+(?:feat(?:uring)?\.?|ft\.?)\s+", artist, maxsplit=1)[0]
        if artist not in groups:
            groups[artist] = deque()
            first[artist] = index
        groups[artist].append(entry)

    heap = [(-len(group), first[artist], artist) for artist, group in groups.items()]
    heapq.heapify(heap)
    result = []
    previous = None
    while heap:
        count, index, artist = heapq.heappop(heap)
        if artist == previous and heap:
            other = heapq.heappop(heap)
            heapq.heappush(heap, (count, index, artist))
            count, index, artist = other
        result.append(groups[artist].popleft())
        previous = artist
        if count + 1 < 0:
            heapq.heappush(heap, (count + 1, index, artist))
    return result
