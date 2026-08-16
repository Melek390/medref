"""One controller per long-running concern, each talking to the UI by signal."""
from medref.runtime.controllers.downloads import DownloadController
from medref.runtime.controllers.keywords import KeywordController
from medref.runtime.controllers.resolve import ResolveController
from medref.runtime.controllers.search import SearchController

__all__ = [
    "DownloadController",
    "KeywordController",
    "ResolveController",
    "SearchController",
]
