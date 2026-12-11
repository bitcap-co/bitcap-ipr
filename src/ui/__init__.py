# Copyright (C) 2024-2026 Matthew Wertman <matt@bitcap.co>
#
# This file is part of bitcap-ipr
# Licensed under the GNU General Public License v3.0; see LICENSE

from .About import Ui_IPRAbout
from .Configurator import Ui_Configurator
from .Confirmation import Ui_IPRConfirmation
from .MainWindow import Ui_MainWindow

__all__ = [
    "Ui_Configurator",
    "Ui_IPRAbout",
    "Ui_IPRConfirmation",
    "Ui_MainWindow",
]
