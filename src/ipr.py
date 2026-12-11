# Copyright (C) 2024-2026 Matthew Wertman <matt@bitcap.co>
#
# This file is part of bitcap-ipr
# Licensed under the GNU General Public License v3.0; see LICENSE

import asyncio
import logging
import webbrowser
from enum import Enum, auto
from logging.handlers import RotatingFileHandler
from typing import Any, override

from pydantic import ValidationError
from PySide6.QtCore import (
    QCoreApplication,
    QDateTime,
    QEvent,
    QObject,
    QPoint,
    Qt,
    QTimer,
    QUrl,
)
from PySide6.QtGui import (
    QAction,
    QCursor,
    QDesktopServices,
    QHideEvent,
    QIcon,
    QPixmap,
    QShowEvent,
    QWindowStateChangeEvent,
)
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QComboBox,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QSystemTrayIcon,
    QWidget,
)
from qasync import asyncSlot

import ui.resources  # noqa F401
from config import IPRConfig
from iprabout import IPRAbout
from iprconfigurator import IPRConfigurator
from iprconfirmation import IPRConfirmation
from mod.ipr_asic import ASICClient
from mod.ipr_asic import settings as api_settings
from mod.ipr_asic.data import MinerData, MinerType
from mod.ipr_asic.errors import UnknownClientError
from mod.iprd import (
    IPRDController,
    IPRDControllerState,
    IPRDListener,
    IPRDServiceListener,
    IPRDSocket,
)
from mod.lm import IPReport, ListenerError, ListenerManager
from mod.networkmonitor import NetworkMonitor
from mod.powermonitor import PowerMonitor
from mod.updater import UpdateController
from ui import Ui_MainWindow
from ui.widgets import (
    FirmwareConfiguratorWidgets,
    IDTablePresetController,
    IDTablePresetWidgets,
    IPRMenubar,
    IPRMessage,
    IPRPresetSelector,
    IPRTableController,
    IPRTableWidgets,
    IPRTitlebar,
    MinerActionController,
    MinerActionDependencies,
    MinerConfiguratorController,
    MinerConfiguratorDependencies,
    MinerConfiguratorWidgets,
    PasswordConfiguratorWidgets,
    PoolConfiguratorWidgets,
    PoolPresetController,
    PoolPresetWidgets,
    SocketPresetController,
    SocketPresetWidgets,
)
from utils import (
    CURR_PLATFORM,
    IPR_METADATA,
    get_log_file,
)

logger = logging.getLogger(__name__)

# px band along the frameless window border that triggers an edge/corner resize
RESIZE_MARGIN = 6
INACTIVE_TIMEOUT_MS = 900_000


class ListenState(Enum):
    """Persistent state of the listening backend, reflected in the status bar."""

    READY = auto()  # idle, not listening
    LISTENING = auto()  # ListenerManager UDP listeners active
    DISCOVERING = auto()  # browsing for an iprd service over mDNS
    CONNECTING = auto()  # iprd socket connecting/subscribing
    SUBSCRIBED = auto()  # iprd connected and subscribed to the stream
    RECONNECTING = auto()  # iprd connection lost, retrying
    WAITING_FOR_NETWORK = auto()  # iprd recovery paused until networking stabilizes
    SUSPENDED = auto()  # iprd recovery paused while the host sleeps


