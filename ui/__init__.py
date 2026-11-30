# ui/__init__.py
from ui.main_window          import MainWindow
from ui.live_module          import LiveModule
from ui.analyse_module       import AnalyseModule
from ui.alertes_module       import AlertesModule
from ui.dashboard_module     import DashboardModule
from ui.enregistrement_module import EnregistrementModule

__all__ = ["MainWindow","LiveModule","AnalyseModule",
           "AlertesModule","DashboardModule","EnregistrementModule"]