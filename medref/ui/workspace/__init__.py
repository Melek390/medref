"""The three-pane search workspace."""
from medref.ui.workspace.detail_pane import DetailPane
from medref.ui.workspace.results_view import ResultsView
from medref.ui.workspace.search_panel import SearchPanel
from medref.ui.workspace.table_model import ArticleTableModel

__all__ = ["ArticleTableModel", "DetailPane", "ResultsView", "SearchPanel"]
