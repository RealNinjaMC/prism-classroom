from typing import Protocol

SUPPORTED = {"kan_Knda": "Kannada", "hin_Deva": "Hindi"}


class Translator(Protocol):
    def translate(self, texts: list[str], target: str) -> list[str]: ...
