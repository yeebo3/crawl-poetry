class CrawlError(Exception):
    """Base exception for crawl and parse failures."""


class FetchError(CrawlError):
    """Network fetching failed."""


class ParseError(CrawlError):
    """HTML or JSON parsing failed."""


class CandidateMismatchError(CrawlError):
    """Fetched page does not match the expected poem entry."""

