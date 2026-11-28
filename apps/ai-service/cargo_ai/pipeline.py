from .parser import baseline, read_pages
from .providers import ChatProvider, MockProvider, grounded
from .schema import Mode, Result


def extract(data: bytes, mime: str, mode: Mode = "baseline") -> Result:
    lines, pages, preview = read_pages(data, mime)
    if mode == "baseline":
        fields, evidence, warnings = baseline(lines)
        model = "label-parser-v1"
    else:
        provider = MockProvider() if mode == "mock" else ChatProvider()
        fields, evidence, warnings = grounded(provider, lines)
        model = provider.model
    return Result(
        fields=fields,
        evidence=evidence,
        warnings=warnings,
        pages=pages,
        mode=mode,
        model=model,
        preview=preview,
    )
