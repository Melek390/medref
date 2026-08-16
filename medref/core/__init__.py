"""Cross-cutting concerns: configuration and logging."""
from medref.core.config import APP_NAME, settings
from medref.core.logging import configure_logging, get_logger, log_file

__all__ = ["APP_NAME", "configure_logging", "get_logger", "log_file", "settings"]