class IPR(QMainWindow, Ui_MainWindow):
    def __init__(self, stored: IPRConfig):
        logger.info(" start IPR() init.")
        super().__init__(flags=Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint)
        self._quitting = False
        self.setupUi(self)
        self.verticalLayout.removeWidget(self.topBar)
        self.setMenuWidget(self.topBar)
        self._app_instance: QCoreApplication | None = QApplication.instance()
        self._central_widget: QWidget | None = self.centralWidget()
        # frameless-window edge/corner resizing: a global event filter hit-tests
        # the window border and hands off to the OS via startSystemResize (which
        # also lets the resize participate in window snapping).
        self._active_resize_cursor: Qt.CursorShape | None = None
        self.setMouseTracking(True)
        if self._central_widget:
            self._central_widget.setMouseTracking(True)
        if self._app_instance:
            self._app_instance.installEventFilter(self)
        # applied once on first show (Windows only) to re-enable Aero Snap
        self._snapping_enabled: bool = False

        self.config: IPRConfig = stored
        self.aboutDialog: IPRAbout | None = None
        self.configurator: IPRConfigurator
        self.confirms: list[IPRConfirmation] = []
        self._processing_report_ips: set[str] = set()
        self._report_processing_lock: asyncio.Lock = asyncio.Lock()
        self.sys_tray: QSystemTrayIcon = QSystemTrayIcon(
            QIcon(":rc/img/BitCapIPR_BLK-02_Square.png"),
            parent=self,
            toolTip="BitCap IPReporter",
            visible=False,
        )
        self.sys_tray_context_menu: QMenu = QMenu(self)
        _ = self.sys_tray_context_menu.addAction("Show/Hide", self.toggle_visibility)
        _ = self.sys_tray_context_menu.addAction("Open Log", self.open_log)
        self.actionSysStartListen: QAction = self.sys_tray_context_menu.addAction(
            "Start Listen", self.start_listen
        )
        self.actionSysStopListen: QAction = self.sys_tray_context_menu.addAction(
            "Stop Listen", self.stop_listen
        )
        self.actionSysStopListen.setEnabled(False)
        _ = self.sys_tray_context_menu.addSeparator()
        _ = self.sys_tray_context_menu.addAction(
            "Settings", lambda: self.update_stacked_widget(view_index=2)
        )
        _ = self.sys_tray_context_menu.addAction("Quit", self.quit)
        self.sys_tray.setContextMenu(self.sys_tray_context_menu)
        _ = self.sys_tray.activated.connect(self.activate_system_tray)

        logger.info(" init mod powermonitor.")
        self._resume_inactive_timer: bool = False
        self.power: PowerMonitor = PowerMonitor(self)
        _ = self.power.aboutToSuspend.connect(self.on_suspend)
        _ = self.power.resumed.connect(self.on_resume)

        logger.info(" init mod lm.")
        self.lm: ListenerManager = ListenerManager(self)
        _ = self.lm.error_received.connect(self.show_listener_error)
        _ = self.lm.bind_failed.connect(self.show_listener_bind_error)
        _ = self.lm.report_received.connect(self.process_result)

        logger.info(" init mod iprd.")
        self.iprd_socket: IPRDSocket = IPRDSocket(self)
        _ = self.iprd_socket.error.connect(self.show_iprd_socket_error)
        # init iprd transport, discovery, and recovery policy
        self.iprd: IPRDListener = IPRDListener(self)
        _ = self.iprd.subscribed.connect(self.on_iprd_subscribed)
        self.iprd_discovery: IPRDServiceListener = IPRDServiceListener(self)
        _ = self.iprd_discovery.error.connect(self.on_iprd_discovery_error)
        self.iprd_network: NetworkMonitor = NetworkMonitor(self)
        _ = self.iprd_network.error.connect(self.on_iprd_network_error)
        self.iprd_controller: IPRDController = IPRDController(
            self,
            listener=self.iprd,
            discovery=self.iprd_discovery,
            network_monitor=self.iprd_network,
        )
        _ = self.iprd_controller.report_received.connect(self.process_result)
        _ = self.iprd_controller.state_changed.connect(
            self.on_iprd_controller_state_changed
        )
        _ = self.iprd_controller.error.connect(self.on_iprd_controller_error)
        _ = self.iprd_controller.connection_error.connect(self.show_iprd_error)
        _ = self.iprd_controller.reconnecting.connect(self.on_iprd_reconnecting)
        # whether the user currently wants the iprd backend listening.
        self._iprd_listening: bool = False
        if self._app_instance is not None:
            _ = self._app_instance.applicationStateChanged.connect(
                self.on_application_state_changed
            )

        # status bar state: a single persistent "base" message reflects what the
        # app is currently doing; transient notifications are layered on top via
        # notify() and fall back to the base when they expire.
        self._listen_state: ListenState = ListenState.READY
        self._showing_transient: bool = False
        self._reconnect_delay_ms: int = 0
        self._last_iprd_error: str = ""

        logger.info(" init mod ipr_asic.")
        self.asic: ASICClient = ASICClient(self)

        logger.info(" init inactive timer for 900000ms.")
        self.inactive: QTimer = QTimer(self)
        self.inactive.setInterval(INACTIVE_TIMEOUT_MS)
        _ = self.inactive.timeout.connect(lambda: self.stop_listen(timeout=True))

        logger.info(" init miner locate duration for 10000ms.")
        self.locate_duration_ms: int = api_settings.get("locate_duration_ms")

        # initialize IPR_Titlebar widget
        self.title_bar: IPRTitlebar = IPRTitlebar(self, "BitCap IPReporter")
        _ = self.title_bar.minimize_button.clicked.connect(self.window().showMinimized)
        _ = self.title_bar.maximize_button.clicked.connect(
            self.title_bar.toggle_maximize
        )
        _ = self.title_bar.close_button.clicked.connect(self.close_to_tray_or_exit)
        title_bar_widget = self.titleBarWidget.layout()
        if title_bar_widget:
            title_bar_widget.addWidget(self.title_bar)

        # initialize IPR_Menubar widget
        self.menu_bar: IPRMenubar = IPRMenubar(self)
        menu_bar_widget = self.menuBarWidget.layout()
        if menu_bar_widget:
            menu_bar_widget.addWidget(self.menu_bar)

        self.update_controller: UpdateController = UpdateController(
            self,
            IPR_METADATA["appversion"],
            lambda: self.config.general.include_prereleases,
        )
        _ = self.update_controller.notification_requested.connect(self.notify)
        _ = self.update_controller.status_clear_requested.connect(
            self.iprStatusBar.clearMessage
        )
        _ = self.update_controller.check_enabled_changed.connect(
            self.menu_bar.actionCheckForUpdates.setEnabled
        )
        _ = self.update_controller.quit_requested.connect(self.quit)

        self.table_selector: IPRPresetSelector = IPRPresetSelector(
            tooltip="Saved ID Table view presets.",
            add_tooltip="Save current view as a new preset",
            remove_tooltip="Remove selected preset",
            combo_max_width=210,
        )

        table_selector_layout = self.tableSelector.layout()
        if table_selector_layout:
            table_selector_layout.addWidget(self.table_selector)

        self.table_controller: IPRTableController = IPRTableController(
            parent=self,
            widgets=IPRTableWidgets(
                table=self.tableIPRID,
                text_filter=self.lineIDTableFilter,
                sort_column=self.comboSortColumn,
                sort_order=self.btnSortOrder,
                reset_view=self.btnResetView,
            ),
            dashboard_url=self.dashboard_url,
        )
        self.table_preset_controller: IDTablePresetController = IDTablePresetController(
            parent=self,
            config=self.config,
            widgets=IDTablePresetWidgets(
                table=self.tableIPRID,
                selector=self.table_selector,
                columns_button=self.btnShowHideColumns,
            ),
        )
        _ = self.table_controller.notification_requested.connect(self.notify)
        _ = self.table_controller.dashboard_requested.connect(self.open_dashboard)
        self.action_controller: MinerActionController = MinerActionController(
            parent=self,
            dependencies=MinerActionDependencies(
                table_controller=self.table_controller,
                asic=self.asic,
                auth_provider=self.get_client_auth,
                bulk_control_button=self.btnBulkControl,
                locate_duration_ms=self.locate_duration_ms,
            ),
        )
        _ = self.action_controller.notification_requested.connect(self.notify)
        _ = self.table_controller.action_scope_changed.connect(
            self._update_action_scope
        )
        self._update_action_scope()
        _ = self.table_controller.bulk_miner_action_requested.connect(
            self.action_controller.dispatch_bulk_control
        )

        # IPR_Menubar signals
        _ = self.menu_bar.actionAbout.triggered.connect(self.about)
        _ = self.menu_bar.actionOpenLog.triggered.connect(self.open_log)
        _ = self.menu_bar.actionReportIssue.triggered.connect(self.open_issues)
        _ = self.menu_bar.actionSourceCode.triggered.connect(self.open_source)
        _ = self.menu_bar.actionCheckForUpdates.triggered.connect(
            self.update_controller.check_for_updates
        )
        _ = self.menu_bar.actionKillAllConfirmations.triggered.connect(self.killall)
        _ = self.menu_bar.actionQuit.triggered.connect(self.quit)
        _ = self.menu_bar.menuOptions.triggered.connect(self.update_settings)
        _ = self.menu_bar.actionEnableIDTable.triggered.connect(
            self.update_stacked_widget
        )
        _ = self.menu_bar.actionEnableIDTable.toggled.connect(
            self.toggle_table_settings
        )
        _ = self.menu_bar.actionOpenSelectedIPs.triggered.connect(
            self.table_controller.open_selected_ips
        )
        _ = self.menu_bar.actionCopySelectedElements.triggered.connect(
            self.table_controller.copy_selected
        )
        _ = self.menu_bar.actionResetSort.triggered.connect(
            self.table_controller.reset_sort
        )
        _ = self.menu_bar.actionResetView.triggered.connect(
            self.table_controller.reset_view
        )
        _ = self.menu_bar.actionClearTable.triggered.connect(
            self.table_controller.clear
        )
        _ = self.menu_bar.actionImport.triggered.connect(
            self.table_controller.import_table
        )
        _ = self.menu_bar.actionExport.triggered.connect(
            self.table_controller.export_table
        )
        _ = self.menu_bar.actionShowConfigurator.toggled.connect(
            self.table_controller.request_configurator_visibility
        )
        _ = self.menu_bar.actionConfiguratorGetPoolConfig.triggered.connect(
            self.table_controller.request_pool_retrieval
        )
        _ = self.menu_bar.actionConfiguratorSetPoolFromPreset.triggered.connect(
            self.table_controller.request_pool_update
        )
        _ = self.menu_bar.actionSettings.triggered.connect(
            lambda: self.update_stacked_widget(view_index=2)
        )
        _ = self.menu_bar.actionDisableInactiveTimer.changed.connect(
            self.update_inactive_timer
        )

        # read-only spinboxes
        self.spinLocateDuration.lineEdit().setReadOnly(True)
        self.spinInactiveTimeout.lineEdit().setReadOnly(True)

        # show/hide toggles for API passwords
        self.actionToggleAntminerPasswd: QAction = self.create_passwd_toggle_action(
            self.lineAntminerPasswd
        )
        self.actionToggleIceriverPasswd: QAction = self.create_passwd_toggle_action(
            self.lineIceriverPasswd
        )
        self.actionToggleWhatsminerPasswd: QAction = self.create_passwd_toggle_action(
            self.lineWhatsminerPasswd
        )
        self.actionToggleVolcminerPasswd: QAction = self.create_passwd_toggle_action(
            self.lineVolcminerPasswd
        )
        self.actionToggleGoldshellPasswd: QAction = self.create_passwd_toggle_action(
            self.lineGoldshellPasswd
        )
        self.actionToggleHammerPasswd: QAction = self.create_passwd_toggle_action(
            self.lineHammerPasswd
        )
        self.actionToggleSealminerPasswd: QAction = self.create_passwd_toggle_action(
            self.lineSealminerPasswd
        )
        self.actionToggleElphapexPasswd: QAction = self.create_passwd_toggle_action(
            self.lineElphapexPasswd
        )
        self.actionToggleVnishPasswd: QAction = self.create_passwd_toggle_action(
            self.lineVnishPasswd
        )
        self.actionToggleAuradinePasswd: QAction = self.create_passwd_toggle_action(
            self.lineAuradinePasswd
        )
        self.actionToggleIPolloPasswd: QAction = self.create_passwd_toggle_action(
            self.lineIPolloPasswd
        )
        self.actionToggleIbelinkPasswd: QAction = self.create_passwd_toggle_action(
            self.lineIbelinkPasswd
        )

        # listener config
        for child in self.groupListeners.children():
            if isinstance(child, QWidget):
                child.setEnabled(True)
        _ = self.groupListeners.toggled.connect(self.toggle_all_listeners)

        self.listenerConfig: QButtonGroup = QButtonGroup(self, exclusive=False)
        self.listenerConfig.addButton(self.checkListenAntminer, 1)
        self.listenerConfig.addButton(self.checkListenIceRiver, 2)
        self.listenerConfig.addButton(self.checkListenWhatsminer, 3)
        self.listenerConfig.addButton(self.checkListenVolcminer, 4)
        self.listenerConfig.addButton(self.checkListenHammer, 5)
        self.listenerConfig.addButton(self.checkListenGoldshell, 6)
        self.listenerConfig.addButton(self.checkListenSealminer, 7)
        self.listenerConfig.addButton(self.checkListenElphapex, 8)
        self.listenerConfig.addButton(self.checkListenAuradine, 9)
        self.listenerConfig.addButton(self.checkListenIPollo, 10)
        self.listenerConfig.addButton(self.checkListenIBeLink, 11)
        # HiveGPU is IPR Daemon only; id has no ListenerManager port mapping
        # so it acts purely as a listen filter option.
        self.listenerConfig.addButton(self.checkListenHiveGPU, 12)
        _ = self.listenerConfig.buttonClicked.connect(self.restart_listen)
        # listener signals
        _ = self.pushIPRListenStart.clicked.connect(self.start_listen)
        _ = self.pushIPRListenStop.clicked.connect(self.stop_listen)

        _ = self.checkEnableIPRDBackend.toggled.connect(self.toggle_iprd_settings)
        _ = self.checkEnableIPRDBackend.toggled.connect(self.restart_listen)
        _ = self.checkEnableIPRDAutoDiscover.toggled.connect(self.toggle_iprd_settings)
        _ = self.checkEnableIPRDAutoDiscover.toggled.connect(self.restart_listen)

        self.socket_selector: IPRPresetSelector = IPRPresetSelector(
            tooltip="Saved IPR Daemon socket addresses. Select one to switch instances.",
            add_tooltip="Save current socket address as a new preset",
            remove_tooltip="Remove selected preset",
        )
        socket_selector_layout = self.socketSelector.layout()
        if socket_selector_layout:
            socket_selector_layout.addWidget(self.socket_selector)
        self.comboIPRDPreset: QComboBox = self.socket_selector.combo
        self.socket_preset_controller: SocketPresetController = SocketPresetController(
            parent=self,
            config=self.config,
            widgets=SocketPresetWidgets(
                selector=self.socket_selector,
                address=self.lineIPRDSocketAddress,
                auto_discover=self.checkEnableIPRDAutoDiscover,
            ),
            restart_listener=self.restart_listen,
        )
        _ = self.lineIPRDSocketAddress.editingFinished.connect(
            self.socket_preset_controller.save
        )
        _ = self.lineIPRDSocketAddress.editingFinished.connect(self.restart_listen)

        self.toolIPRDSocketStatus.setIcon(QIcon(":theme/icons/rc/info.png"))
        _ = self.toolIPRDSocketStatus.pressed.connect(self.show_iprd_socket_status)

        # configurator
        self.configurator = dock = IPRConfigurator(self)
        # pool configurator
        self.actionTogglePoolPasswd: QAction = self.create_passwd_toggle_action(
            dock.linePoolPasswd
        )
        self.actionTogglePoolPasswd2: QAction = self.create_passwd_toggle_action(
            dock.linePoolPasswd_2
        )
        self.actionTogglePoolPasswd3: QAction = self.create_passwd_toggle_action(
            dock.linePoolPasswd_3
        )
        self.pool_selector: IPRPresetSelector = IPRPresetSelector(combo_max_width=280)
        pool_preset_layout = dock.poolSelector.layout()
        if pool_preset_layout:
            pool_preset_layout.addWidget(self.pool_selector)
        self.comboPoolPreset: QComboBox = self.pool_selector.combo
        self.pool_preset_controller: PoolPresetController = PoolPresetController(
            parent=self,
            config=self.config,
            widgets=PoolPresetWidgets(
                selector=self.pool_selector,
                urls=(dock.linePoolURL, dock.linePoolURL_2, dock.linePoolURL_3),
                users=(
                    dock.linePoolUser,
                    dock.linePoolUser_2,
                    dock.linePoolUser_3,
                ),
                passwords=(
                    dock.linePoolPasswd,
                    dock.linePoolPasswd_2,
                    dock.linePoolPasswd_3,
                ),
            ),
        )
        _ = self.pool_preset_controller.notification_requested.connect(self.notify)
        _ = dock.actionIPRSavePreset.clicked.connect(self.pool_preset_controller.save)
        _ = dock.actionIPRClearPreset.clicked.connect(
            self.pool_preset_controller.clear_fields
        )
        # password configurator
        self.actionToggleConfigCurrentPasswd: QAction = (
            self.create_passwd_toggle_action(dock.linePasswdCurrent)
        )
        self.actionToggleConfigNewPasswd: QAction = self.create_passwd_toggle_action(
            dock.linePasswdNew
        )
        self.actionToggleConfigConfirmPasswd: QAction = (
            self.create_passwd_toggle_action(dock.linePasswdConfirm)
        )
        _ = dock.checkUseNonDefaultPasswd.toggled.connect(
            lambda: dock.linePasswdCurrent.setEnabled(
                dock.checkUseNonDefaultPasswd.isChecked()
            )
        )
        self.configurator_controller: MinerConfiguratorController = (
            MinerConfiguratorController(
                parent=self,
                widgets=MinerConfiguratorWidgets(
                    dock=dock,
                    tabs=dock.tabConfigurator,
                    show_action=self.menu_bar.actionShowConfigurator,
                    get_pool_action=self.menu_bar.actionConfiguratorGetPoolConfig,
                    set_pool_action=self.menu_bar.actionConfiguratorSetPoolFromPreset,
                    pools=PoolConfiguratorWidgets(
                        preset=self.comboPoolPreset,
                        urls=(
                            dock.linePoolURL,
                            dock.linePoolURL_2,
                            dock.linePoolURL_3,
                        ),
                        users=(
                            dock.linePoolUser,
                            dock.linePoolUser_2,
                            dock.linePoolUser_3,
                        ),
                        passwords=(
                            dock.linePoolPasswd,
                            dock.linePoolPasswd_2,
                            dock.linePoolPasswd_3,
                        ),
                        automatic_worker_names=dock.checkAutomaticWorkerNames,
                    ),
                    passwords=PasswordConfiguratorWidgets(
                        current=dock.linePasswdCurrent,
                        new=dock.linePasswdNew,
                        confirm=dock.linePasswdConfirm,
                        use_non_default=dock.checkUseNonDefaultPasswd,
                        use_antminer_login=self.checkUseAntminerLogin,
                        alternatives={
                            MinerType.ANTMINER: self.lineAntminerPasswd,
                            MinerType.WHATSMINER: self.lineWhatsminerPasswd,
                            MinerType.GOLDSHELL: self.lineGoldshellPasswd,
                            MinerType.VOLCMINER: self.lineVolcminerPasswd,
                            MinerType.SEALMINER: self.lineSealminerPasswd,
                            MinerType.ICERIVER: self.lineIceriverPasswd,
                            MinerType.ELPHAPEX: self.lineElphapexPasswd,
                            MinerType.AURADINE: self.lineAuradinePasswd,
                            MinerType.VNISH: self.lineVnishPasswd,
                            MinerType.IPOLLO: self.lineIPolloPasswd,
                            MinerType.IBELINK: self.lineIbelinkPasswd,
                        },
                    ),
                    firmware=FirmwareConfiguratorWidgets(
                        firmware_path=dock.lineSelectedFirmwarePath,
                        enforce_compatibility=dock.checkEnforceFirmwareCompatibility,
                        keep_settings=dock.checkFirmwareUpgradeKeepSettings,
                    ),
                ),
                dependencies=MinerConfiguratorDependencies(
                    table_controller=self.table_controller,
                    action_controller=self.action_controller,
                    asic=self.asic,
                    auth_provider=self.get_client_auth,
                    write_pool_preset=self.pool_preset_controller.save,
                ),
            )
        )
        _ = self.configurator_controller.notification_requested.connect(self.notify)
        _ = self.table_controller.pool_retrieval_requested.connect(
            self.configurator_controller.get_miner_pool
        )
        _ = self.table_controller.pool_update_requested.connect(
            self.configurator_controller.update_miner_pools
        )
        _ = self.table_controller.configurator_visibility_requested.connect(
            self.configurator_controller.set_visible
        )
        _ = dock.dismissed.connect(
            lambda: self.configurator_controller.set_visible(False)
        )
        _ = dock.btnConfiguratorApply.clicked.connect(
            self.configurator_controller.apply_configuration
        )
        _ = dock.actionIPRStoreAsAlternative.clicked.connect(
            self.configurator_controller.update_alternative_passwords
        )
        _ = dock.actionSelectLocalFirmware.clicked.connect(
            self.configurator_controller.update_firmware_path
        )
        _ = dock.actionResetFirmware.clicked.connect(
            self.action_controller.reset_miner_firmware
        )
        _ = dock.actionRollbackFirmware.clicked.connect(
            self.action_controller.rollback_miner_firmware
        )

        # set logo
        self.labelIPRLogo.setPixmap(QPixmap(":rc/img/scalable/BitCapIPRCenterLogo.svg"))

        # action center
        _ = self.btnClearMinerSelection.clicked.connect(
            self.table_controller.model.clear_checks
        )
        self.btnBulkRefresh.setIcon(QIcon(":theme/icons/rc/refresh.png"))
        _ = self.btnBulkRefresh.clicked.connect(
            self.table_controller.request_bulk_refresh
        )
        self.btnBulkLocate.setIcon(QIcon(":theme/icons/rc/flash.png"))
        _ = self.btnBulkLocate.clicked.connect(
            self.table_controller.request_bulk_locate
        )
        self.btnBulkControl.setIcon(QIcon(":theme/icons/rc/wrench.png"))
        _ = self.btnBulkControl.clicked.connect(
            self.action_controller.open_bulk_control
        )
        self.btnBulkConfig.setIcon(QIcon(":theme/icons/rc/edit.png"))
        _ = self.btnBulkConfig.clicked.connect(
            lambda: self.configurator_controller.set_visible(True)
        )
        self.btnClearMinerSelection.setIcon(QIcon(":theme/icons/rc/clear.png"))

        # configuration control signals
        _ = self.pushIPRCancelConfig.clicked.connect(self.update_stacked_widget)
        _ = self.pushIPRSaveConfig.clicked.connect(self.update_settings)
        _ = self.pushIPRResetConfig.clicked.connect(self.reset_settings)

        # status bar
        _ = self.iprStatusBar.messageChanged.connect(self._on_status_message_changed)

        # system tray signals
        _ = self.checkEnableSysTray.toggled.connect(self.toggle_system_tray_settings)
        _ = self.checkEnableSysTray.stateChanged.connect(
            self.update_system_tray_visibility
        )

        # configuration signals
        _ = self.checkUseCustomTimeout.toggled.connect(
            self.update_inactive_timer_settings
        )
        _ = self.spinInactiveTimeout.valueChanged.connect(self.update_inactive_timer)
        _ = self.spinLocateDuration.valueChanged.connect(
            self.update_miner_locate_duration
        )
        _ = self.comboLogLevel.currentIndexChanged.connect(self.set_logger_level)

        # set configuration
        self.read_settings()

        self.update_stacked_widget()
        self._show_base_status()

        if self.menu_bar.actionEnableIDTable.isChecked():
            self.toggle_table_settings(True)

        if self.menu_bar.actionAutoStartOnLaunch.isChecked():
            self.start_listen()

        if self.config.general.check_updates_on_startup:
            self.update_controller.check_for_updates(silent=True)

    # logger
    def set_logger_level(self):
        logger.manager.root.setLevel(self.comboLogLevel.currentText())
        logger.log(
            logger.manager.root.level,
            f" change logger to level {self.comboLogLevel.currentText()}.",
        )

    # window
    def _enable_windows_snapping(self) -> None:
        """Re-enable native Aero Snap for the frameless window (Windows).

        Qt strips ``WS_THICKFRAME``/``WS_MAXIMIZEBOX`` from a frameless window,
        and without them Windows won't snap it (drag-to-edge, Win+Arrow) even
        though the titlebar drag uses ``startSystemMove``. Adding the styles
        back on the HWND restores snapping; the ``FramelessWindowHint`` handling
        keeps the frame itself from being drawn.
        """
        try:
            import ctypes
            from ctypes import wintypes

            GWL_STYLE = -16
            WS_MAXIMIZEBOX = 0x00010000
            WS_THICKFRAME = 0x00040000
            SWP_NOSIZE = 0x0001
            SWP_NOMOVE = 0x0002
            SWP_NOZORDER = 0x0004
            SWP_FRAMECHANGED = 0x0020

            user32 = ctypes.windll.user32
            user32.GetWindowLongW.restype = ctypes.c_long
            user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
            user32.SetWindowLongW.restype = ctypes.c_long
            user32.SetWindowLongW.argtypes = [
                wintypes.HWND,
                ctypes.c_int,
                ctypes.c_long,
            ]

            hwnd = int(self.winId())
            style = user32.GetWindowLongW(hwnd, GWL_STYLE) & 0xFFFFFFFF
            style |= WS_MAXIMIZEBOX | WS_THICKFRAME
            # SetWindowLongW takes a signed 32-bit LONG
            if style >= 0x80000000:
                style -= 0x100000000
            user32.SetWindowLongW(hwnd, GWL_STYLE, style)
            user32.SetWindowPos(
                hwnd,
                0,
                0,
                0,
                0,
                0,
                SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_FRAMECHANGED,
            )
        except Exception as exc:  # pragma: no cover - platform specific  # noqa: BLE001
            logger.warning(f" could not enable native window snapping: {exc}")

    # frameless window resizing
    #
    # A frameless window has no native resize border, so we hit-test the mouse
    # against the window edges ourselves and delegate the actual resize to the
    # OS via QWindow.startSystemResize(). Using the system resize means the
    # drag behaves natively, including snapping.
    def _resize_edges(self, global_pos: QPoint) -> Qt.Edge | None:
        if self.isMaximized() or self.isFullScreen():
            return None
        rect = self.frameGeometry()
        margin = RESIZE_MARGIN
        edges: Qt.Edge | None = None

        def add(edge: Qt.Edge) -> None:
            nonlocal edges
            edges = edge if edges is None else edges | edge

        if global_pos.x() <= rect.left() + margin:
            add(Qt.Edge.LeftEdge)
        elif global_pos.x() >= rect.right() - margin:
            add(Qt.Edge.RightEdge)
        if global_pos.y() <= rect.top() + margin:
            add(Qt.Edge.TopEdge)
        elif global_pos.y() >= rect.bottom() - margin:
            add(Qt.Edge.BottomEdge)
        return edges

    @staticmethod
    def _cursor_for_edges(edges: Qt.Edge | None) -> Qt.CursorShape | None:
        left, right = Qt.Edge.LeftEdge, Qt.Edge.RightEdge
        top, bottom = Qt.Edge.TopEdge, Qt.Edge.BottomEdge
        if edges in (left | top, right | bottom):
            return Qt.CursorShape.SizeFDiagCursor
        if edges in (right | top, left | bottom):
            return Qt.CursorShape.SizeBDiagCursor
        if edges in (left, right):
            return Qt.CursorShape.SizeHorCursor
        if edges in (top, bottom):
            return Qt.CursorShape.SizeVerCursor
        return None

    def _apply_resize_cursor(self, edges: Qt.Edge | None) -> None:
        shape = self._cursor_for_edges(edges)
        if shape == self._active_resize_cursor:
            return
        if self._active_resize_cursor is not None:
            self._app_instance.restoreOverrideCursor()
        if shape is not None:
            self._app_instance.setOverrideCursor(QCursor(shape))
        self._active_resize_cursor = shape

    @override
    def changeEvent(self, event: QEvent) -> None:
        super().changeEvent(event)
        if isinstance(event, QWindowStateChangeEvent):
            title_bar: IPRTitlebar | None = getattr(self, "title_bar", None)
            if title_bar is not None:
                title_bar.sync_maximize_button()
            if hasattr(self, "configurator_controller"):
                if not self.isMinimized():
                    self.configurator.sync_docking_policy()
                was_minimized = bool(event.oldState() & Qt.WindowState.WindowMinimized)
                if self.isMinimized() and not was_minimized:
                    self.configurator_controller.sync_visibility()
                elif was_minimized and not self.isMinimized():
                    self._restore_configurator_after_show()
        elif event.type() == QEvent.Type.ActivationChange and not self.isActiveWindow():
            # the resize cursor is an app-wide override set only while active
            # (see eventFilter); clear it on deactivation so a stale resize
            # cursor doesn't linger over the unfocused window.
            self._apply_resize_cursor(None)

    @override
    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        if not self._snapping_enabled and CURR_PLATFORM.startswith("win"):
            self._enable_windows_snapping()
            self._snapping_enabled = True
        self._restore_configurator_after_show()

    def _restore_configurator_after_show(self) -> None:
        # Native remapping can finish after the window-state event. Recheck the
        # current menu and window state, without activating the floating dock.
        QTimer.singleShot(0, self, self.configurator_controller.sync_visibility)

    @override
    def createPopupMenu(self) -> QMenu:
        # Use the same table-gated action as the menu bar, not Qt's
        # independent toggleViewAction for the dock.
        menu = QMenu(self)
        menu.addAction(self.menu_bar.actionShowConfigurator)
        return menu

    @override
    def hideEvent(self, event: QHideEvent) -> None:
        if not event.spontaneous():
            self.configurator.hide()
        super().hideEvent(event)

    @override
    def eventFilter(self, obj: QObject, event: QEvent) -> bool:
        if (
            self.isActiveWindow()
            and not self.isMaximized()
            and isinstance(obj, QWidget)
            and obj.window() is self
        ):
            event_type = event.type()
            if (
                event_type == QEvent.Type.MouseButtonPress
                and event.button() == Qt.MouseButton.LeftButton
            ):
                edges = self._resize_edges(event.globalPosition().toPoint())
                handle = self.windowHandle()
                if (
                    edges is not None
                    and handle is not None
                    and handle.startSystemResize(edges)
                ):
                    return True
            elif event_type == QEvent.Type.MouseMove and not (
                QApplication.mouseButtons() & Qt.MouseButton.LeftButton
            ):
                self._apply_resize_cursor(
                    self._resize_edges(event.globalPosition().toPoint())
                )
        return super().eventFilter(obj, event)

    def on_suspend(self):
        # Preserve timer activity across duplicate suspend notifications instead
        # of overwriting a previously captured True after the timer is stopped.
        self._resume_inactive_timer |= self.inactive.isActive()
        self.inactive.stop()
        self.iprd_controller.on_suspend()

    def on_resume(self):
        resume_inactive_timer = self._resume_inactive_timer
        self._resume_inactive_timer = False
        self.iprd_controller.on_resume()

        listening = self._iprd_listening or bool(self.lm.count)
        if (
            resume_inactive_timer
            and listening
            and not self.menu_bar.actionDisableInactiveTimer.isChecked()
        ):
            self.inactive.start()

    def on_application_state_changed(self, state: Qt.ApplicationState):
        if (
            state is Qt.ApplicationState.ApplicationActive
            and self.iprd_controller.listening
        ):
            self.iprd_network.refresh()

    def toggle_visibility(self):
        if self.isHidden() or self.isMinimized():
            self.show_window()
        else:
            self.hide()

    def show_window(self):
        self.setWindowState(
            self.windowState() & ~Qt.WindowState.WindowMinimized
            | Qt.WindowState.WindowActive
        )
        self.show()
        self.raise_()
        self.activateWindow()

    def is_minimized_to_tray(self) -> bool:
        return self.sys_tray.isVisible() and not self.isVisible()

    # system tray
    def activate_system_tray(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.MiddleClick:
            self.show_window()

    def update_system_tray_visibility(self) -> None:
        if self.checkEnableSysTray.isChecked():
            self.sys_tray.show()
        else:
            self.sys_tray.hide()

    # status bar
    #
    # The status bar shows exactly one of two kinds of message at a time:
    #   - a persistent "base" message describing the current ListenState
    #     (Ready / Listening / Connecting / Reconnecting). It has no timeout.
    #   - a transient notification (errors, save confirmations, timeouts) shown
    #     via notify() with a timeout. When it expires Qt clears the message and
    #     messageChanged fires, restoring the base message.
    #
    # State changes update the base message but never clobber a transient that is
    # still on screen; the new base simply takes effect once the transient ends.
    def _base_status_text(self) -> str:
        """Build the persistent status message for the current ListenState."""
        if self._listen_state is ListenState.SUBSCRIBED:
            if (
                not self.checkEnableIPRDAutoDiscover.isChecked()
                and self.comboIPRDPreset.currentIndex() != -1
            ):
                curr_instance = self.config.listener.iprd.socket_presets[
                    self.comboIPRDPreset.currentIndex()
                ]
                if curr_instance.preset_name:
                    return f"Status :: Listening on instance {curr_instance.preset_name}[{self.iprd.addr.toString()}:{self.iprd.port}]..."
            return f"Status :: Listening on {self.iprd!r}..."
        if self._listen_state is ListenState.DISCOVERING:
            return "Status :: Discovering IPR Daemon instances..."
        if self._listen_state is ListenState.CONNECTING:
            return (
                f"Status :: Connecting to "
                f"{self.iprd.addr.toString()}:{self.iprd.port}..."
            )
        if self._listen_state is ListenState.RECONNECTING:
            reason = f" ({self._last_iprd_error})" if self._last_iprd_error else ""
            return (
                f"Status :: Connection lost{reason}; reconnecting "
                f"in {self._reconnect_delay_ms // 1000}s…"
            )
        if self._listen_state is ListenState.WAITING_FOR_NETWORK:
            return "Status :: Waiting for network before recovering IPR Daemon…"
        if self._listen_state is ListenState.SUSPENDED:
            return "Status :: IPR Daemon suspended with the system…"
        if self._listen_state is ListenState.LISTENING:
            return f"Status :: Listening on 0.0.0.0[{self.lm.status}]..."
        return "Status :: Ready."

    def _show_base_status(self):
        """Display the persistent base message for the current state."""
        self._showing_transient = False
        self.iprStatusBar.showMessage(self._base_status_text())

    def set_listen_state(self, state: ListenState):
        """Update the persistent state and refresh the status bar.

        If a transient notification is currently displayed it is left alone; the
        new base message takes over once that notification expires.
        """
        self._listen_state = state
        if not self._showing_transient:
            self._show_base_status()

    def notify(self, message: str, timeout: int = 5000):
        """Show a transient status message that reverts to the base state."""
        self._showing_transient = True
        self.iprStatusBar.showMessage(message, timeout)

    def _on_status_message_changed(self, message: str):
        # Qt clears the message (empty string) when a transient times out or
        # clearMessage() is called; restore whatever the app is currently doing.
        if not message:
            self._show_base_status()

    def update_stacked_widget(self, view_index: int | None = None, *_: Any):
        if not view_index:
            if self.menu_bar.actionEnableIDTable.isChecked():
                self.stackedWidget.setCurrentIndex(1)
            else:
                self.stackedWidget.setCurrentIndex(0)
        elif view_index < self.stackedWidget.count():
            if self.is_minimized_to_tray():
                self.toggle_visibility()
            self.stackedWidget.setCurrentIndex(view_index)

    # configuration
    def read_settings(self):
        logger.info(" read settings.")
        # general
        self.checkEnableSysTray.setChecked(self.config.general.enable_sys_tray)
        self.comboOnWindowClose.setCurrentIndex(self.config.general.on_close)
        self.checkUseCustomTimeout.setChecked(self.config.general.use_custom_timeout)
        self.spinInactiveTimeout.setValue(self.config.general.inactive_timeout)
        self.checkCheckUpdatesOnStartup.setChecked(
            self.config.general.check_updates_on_startup
        )
        self.checkIncludePreReleases.setChecked(self.config.general.include_prereleases)

        # listener
        self.groupListeners.setChecked(self.config.listener.enable_all)
        self.checkEnableListenFilter.setChecked(self.config.listener.enable_filter)
        self.checkListenAntminer.setChecked(self.config.listen_for.antminer)
        self.checkListenWhatsminer.setChecked(self.config.listen_for.whatsminer)
        self.checkListenIceRiver.setChecked(self.config.listen_for.iceriver)
        self.checkListenHammer.setChecked(self.config.listen_for.hammer)
        self.checkListenVolcminer.setChecked(self.config.listen_for.volcminer)
        self.checkListenGoldshell.setChecked(self.config.listen_for.goldshell)
        self.checkListenSealminer.setChecked(self.config.listen_for.sealminer)
        self.checkListenElphapex.setChecked(self.config.listen_for.elphapex)
        self.checkListenAuradine.setChecked(self.config.listen_for.auradine)
        self.checkListenIPollo.setChecked(self.config.listen_for.ipollo)
        self.checkListenIBeLink.setChecked(self.config.listen_for.ibelink)
        self.checkListenHiveGPU.setChecked(self.config.listen_for.hivegpu)
        self.checkEnableIPRDBackend.setChecked(self.config.listener.iprd.enable_iprd)
        self.checkEnableIPRDAutoDiscover.setChecked(
            self.config.listener.iprd.auto_discover
        )
        self.lineIPRDSocketAddress.setText(self.config.listener.iprd.socket_addr)
        self.toggle_iprd_settings()

        # api
        self.lineAntminerPasswd.setText(self.config.api.auth.antminer_alt_passwd)
        self.lineIceriverPasswd.setText(self.config.api.auth.iceriver_alt_passwd)
        self.lineWhatsminerPasswd.setText(self.config.api.auth.whatsminer_alt_passwd)
        self.lineVolcminerPasswd.setText(self.config.api.auth.volcminer_alt_passwd)
        self.lineGoldshellPasswd.setText(self.config.api.auth.goldshell_alt_passwd)
        self.lineElphapexPasswd.setText(self.config.api.auth.elphapex_alt_passwd)
        self.lineVnishPasswd.setText(self.config.api.firmware.vnish_alt_passwd)
        self.lineAuradinePasswd.setText(self.config.api.auth.auradine_alt_passwd)
        # disabled APIs
        # self.lineHammerPasswd.setText(self.config.api.auth.hammer_alt_passwd)
        self.lineIPolloPasswd.setText(self.config.api.auth.ipollo_alt_passwd)
        self.lineIbelinkPasswd.setText(self.config.api.auth.ibelink_alt_passwd)

        # api settings
        self.spinLocateDuration.setValue(self.config.api.locate_duration)
        self.checkUseAntminerLogin.setChecked(
            self.config.api.firmware.use_antminer_login
        )

        # logs
        self.comboLogLevel.setCurrentText(self.config.logs.log_level)
        self.spinMaxLogSize.setValue(self.config.logs.max_log_size)
        self.comboOnMaxLogSize.setCurrentIndex(self.config.logs.on_max_log_size)
        self.checkFlushOnClose.setChecked(self.config.logs.flush_on_close)

        # presets
        self.configurator.checkAutomaticWorkerNames.setChecked(
            self.config.pool_config.auto_set_workers
        )
        self.pool_preset_controller.reload()
        self.socket_preset_controller.reload()

        self.configurator.lineSelectedFirmwarePath.setText(
            self.config.fw_config.firmware_path
        )
        self.configurator.checkEnforceFirmwareCompatibility.setChecked(
            self.config.fw_config.enforce_compatibility
        )
        self.configurator.checkFirmwareUpgradeKeepSettings.setChecked(
            self.config.fw_config.keep_settings
        )

        # instance
        if self.config.instance.show_maximized:
            self.title_bar.toggle_maximize()
        else:
            window_geometry = self.config.instance.geometry
            if window_geometry:
                self.setGeometry(*window_geometry)

        self.menu_bar.actionAlwaysOpenIPInBrowser.setChecked(
            self.config.instance.options.always_open_ip
        )
        self.menu_bar.actionDisableInactiveTimer.setChecked(
            self.config.instance.options.disable_inactive
        )
        self.menu_bar.actionConfirmsStayOnTop.setChecked(
            self.config.instance.options.confirms_on_top
        )
        self.menu_bar.actionAutoStartOnLaunch.setChecked(
            self.config.instance.options.auto_start
        )
        self.menu_bar.actionClearTableAfterStopListen.setChecked(
            self.config.table.clear_table_on_stop
        )
        self.menu_bar.actionEnableIDTable.setChecked(
            self.config.instance.views.show_table
        )
        self.menu_bar.actionEnableLiveCapture.setChecked(
            self.config.table.table_live_capture
        )
        self.table_preset_controller.reload()

    def update_settings(self):
        logger.info(" update settings.")
        settings = self.config.as_dict
        settings["instance"] = {
            "geometry": [
                self.geometry().x(),
                self.geometry().y(),
                self.geometry().width(),
                self.geometry().height(),
            ],
            "options": {
                "alwaysOpenIP": self.menu_bar.actionAlwaysOpenIPInBrowser.isChecked(),
                "disableInactiveTimer": self.menu_bar.actionDisableInactiveTimer.isChecked(),
                "autoStartOnLaunch": self.menu_bar.actionAutoStartOnLaunch.isChecked(),
                "confirmsStayOnTop": self.menu_bar.actionConfirmsStayOnTop.isChecked(),
                "idTable": {
                    "enableTableLiveCapture": self.menu_bar.actionEnableLiveCapture.isChecked(),
                    "clearTableOnStop": self.menu_bar.actionClearTableAfterStopListen.isChecked(),
                },
            },
            "showMaximized": self.isMaximized(),
            "views": {
                "showIDTable": self.menu_bar.actionEnableIDTable.isChecked(),
                "selectedTablePreset": self.table_preset_controller.index,
                "tablePresets": self.table_preset_controller.snapshot(),
            },
        }
        settings["general"] = {
            "enableSystemTray": self.checkEnableSysTray.isChecked(),
            "onWindowClose": self.comboOnWindowClose.currentIndex(),
            "useCustomTimeout": self.checkUseCustomTimeout.isChecked(),
            "inactiveTimeoutDuration": self.spinInactiveTimeout.value(),
            "checkForUpdatesOnStartup": self.checkCheckUpdatesOnStartup.isChecked(),
            "includePreReleases": self.checkIncludePreReleases.isChecked(),
        }
        settings["listener"] = {
            "enableFiltering": self.checkEnableListenFilter.isChecked(),
            "enableAll": self.groupListeners.isChecked(),
            "listenFor": {
                "antminer": self.checkListenAntminer.isChecked(),
                "whatsminer": self.checkListenWhatsminer.isChecked(),
                "iceriver": self.checkListenIceRiver.isChecked(),
                "hammer": self.checkListenHammer.isChecked(),
                "volcminer": self.checkListenVolcminer.isChecked(),
                "goldshell": self.checkListenGoldshell.isChecked(),
                "sealminer": self.checkListenSealminer.isChecked(),
                "elphapex": self.checkListenElphapex.isChecked(),
                "auradine": self.checkListenAuradine.isChecked(),
                "ipollo": self.checkListenIPollo.isChecked(),
                "ibelink": self.checkListenIBeLink.isChecked(),
                "hivegpu": self.checkListenHiveGPU.isChecked(),
            },
            "iprd": {
                "enableIPRD": self.checkEnableIPRDBackend.isChecked(),
                "autoDiscover": self.checkEnableIPRDAutoDiscover.isChecked(),
                "socketAddress": self.lineIPRDSocketAddress.text(),
                "selectedSocketPreset": self.socket_preset_controller.index,
                "socketPresets": self.socket_preset_controller.snapshot(),
            },
        }
        settings["api"] = {
            "locateDuration": self.spinLocateDuration.value(),
            "auth": {
                "antminerAltPasswd": self.lineAntminerPasswd.text(),
                "iceriverAltPasswd": self.lineIceriverPasswd.text(),
                "whatsminerAltPasswd": self.lineWhatsminerPasswd.text(),
                "goldshellAltPasswd": self.lineGoldshellPasswd.text(),
                # "hammerAltPasswd": self.lineHammerPasswd.text(),
                "volcminerAltPasswd": self.lineVolcminerPasswd.text(),
                "elphapexAltPasswd": self.lineElphapexPasswd.text(),
                "sealminerAltPasswd": self.lineSealminerPasswd.text(),
                "auradineAltPasswd": self.lineAuradinePasswd.text(),
                "ipolloAltPasswd": self.lineIPolloPasswd.text(),
                "ibelinkAltPasswd": self.lineIbelinkPasswd.text(),
            },
            "firmware": {
                "useAntminerLogin": self.checkUseAntminerLogin.isChecked(),
                "vnishAltPasswd": self.lineVnishPasswd.text(),
            },
        }
        settings["configurator"] = {
            "poolConfig": {
                "autoSetWorkers": self.configurator.checkAutomaticWorkerNames.isChecked(),
                "selectedPoolPreset": self.pool_preset_controller.index,
                "poolPresets": self.pool_preset_controller.snapshot(),
            },
            "firmwareConfig": {
                "firmwarePath": self.configurator.lineSelectedFirmwarePath.text(),
                "enforceCompatibility": self.configurator.checkEnforceFirmwareCompatibility.isChecked(),
                "keepSettings": self.configurator.checkFirmwareUpgradeKeepSettings.isChecked(),
            },
        }
        settings["logs"] = {
            "logLevel": self.comboLogLevel.currentText(),
            "flushOnClose": self.checkFlushOnClose.isChecked(),
            "maxLogSize": self.spinMaxLogSize.value(),
            "onMaxLogSize": self.comboOnMaxLogSize.currentIndex(),
        }
        # update view from configuration
        if self.stackedWidget.currentIndex() == 2:
            self.update_stacked_widget()
        try:
            self.config.validate(settings)
        except ValidationError as exc:
            logger.error(
                f"update_settings: failed to validate config model.\n{exc.__repr__()}"
            )
            self.notify("Status :: Failed to update configuration!", 5000)
            return

        self.notify("Status :: Updated settings to config.", 1000)

    def write_settings(self):
        self.update_settings()
        self.config.write()

    def reset_settings(self):
        ok = QMessageBox.warning(
            self,
            "Confirm Reset Settings",
            "Are you sure you want to reset configuration to default?",
            buttons=QMessageBox.StandardButton.Cancel | QMessageBox.StandardButton.Ok,
        )
        if ok == QMessageBox.StandardButton.Ok:
            logger.info(" reset settings.")
            self.config.write_default()
            self.configurator_controller.set_visible(False)
            self.read_settings()
            self.update_inactive_timer()
            self.update_miner_locate_duration()
            self.update_stacked_widget()
            self.notify("Status :: Successfully restored to default settings.", 5000)

    def update_inactive_timer(self):
        self.groupInactiveTimer.setEnabled(
            not self.menu_bar.actionDisableInactiveTimer.isChecked()
        )
        if self.groupInactiveTimer.isEnabled():
            inactiveDuration = self.spinInactiveTimeout.value() * 60 * 1000
            self.inactive.setInterval(inactiveDuration)
            logger.info(f" update inactive timer duration: {inactiveDuration}ms")
        self.restart_listen()

    def update_miner_locate_duration(self):
        self.locate_duration_ms = self.spinLocateDuration.value() * 1000
        self.action_controller.set_locate_duration_ms(self.locate_duration_ms)
        api_settings.update("locate_duration_ms", self.locate_duration_ms)
        logger.info(f" update miner locate duration: {self.locate_duration_ms}ms.")

    def update_inactive_timer_settings(self):
        if self.checkUseCustomTimeout.isChecked():
            self.spinInactiveTimeout.setEnabled(True)
        else:
            self.spinInactiveTimeout.setValue(self.spinInactiveTimeout.minimum())
            self.spinInactiveTimeout.setEnabled(False)

    def toggle_iprd_settings(self):
        # Discovery replaces manual endpoint selection while it is enabled.
        enabled = self.checkEnableIPRDBackend.isChecked()
        auto_discover = enabled and self.checkEnableIPRDAutoDiscover.isChecked()
        self.checkEnableIPRDAutoDiscover.setEnabled(enabled)
        self.socket_selector.setEnabled(enabled and not auto_discover)
        self.lineIPRDSocketAddress.setEnabled(enabled and not auto_discover)
        self.toolIPRDSocketStatus.setEnabled(enabled)

        # Runtime discovery is started only while listening. Toggling this option
        # restarts the listener through the existing UI signal wiring.

    def show_iprd_socket_error(self, error_str: str):
        logger.error(f"IPRD socket error: {error_str}")
        self.notify(f"Status :: IPRD Socket error: {error_str}")

    def show_iprd_socket_status(self) -> None:
        endpoint = self.iprd_controller.endpoint
        if self.checkEnableIPRDAutoDiscover.isChecked() and endpoint is not None:
            ip = endpoint.host
            port = endpoint.port
            socket_addr = f"[{ip}]:{port}" if ":" in ip else f"{ip}:{port}"
        else:
            socket_addr = self._manual_iprd_endpoint_text()
            if not socket_addr:
                return
            try:
                ip, _port = socket_addr.rsplit(":", 1)
                ip = ip.strip().strip("[]")
                port = int(_port)
            except (ValueError, IndexError):
                logger.error("IPRD socket error: failed to parse socket address.")
                return self.notify("Status :: IPRD socket address invalid!")
        try:
            if not self.iprd_socket.set_socket_addr(ip, port):
                raise ValueError
        except (ValueError, IndexError):
            logger.error("IPRD socket error: failed to parse socket address.")
            return self.notify("Status :: IPRD socket address invalid!")
        else:
            status = self.iprd_socket.status()
            if status is None:
                return
            instance_name = socket_addr
            preset = self.comboIPRDPreset.currentText()
            if not self.checkEnableIPRDAutoDiscover.isChecked() and preset:
                instance_name += f" ({preset})"
            elif self.checkEnableIPRDAutoDiscover.isChecked():
                instance_name += " (discovered)"

            dialog = IPRMessage(
                self,
                "Status information",
                f"""Instance {instance_name}
{status.pretty_print()}
""",
            )
            _ = dialog.exec()

    def toggle_system_tray_settings(self):
        if self.checkEnableSysTray.isChecked():
            self.comboOnWindowClose.setEnabled(True)
        else:
            self.comboOnWindowClose.setCurrentIndex(0)
            self.comboOnWindowClose.setEnabled(False)

    def _update_action_scope(self) -> None:
        checked, hidden, visible = self.table_controller.action_scope_counts()
        if checked:
            scope = f"{checked} selected"
            if hidden:
                scope += f" ({hidden} hidden)"
        elif visible:
            scope = f"All {visible} visible" if visible > 1 else "1 visible miner"
        else:
            scope = "No visible miners"
        self.labelActionScope.setText(scope)
        self.btnClearMinerSelection.setEnabled(bool(checked))
        for button in (self.btnBulkRefresh, self.btnBulkLocate, self.btnBulkControl):
            button.setEnabled(bool(checked or visible))

    def toggle_table_settings(self, enabled: bool):
        self.menu_bar.actionEnableLiveCapture.setEnabled(enabled)
        self.menu_bar.actionOpenSelectedIPs.setEnabled(enabled)
        self.menu_bar.actionCopySelectedElements.setEnabled(enabled)
        self.menu_bar.menuTableAction.setEnabled(enabled)
        self.menu_bar.actionResetSort.setEnabled(enabled)
        self.menu_bar.actionClearTable.setEnabled(enabled)
        self.menu_bar.actionResetSort.setEnabled(enabled)
        self.menu_bar.actionResetView.setEnabled(enabled)
        self.menu_bar.actionImport.setEnabled(enabled)
        self.menu_bar.actionExport.setEnabled(enabled)
        if not enabled:
            self.menu_bar.actionShowConfigurator.setChecked(enabled)
        self.menu_bar.actionShowConfigurator.setEnabled(enabled)

    def toggle_all_listeners(self, enabled: bool):
        for button in self.listenerConfig.buttons():
            button.setChecked(enabled)
        if not enabled:
            for child in self.groupListeners.children():
                if isinstance(child, QWidget):
                    child.setEnabled(True)
        self.restart_listen()

    # actions
    def create_passwd_toggle_action(self, line: QLineEdit) -> QAction:
        passwd_action = line.addAction(
            QIcon(":theme/icons/rc/view.png"),
            QLineEdit.ActionPosition.TrailingPosition,
        )
        passwd_action.setToolTip("Show/Hide password")
        _ = passwd_action.triggered.connect(
            lambda: self.toggle_show_passwd(line, passwd_action)
        )
        return passwd_action

    def toggle_show_passwd(self, line: QLineEdit, action: QAction):
        if line.echoMode() == QLineEdit.EchoMode.Password:
            line.setEchoMode(QLineEdit.EchoMode.Normal)
            action.setIcon(QIcon(":theme/icons/rc/hide.png"))
        elif line.echoMode() == QLineEdit.EchoMode.Normal:
            line.setEchoMode(QLineEdit.EchoMode.Password)
            action.setIcon(QIcon(":theme/icons/rc/view.png"))

    def about(self):
        if not self.aboutDialog or not self.aboutDialog.isVisible():
            self.aboutDialog = IPRAbout(
                self,
                "About",
                f"{IPR_METADATA['name']} is a {IPR_METADATA['desc']}\nVersion {IPR_METADATA['appversion']}\nQt Version {IPR_METADATA['qt']}\n"
                f"Python Version {IPR_METADATA['python']}\n{IPR_METADATA['author']}\nPowered by {IPR_METADATA['company']}\n",
            )
            self.aboutDialog.show()

    def open_log(self):
        _ = QDesktopServices.openUrl(
            QUrl(
                f"file:///{get_log_file().resolve().as_posix()}",
                QUrl.ParsingMode.TolerantMode,
            )
        )

    def open_issues(self):
        _ = webbrowser.open(f"{IPR_METADATA['source']}/issues", new=2)

    def open_source(self):
        _ = webbrowser.open(f"{IPR_METADATA['source']}", new=2)

    def dashboard_url(
        self, host: str, miner_type: MinerType | str | None = None
    ) -> str:
        mtype = (
            miner_type
            if isinstance(miner_type, MinerType)
            else MinerType.from_value(str(miner_type or ""))
        )
        port = 4200 if mtype == MinerType.HIVEGPU else 80
        return f"http://{host}:{port}"

    def open_dashboard(self, host: str, miner_type: MinerType | str | None = None):
        _ = webbrowser.open(self.dashboard_url(host, miner_type), new=2)

    # listener
    def _update_listen_controls(self):
        """Update the enabled state of the listen start/stop buttons based on user listening intent."""
        listening = self._iprd_listening or bool(self.lm.count)
        self.pushIPRListenStart.setEnabled(not listening)
        self.actionSysStartListen.setEnabled(not listening)
        self.pushIPRListenStop.setEnabled(listening)
        self.actionSysStopListen.setEnabled(listening)

    def _has_configured_listener(self) -> bool:
        return (
            any(option.isChecked() for option in self.listenerConfig.buttons())
            or self.checkEnableIPRDBackend.isChecked()
        )

    def _manual_iprd_endpoint_text(self) -> str:
        index = self.socket_preset_controller.index
        presets = self.config.listener.iprd.socket_presets
        if 0 <= index < len(presets):
            return presets[index].socket_addr
        return self.lineIPRDSocketAddress.text()

    def start_listen(self):
        logger.info(" start listeners.")
        if not self._has_configured_listener():
            logger.error(
                "start_listen : no listeners configured. at least one listener needs to be checked."
            )
            self.notify("Status :: Failed to start listeners: No listeners configured")
            return
        if not self.menu_bar.actionDisableInactiveTimer.isChecked():
            self.inactive.start()
        if not self.checkEnableIPRDBackend.isChecked():
            self._iprd_listening = False
            self._last_iprd_error = ""
            started = self.lm.start(self.listenerConfig)
            if not started:
                self.inactive.stop()
                self.set_listen_state(ListenState.READY)
                self._update_listen_controls()
                logger.error(
                    "start_listen : no UDP listeners started; bind failed or configuration has no local listener."
                )
                self.notify(
                    "Status :: Failed to start listeners: Failed to bind or invalid configuration"
                )
                return
            self.set_listen_state(ListenState.LISTENING)
            self._update_listen_controls()
        else:
            # start listening through the IPRD recovery controller.
            self._iprd_listening = True
            self._last_iprd_error = ""
            self._update_listen_controls()
            if self.checkEnableIPRDAutoDiscover.isChecked():
                self.iprd_controller.start_discovery()
            else:
                try:
                    addr, port_text = self._manual_iprd_endpoint_text().rsplit(":", 1)
                    addr = addr.strip().strip("[]")
                    port = int(port_text)
                    self.iprd_controller.start_manual(addr, port)
                except (ValueError, ValidationError):
                    self.stop_listen()
                    logger.error(
                        "start_listen : failed to start IPRD listener! Invalid socket address."
                    )
                    return self.notify(
                        "Status :: Failed to start IPRD Listener: Invalid socket address."
                    )

        listen_status = self._base_status_text().removeprefix("Status :: ")
        logger.info(f"start_listen : {listen_status}")
        if self.is_minimized_to_tray():
            self.sys_tray.showMessage(
                "IPR Listener: Start",
                f"{listen_status}",
                QSystemTrayIcon.MessageIcon.Information,
                3000,
            )

    def stop_listen(self, timeout: bool = False):
        logger.info(" stop listeners.")
        self._iprd_listening = False
        self.inactive.stop()
        if (
            self.menu_bar.actionEnableIDTable.isChecked()
            and self.menu_bar.actionClearTableAfterStopListen.isChecked()
        ):
            self.table_controller.clear()
        # ensure lm is stopped
        self.lm.stop()
        # The controller stops discovery, network monitoring, socket retries, and
        # any pending post-resume recovery as one operation.
        self.iprd_controller.stop()
        self._update_listen_controls()
        self._last_iprd_error = ""
        self.set_listen_state(ListenState.READY)
        if timeout:
            logger.warning("stop_listen : timeout.")
            self.notify("Status :: Inactive timeout. Stopped listeners")
            if self.is_minimized_to_tray():
                self.sys_tray.showMessage(
                    "IPR Listener: Inactive timeout!",
                    "Timeout exceeded. Stopped listeners...",
                    QSystemTrayIcon.MessageIcon.Warning,
                    3000,
                )
            else:
                _ = QMessageBox.warning(
                    self,
                    "Timeout",
                    "Inactive timeout exceeded! Stopped listeners...",
                )
        if self.is_minimized_to_tray():
            self.sys_tray.showMessage(
                "IPR Listener: Stop",
                "Stopped active listener(s).",
                QSystemTrayIcon.MessageIcon.Information,
                3000,
            )

    def restart_listen(self):
        if self.lm.count or self.iprd.active or self._iprd_listening:
            logger.info(" restart listeners.")
            self.stop_listen()
            self.start_listen()

    def show_listener_bind_error(self, error: ListenerError) -> None:
        self.notify(
            f"Status :: Failed to start listening for {error.port_name}: "
            f"{error.message}; {error.port_name} reports will be excluded."
        )
        if self.is_minimized_to_tray():
            self.sys_tray.showMessage(
                "IPR Listener: Error",
                f"Listener {error.port_name} stopped: {error.message}",
                QSystemTrayIcon.MessageIcon.Warning,
                5000,
            )

    def show_listener_error(self, error: ListenerError) -> None:
        if self.lm.count:
            # refresh the persistent status with the remaining listeners.
            self.set_listen_state(ListenState.LISTENING)
            message = (
                f"Status :: Listener for {error.port_name} stopped: "
                f"{error.message}; continuing without."
            )
        else:
            # no UDP listeners remain
            self.inactive.stop()
            self.set_listen_state(ListenState.READY)
            message = (
                f"Status :: Listener for {error.port_name} stopped: "
                f"{error.message}; no more active listeners."
            )
        self._update_listen_controls()
        self.notify(message)
        if self.is_minimized_to_tray():
            self.sys_tray.showMessage(
                "IPR Listener: Error",
                f"Listener {error.port_name} stopped: {error.message}",
                QSystemTrayIcon.MessageIcon.Warning,
                5000,
            )

    def on_iprd_discovery_error(self, error_str: str) -> None:
        logger.error(f"IPRD discovery error: {error_str}")
        if self.checkEnableIPRDAutoDiscover.isChecked():
            self.notify(f"Status :: IPRD discovery error: {error_str}")
            if self.is_minimized_to_tray():
                self.sys_tray.showMessage(
                    "IPR Listener: Error",
                    f"IPRD discovery error: {error_str}",
                    QSystemTrayIcon.MessageIcon.Warning,
                    5000,
                )

    def on_iprd_network_error(self, error_str: str) -> None:
        logger.error(f"IPRD network monitor error: {error_str}")
        if self._iprd_listening:
            self.notify(f"Status :: IPRD network monitor error: {error_str}")
            if self.is_minimized_to_tray():
                self.sys_tray.showMessage(
                    "IPR Listener: Error",
                    f"IPRD network monitor error: {error_str}",
                    QSystemTrayIcon.MessageIcon.Warning,
                    5000,
                )

    def on_iprd_controller_error(self, error_str: str) -> None:
        logger.error(f"IPRD recovery error: {error_str}")
        self.notify(f"Status :: IPRD recovery error: {error_str}")
        if self.is_minimized_to_tray():
            self.sys_tray.showMessage(
                "IPR Listener: Error",
                f"IPRD recovery error: {error_str}",
                QSystemTrayIcon.MessageIcon.Warning,
                5000,
            )

    def on_iprd_controller_state_changed(self, state: IPRDControllerState) -> None:
        state_map = {
            IPRDControllerState.STOPPED: ListenState.READY,
            IPRDControllerState.WAITING_FOR_NETWORK: ListenState.WAITING_FOR_NETWORK,
            IPRDControllerState.DISCOVERING: ListenState.DISCOVERING,
            IPRDControllerState.CONNECTING: ListenState.CONNECTING,
            IPRDControllerState.CONNECTED: ListenState.SUBSCRIBED,
            IPRDControllerState.RETRYING: ListenState.RECONNECTING,
            IPRDControllerState.SUSPENDED: ListenState.SUSPENDED,
        }
        if state is IPRDControllerState.STOPPED and not self.iprd_controller.listening:
            self._iprd_listening = False
            self.inactive.stop()
            self._update_listen_controls()
        self.set_listen_state(state_map[state])

    def on_iprd_subscribed(self):
        self._last_iprd_error = ""
        self.set_listen_state(ListenState.SUBSCRIBED)
        if self.is_minimized_to_tray():
            self.sys_tray.showMessage(
                "IPR Listener: Connected",
                f"Subscribed to {self.iprd_controller.listener!r}",
                QSystemTrayIcon.MessageIcon.Information,
                3000,
            )

    def show_iprd_error(self, error_str: str):
        # The controller emits connection_error once per retry cycle, immediately
        # followed by reconnecting. Rather than flash a standalone error message
        # that the reconnect status would instantly overwrite, we stash the reason so it
        # can be folded into the persistent "reconnecting…" message.
        logger.error(f" received IPRD Listener error: {error_str}")
        self._last_iprd_error = error_str

    def on_iprd_reconnecting(self, delay_ms: int):
        self._reconnect_delay_ms = delay_ms
        self.set_listen_state(ListenState.RECONNECTING)
        if self.is_minimized_to_tray():
            self.sys_tray.showMessage(
                "IPR Listener: Reconnecting...",
                f"Reconnecting in {delay_ms}ms.",
                QSystemTrayIcon.MessageIcon.Information,
                2000,
            )

    @asyncSlot(IPReport)
    async def process_result(self, result: IPReport) -> None:
        # reset inactive timer
        if self.inactive.isActive():
            self.inactive.start()
        logger.debug(
            f"process_result : got {result.ip}, {result.mac}, {result.serial}, {result.miner_hint} from listener."
        )
        if result.ip in self._processing_report_ips:
            logger.warning(
                f"process_result : ignoring duplicate report for {result.ip} while processing is in progress."
            )
            return

        self._processing_report_ips.add(result.ip)
        try:
            async with self._report_processing_lock:
                await self._process_result(result)
        finally:
            self._processing_report_ips.discard(result.ip)

    async def _process_result(self, result: IPReport) -> None:
        # identify miner type from src ip
        miner_type = await self.asic.identify(ip=result.ip, miner_hint=result.hint)
        error: Exception | None = None
        if miner_type == MinerType.UNKNOWN:
            miner_data = MinerData(
                recv_at=int(result.updated_at),
                ip=result.ip,
                mac=result.mac,
                # in the event of an unsupported miner or API is not ready,
                # use the report's miner hint to provide a fallback type
                type=MinerType.from_value(result.miner_hint),
            )
        else:
            # get miner data from src ip
            alt_pwd = self.get_client_auth(miner_type=miner_type)
            res = await self.asic.get_miner_data(miner_type, result.ip, alt_pwd=alt_pwd)
            miner_data = res.miner_data
            # an unsupported backend is non-fatal; still surface partial data
            if isinstance(res.error, UnknownClientError):
                logger.warning(f"process_result : {res.error!s}")
            else:
                error = res.error

        # check versus current listen configuration if listen filter is enabled
        if self.checkEnableListenFilter.isChecked() and str(miner_data.type) not in [
            btn.text().lower()
            for btn in self.listenerConfig.buttons()
            if btn.isChecked()
        ]:
            logger.warning(
                f"process_result: received miner type {miner_data.type} outside of enabled filter. Ignoring..."
            )
            return self.notify(
                f"Status :: Got miner type: {str(miner_data.type).capitalize()} outside of listener configuration.",
                8000,
            )
        miner_data.recv_at = int(result.updated_at)
        miner_data.ip = result.ip
        miner_data.mac = miner_data.mac or result.mac
        miner_data.serial = result.serial if result.serial else miner_data.serial
        miner_data.ip_report = result
        # let user know that we got an error and may not have complete data
        if error:
            self.notify(
                f"Status :: Failed to get complete miner data {result.ip}: {error!s}",
                5000,
            )
            return self.show_confirmation(miner_data)

        logger.debug(f"process_result: got miner data: {miner_data}.")
        self.notify(
            f"Status :: Got {miner_data.type}: IP:{miner_data.ip}, MAC:{miner_data.mac}",
            5000,
        )
        self.show_confirmation(miner_data)

    # ip confirmation
    def show_confirmation(self, result: MinerData):
        logger.info(" show IP confirmation.")
        ip = result.ip or "N/A"
        mac = result.mac or "N/A"
        type_str = str(result.type).capitalize()
        if result.type != MinerType.UNKNOWN:
            firmware = result.firmware or "N/A"
            type_str = f"{type_str} ({firmware})"

        recv_timestamp = QDateTime.fromSecsSinceEpoch(result.recv_at or 0).toString()
        if self.menu_bar.actionAlwaysOpenIPInBrowser.isChecked():
            self.open_dashboard(ip, result.type)
        if self.menu_bar.actionEnableIDTable.isChecked() and self.isVisible():
            logger.info("show_confirmation : populate ID table.")
            if self.menu_bar.actionEnableLiveCapture.isChecked():
                _ = self.table_controller.populate_data(result)
            else:
                _ = self.table_controller.populate_data(result, dedupe_key="mac")
            self.activateWindow()
        else:
            confirm = IPRConfirmation(self.menu_bar.actionConfirmsStayOnTop.isChecked())
            _ = confirm.actionOpenDashboard.triggered.connect(
                lambda: self.open_dashboard(ip, result.type)
            )

            logger.info("show_confirmation : show IPRConfirmation.")
            confirm.lineRecvAtField.setText(recv_timestamp)
            confirm.lineIPField.setText(ip)
            confirm.lineMACField.setText(mac)
            confirm.lineASICField.setText(type_str)
            self.confirms.append(confirm)
            if self.is_minimized_to_tray():
                self.sys_tray.showMessage(
                    "Received IPR Confirmation",
                    f"IP: {ip}, MAC: {mac}",
                    QSystemTrayIcon.MessageIcon.Information,
                    15000,
                )
            confirm.showNormal()
            confirm.activateWindow()
            confirm.raise_()

    def get_client_auth(self, miner_type: MinerType) -> str | None:
        client_auth: str | None = None
        match miner_type:
            case MinerType.ANTMINER:
                client_auth = self.lineAntminerPasswd.text()
            case MinerType.WHATSMINER:
                client_auth = self.lineWhatsminerPasswd.text()
            case MinerType.GOLDSHELL:
                client_auth = self.lineGoldshellPasswd.text()
            case MinerType.VOLCMINER:
                client_auth = self.lineVolcminerPasswd.text()
            case MinerType.SEALMINER:
                client_auth = self.lineSealminerPasswd.text()
            case MinerType.ICERIVER:
                client_auth = self.lineIceriverPasswd.text()
            case MinerType.ELPHAPEX:
                client_auth = self.lineElphapexPasswd.text()
            case MinerType.AURADINE:
                client_auth = self.lineAuradinePasswd.text()
            case MinerType.IPOLLO:
                client_auth = self.lineIPolloPasswd.text()
            case MinerType.IBELINK:
                client_auth = self.lineIbelinkPasswd.text()
            case MinerType.VNISH:
                if not self.checkUseAntminerLogin.isChecked():
                    client_auth = self.lineVnishPasswd.text()
                else:
                    client_auth = self.lineAntminerPasswd.text()
            case _:
                return None
        return client_auth

    # exit
    def close_to_tray_or_exit(self):
        if (
            self.checkEnableSysTray.isChecked()
            and self.comboOnWindowClose.currentIndex() == 0
        ):
            self.hide()
            self.sys_tray.show()
            self.sys_tray.showMessage(
                "Minimized to tray",
                "BitCapIPR is now running in the background.",
                QSystemTrayIcon.MessageIcon.Information,
                3000,
            )
        else:
            self.quit()

    def killall(self):
        logger.info(" kill all confirmations.")
        for c in self.confirms:
            _ = c.close()
            c.deleteLater()
        self.confirms = []
        self.notify("Status :: Killed all confirmations.", 3000)

    def quit(self):
        if self._quitting:
            return
        self._quitting = True
        if self._app_instance is not None:
            self._app_instance.removeEventFilter(self)
            self._apply_resize_cursor(None)
        if self.is_minimized_to_tray():
            self.toggle_visibility()
        self.sys_tray.hide()
        self.update_controller.stop()
        self.action_controller.stop()
        _ = self.iprd_controller.report_received.disconnect(self.process_result)
        _ = self.iprd_controller.state_changed.disconnect(
            self.on_iprd_controller_state_changed
        )
        _ = self.iprd_controller.error.disconnect(self.on_iprd_controller_error)
        _ = self.iprd_controller.connection_error.disconnect(self.show_iprd_error)
        _ = self.iprd_controller.reconnecting.disconnect(self.on_iprd_reconnecting)
        _ = self.iprd_discovery.error.disconnect(self.on_iprd_discovery_error)
        _ = self.iprd_network.error.disconnect(self.on_iprd_network_error)
        _ = self.iprd.subscribed.disconnect(self.on_iprd_subscribed)
        _ = self.iprd_controller.close()
        _ = self.power.aboutToSuspend.disconnect(self.on_suspend)
        _ = self.power.resumed.disconnect(self.on_resume)
        self.lm.stop()
        _ = self.lm.report_received.disconnect(self.process_result)
        _ = self.lm.error_received.disconnect(self.show_listener_error)
        _ = self.lm.bind_failed.disconnect(self.show_listener_bind_error)
        self.killall()
        logger.info(" write settings to disk.")
        self.write_settings()
        logger.info(" exit app.")
        # flush log on close if set
        if self.checkFlushOnClose.isChecked():
            for handler in logger.root.handlers:
                if isinstance(handler, RotatingFileHandler):
                    handler.doRollover()
        _ = self.close()
        self.deleteLater()
