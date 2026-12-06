# -*- coding: utf-8 -*-

################################################################################
## Form generated from reading UI file 'configurator.ui'
##
## Created by: Qt User Interface Compiler version 6.12.1
##
## WARNING! All changes made in this file will be lost when recompiling UI file!
################################################################################

from PySide6.QtCore import (QCoreApplication, QDate, QDateTime, QLocale,
    QMetaObject, QObject, QPoint, QRect,
    QSize, QTime, QUrl, Qt)
from PySide6.QtGui import (QBrush, QColor, QConicalGradient, QCursor,
    QFont, QFontDatabase, QGradient, QIcon,
    QImage, QKeySequence, QLinearGradient, QPainter,
    QPalette, QPixmap, QRadialGradient, QTransform)
from PySide6.QtWidgets import (QApplication, QCheckBox, QDialog, QGridLayout,
    QGroupBox, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QSizePolicy, QSpacerItem, QTabWidget,
    QVBoxLayout, QWidget)

class Ui_Configurator(object):
    def setupUi(self, Configurator):
        if not Configurator.objectName():
            Configurator.setObjectName(u"Configurator")
        Configurator.resize(600, 375)
        sizePolicy = QSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        sizePolicy.setHorizontalStretch(0)
        sizePolicy.setVerticalStretch(0)
        sizePolicy.setHeightForWidth(Configurator.sizePolicy().hasHeightForWidth())
        Configurator.setSizePolicy(sizePolicy)
        Configurator.setMinimumSize(QSize(600, 375))
        Configurator.setMaximumSize(QSize(850, 375))
        Configurator.setBaseSize(QSize(600, 375))
        Configurator.setSizeGripEnabled(True)
        Configurator.setModal(False)
        self.verticalLayout = QVBoxLayout(Configurator)
        self.verticalLayout.setObjectName(u"verticalLayout")
        self.verticalLayout.setContentsMargins(9, 0, 9, 9)
        self.titleBarWidget = QWidget(Configurator)
        self.titleBarWidget.setObjectName(u"titleBarWidget")
        sizePolicy1 = QSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        sizePolicy1.setHorizontalStretch(0)
        sizePolicy1.setVerticalStretch(0)
        sizePolicy1.setHeightForWidth(self.titleBarWidget.sizePolicy().hasHeightForWidth())
        self.titleBarWidget.setSizePolicy(sizePolicy1)
        self.titleBarWidget.setMinimumSize(QSize(0, 30))
        self.titleBarWidget.setMaximumSize(QSize(16777215, 30))
        self.horizontalLayout = QHBoxLayout(self.titleBarWidget)
        self.horizontalLayout.setObjectName(u"horizontalLayout")
        self.horizontalLayout.setContentsMargins(-1, -1, -1, 0)

        self.verticalLayout.addWidget(self.titleBarWidget)

        self.tabConfigurator = QTabWidget(Configurator)
        self.tabConfigurator.setObjectName(u"tabConfigurator")
        sizePolicy2 = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        sizePolicy2.setHorizontalStretch(0)
        sizePolicy2.setVerticalStretch(0)
        sizePolicy2.setHeightForWidth(self.tabConfigurator.sizePolicy().hasHeightForWidth())
        self.tabConfigurator.setSizePolicy(sizePolicy2)
        self.poolConfigurator = QWidget()
        self.poolConfigurator.setObjectName(u"poolConfigurator")
        self.verticalLayout_17 = QVBoxLayout(self.poolConfigurator)
        self.verticalLayout_17.setObjectName(u"verticalLayout_17")
        self.presetControl = QWidget(self.poolConfigurator)
        self.presetControl.setObjectName(u"presetControl")
        self.presetControl.setMinimumSize(QSize(0, 50))
        self.horizontalLayout_4 = QHBoxLayout(self.presetControl)
        self.horizontalLayout_4.setSpacing(0)
        self.horizontalLayout_4.setObjectName(u"horizontalLayout_4")
        self.horizontalLayout_4.setContentsMargins(0, 0, 0, 0)
        self.poolSelector = QWidget(self.presetControl)
        self.poolSelector.setObjectName(u"poolSelector")
        self.poolSelector.setMaximumSize(QSize(450, 16777215))
        self.horizontalLayout_5 = QHBoxLayout(self.poolSelector)
        self.horizontalLayout_5.setSpacing(5)
        self.horizontalLayout_5.setObjectName(u"horizontalLayout_5")
        self.horizontalLayout_5.setContentsMargins(10, 9, 9, 9)
        self.label_25 = QLabel(self.poolSelector)
        self.label_25.setObjectName(u"label_25")
        self.label_25.setMaximumSize(QSize(65, 32))
        self.label_25.setAlignment(Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignVCenter)

        self.horizontalLayout_5.addWidget(self.label_25)


        self.horizontalLayout_4.addWidget(self.poolSelector)

        self.presetButtons = QWidget(self.presetControl)
        self.presetButtons.setObjectName(u"presetButtons")
        self.presetButtons.setMaximumSize(QSize(300, 16777215))
        self.horizontalLayout_6 = QHBoxLayout(self.presetButtons)
        self.horizontalLayout_6.setSpacing(5)
        self.horizontalLayout_6.setObjectName(u"horizontalLayout_6")
        self.checkAutomaticWorkerNames = QCheckBox(self.presetButtons)
        self.checkAutomaticWorkerNames.setObjectName(u"checkAutomaticWorkerNames")
        self.checkAutomaticWorkerNames.setMinimumSize(QSize(95, 25))
        self.checkAutomaticWorkerNames.setMaximumSize(QSize(130, 25))

        self.horizontalLayout_6.addWidget(self.checkAutomaticWorkerNames)

        self.actionIPRSavePreset = QPushButton(self.presetButtons)
        self.actionIPRSavePreset.setObjectName(u"actionIPRSavePreset")
        self.actionIPRSavePreset.setMaximumSize(QSize(180, 25))
        self.actionIPRSavePreset.setAutoDefault(False)

        self.horizontalLayout_6.addWidget(self.actionIPRSavePreset)

        self.actionIPRClearPreset = QPushButton(self.presetButtons)
        self.actionIPRClearPreset.setObjectName(u"actionIPRClearPreset")
        self.actionIPRClearPreset.setMaximumSize(QSize(180, 25))
        self.actionIPRClearPreset.setAutoDefault(False)

        self.horizontalLayout_6.addWidget(self.actionIPRClearPreset)


        self.horizontalLayout_4.addWidget(self.presetButtons)

        self.horizontalSpacer_2 = QSpacerItem(0, 20, QSizePolicy.Policy.MinimumExpanding, QSizePolicy.Policy.Minimum)

        self.horizontalLayout_4.addItem(self.horizontalSpacer_2)


        self.verticalLayout_17.addWidget(self.presetControl)

        self.pool1Config = QWidget(self.poolConfigurator)
        self.pool1Config.setObjectName(u"pool1Config")
        self.pool1Config.setMinimumSize(QSize(0, 50))
        self.horizontalLayout_22 = QHBoxLayout(self.pool1Config)
        self.horizontalLayout_22.setObjectName(u"horizontalLayout_22")
        self.label_19 = QLabel(self.pool1Config)
        self.label_19.setObjectName(u"label_19")
        self.label_19.setAlignment(Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignVCenter)

        self.horizontalLayout_22.addWidget(self.label_19)

        self.linePoolURL = QLineEdit(self.pool1Config)
        self.linePoolURL.setObjectName(u"linePoolURL")
        sizePolicy3 = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        sizePolicy3.setHorizontalStretch(0)
        sizePolicy3.setVerticalStretch(0)
        sizePolicy3.setHeightForWidth(self.linePoolURL.sizePolicy().hasHeightForWidth())
        self.linePoolURL.setSizePolicy(sizePolicy3)
        self.linePoolURL.setMinimumSize(QSize(130, 25))
        self.linePoolURL.setMaximumSize(QSize(415, 25))

        self.horizontalLayout_22.addWidget(self.linePoolURL)

        self.label_20 = QLabel(self.pool1Config)
        self.label_20.setObjectName(u"label_20")
        self.label_20.setAlignment(Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignVCenter)

        self.horizontalLayout_22.addWidget(self.label_20)

        self.linePoolUser = QLineEdit(self.pool1Config)
        self.linePoolUser.setObjectName(u"linePoolUser")
        self.linePoolUser.setMinimumSize(QSize(130, 25))
        self.linePoolUser.setMaximumSize(QSize(415, 25))

        self.horizontalLayout_22.addWidget(self.linePoolUser)

        self.label_21 = QLabel(self.pool1Config)
        self.label_21.setObjectName(u"label_21")
        self.label_21.setAlignment(Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignVCenter)

        self.horizontalLayout_22.addWidget(self.label_21)

        self.linePoolPasswd = QLineEdit(self.pool1Config)
        self.linePoolPasswd.setObjectName(u"linePoolPasswd")
        self.linePoolPasswd.setMinimumSize(QSize(0, 25))
        self.linePoolPasswd.setMaximumSize(QSize(150, 25))
        self.linePoolPasswd.setEchoMode(QLineEdit.EchoMode.Password)

        self.horizontalLayout_22.addWidget(self.linePoolPasswd)


        self.verticalLayout_17.addWidget(self.pool1Config)

        self.pool2Config = QWidget(self.poolConfigurator)
        self.pool2Config.setObjectName(u"pool2Config")
        self.pool2Config.setMinimumSize(QSize(0, 50))
        self.horizontalLayout_29 = QHBoxLayout(self.pool2Config)
        self.horizontalLayout_29.setObjectName(u"horizontalLayout_29")
        self.label_24 = QLabel(self.pool2Config)
        self.label_24.setObjectName(u"label_24")
        self.label_24.setAlignment(Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignVCenter)

        self.horizontalLayout_29.addWidget(self.label_24)

        self.linePoolURL_2 = QLineEdit(self.pool2Config)
        self.linePoolURL_2.setObjectName(u"linePoolURL_2")
        self.linePoolURL_2.setMinimumSize(QSize(130, 25))
        self.linePoolURL_2.setMaximumSize(QSize(415, 25))

        self.horizontalLayout_29.addWidget(self.linePoolURL_2)

        self.label_26 = QLabel(self.pool2Config)
        self.label_26.setObjectName(u"label_26")
        self.label_26.setAlignment(Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignVCenter)

        self.horizontalLayout_29.addWidget(self.label_26)

        self.linePoolUser_2 = QLineEdit(self.pool2Config)
        self.linePoolUser_2.setObjectName(u"linePoolUser_2")
        self.linePoolUser_2.setMinimumSize(QSize(130, 25))
        self.linePoolUser_2.setMaximumSize(QSize(415, 25))

        self.horizontalLayout_29.addWidget(self.linePoolUser_2)

        self.label_27 = QLabel(self.pool2Config)
        self.label_27.setObjectName(u"label_27")
        self.label_27.setAlignment(Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignVCenter)

        self.horizontalLayout_29.addWidget(self.label_27)

        self.linePoolPasswd_2 = QLineEdit(self.pool2Config)
        self.linePoolPasswd_2.setObjectName(u"linePoolPasswd_2")
        self.linePoolPasswd_2.setMinimumSize(QSize(0, 25))
        self.linePoolPasswd_2.setMaximumSize(QSize(150, 25))
        self.linePoolPasswd_2.setEchoMode(QLineEdit.EchoMode.Password)

        self.horizontalLayout_29.addWidget(self.linePoolPasswd_2)


        self.verticalLayout_17.addWidget(self.pool2Config)

        self.pool3Config = QWidget(self.poolConfigurator)
        self.pool3Config.setObjectName(u"pool3Config")
        self.pool3Config.setMinimumSize(QSize(0, 50))
        self.horizontalLayout_19 = QHBoxLayout(self.pool3Config)
        self.horizontalLayout_19.setObjectName(u"horizontalLayout_19")
        self.label_4 = QLabel(self.pool3Config)
        self.label_4.setObjectName(u"label_4")
        self.label_4.setAlignment(Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignVCenter)

        self.horizontalLayout_19.addWidget(self.label_4)

        self.linePoolURL_3 = QLineEdit(self.pool3Config)
        self.linePoolURL_3.setObjectName(u"linePoolURL_3")
        self.linePoolURL_3.setMinimumSize(QSize(130, 0))
        self.linePoolURL_3.setMaximumSize(QSize(415, 16777215))

        self.horizontalLayout_19.addWidget(self.linePoolURL_3)

        self.label_22 = QLabel(self.pool3Config)
        self.label_22.setObjectName(u"label_22")
        self.label_22.setAlignment(Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignVCenter)

        self.horizontalLayout_19.addWidget(self.label_22)

        self.linePoolUser_3 = QLineEdit(self.pool3Config)
        self.linePoolUser_3.setObjectName(u"linePoolUser_3")
        self.linePoolUser_3.setMinimumSize(QSize(130, 25))
        self.linePoolUser_3.setMaximumSize(QSize(415, 25))

        self.horizontalLayout_19.addWidget(self.linePoolUser_3)

        self.label_23 = QLabel(self.pool3Config)
        self.label_23.setObjectName(u"label_23")
        self.label_23.setAlignment(Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignVCenter)

        self.horizontalLayout_19.addWidget(self.label_23)

        self.linePoolPasswd_3 = QLineEdit(self.pool3Config)
        self.linePoolPasswd_3.setObjectName(u"linePoolPasswd_3")
        self.linePoolPasswd_3.setMinimumSize(QSize(0, 25))
        self.linePoolPasswd_3.setMaximumSize(QSize(150, 25))
        self.linePoolPasswd_3.setEchoMode(QLineEdit.EchoMode.Password)

        self.horizontalLayout_19.addWidget(self.linePoolPasswd_3)


        self.verticalLayout_17.addWidget(self.pool3Config)

        self.tabConfigurator.addTab(self.poolConfigurator, "")
        self.passwdConfigurator = QWidget()
        self.passwdConfigurator.setObjectName(u"passwdConfigurator")
        self.verticalLayout_14 = QVBoxLayout(self.passwdConfigurator)
        self.verticalLayout_14.setObjectName(u"verticalLayout_14")
        self.passwdOptions = QWidget(self.passwdConfigurator)
        self.passwdOptions.setObjectName(u"passwdOptions")
        sizePolicy1.setHeightForWidth(self.passwdOptions.sizePolicy().hasHeightForWidth())
        self.passwdOptions.setSizePolicy(sizePolicy1)
        self.passwdOptions.setMinimumSize(QSize(0, 50))
        self.horizontalLayout_9 = QHBoxLayout(self.passwdOptions)
        self.horizontalLayout_9.setSpacing(6)
        self.horizontalLayout_9.setObjectName(u"horizontalLayout_9")
        self.horizontalLayout_9.setContentsMargins(0, 0, 0, 0)
        self.checkUseNonDefaultPasswd = QCheckBox(self.passwdOptions)
        self.checkUseNonDefaultPasswd.setObjectName(u"checkUseNonDefaultPasswd")

        self.horizontalLayout_9.addWidget(self.checkUseNonDefaultPasswd)

        self.actionIPRStoreAsAlternative = QPushButton(self.passwdOptions)
        self.actionIPRStoreAsAlternative.setObjectName(u"actionIPRStoreAsAlternative")
        self.actionIPRStoreAsAlternative.setAutoDefault(False)

        self.horizontalLayout_9.addWidget(self.actionIPRStoreAsAlternative)

        self.horizontalSpacer_7 = QSpacerItem(40, 20, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        self.horizontalLayout_9.addItem(self.horizontalSpacer_7)


        self.verticalLayout_14.addWidget(self.passwdOptions)

        self.passwdConfig = QWidget(self.passwdConfigurator)
        self.passwdConfig.setObjectName(u"passwdConfig")
        self.gridLayout_21 = QGridLayout(self.passwdConfig)
        self.gridLayout_21.setSpacing(15)
        self.gridLayout_21.setObjectName(u"gridLayout_21")
        self.gridLayout_21.setContentsMargins(9, 9, 9, 9)
        self.linePasswdNew = QLineEdit(self.passwdConfig)
        self.linePasswdNew.setObjectName(u"linePasswdNew")
        sizePolicy1.setHeightForWidth(self.linePasswdNew.sizePolicy().hasHeightForWidth())
        self.linePasswdNew.setSizePolicy(sizePolicy1)
        self.linePasswdNew.setMinimumSize(QSize(180, 25))
        self.linePasswdNew.setEchoMode(QLineEdit.EchoMode.Password)

        self.gridLayout_21.addWidget(self.linePasswdNew, 1, 1, 1, 1)

        self.linePasswdCurrent = QLineEdit(self.passwdConfig)
        self.linePasswdCurrent.setObjectName(u"linePasswdCurrent")
        self.linePasswdCurrent.setEnabled(False)
        sizePolicy1.setHeightForWidth(self.linePasswdCurrent.sizePolicy().hasHeightForWidth())
        self.linePasswdCurrent.setSizePolicy(sizePolicy1)
        self.linePasswdCurrent.setMinimumSize(QSize(180, 25))
        self.linePasswdCurrent.setEchoMode(QLineEdit.EchoMode.Password)

        self.gridLayout_21.addWidget(self.linePasswdCurrent, 0, 1, 1, 1)

        self.label_32 = QLabel(self.passwdConfig)
        self.label_32.setObjectName(u"label_32")

        self.gridLayout_21.addWidget(self.label_32, 1, 0, 1, 1)

        self.label_31 = QLabel(self.passwdConfig)
        self.label_31.setObjectName(u"label_31")

        self.gridLayout_21.addWidget(self.label_31, 0, 0, 1, 1)

        self.label_33 = QLabel(self.passwdConfig)
        self.label_33.setObjectName(u"label_33")

        self.gridLayout_21.addWidget(self.label_33, 2, 0, 1, 1)

        self.linePasswdConfirm = QLineEdit(self.passwdConfig)
        self.linePasswdConfirm.setObjectName(u"linePasswdConfirm")
        sizePolicy1.setHeightForWidth(self.linePasswdConfirm.sizePolicy().hasHeightForWidth())
        self.linePasswdConfirm.setSizePolicy(sizePolicy1)
        self.linePasswdConfirm.setMinimumSize(QSize(180, 25))
        self.linePasswdConfirm.setEchoMode(QLineEdit.EchoMode.Password)

        self.gridLayout_21.addWidget(self.linePasswdConfirm, 2, 1, 1, 1)


        self.verticalLayout_14.addWidget(self.passwdConfig)

        self.tabConfigurator.addTab(self.passwdConfigurator, "")
        self.firmwareConfigurator = QWidget()
        self.firmwareConfigurator.setObjectName(u"firmwareConfigurator")
        self.firmwareConfigurator.setEnabled(True)
        self.verticalLayout_16 = QVBoxLayout(self.firmwareConfigurator)
        self.verticalLayout_16.setObjectName(u"verticalLayout_16")
        self.groupUpdateFirmware = QGroupBox(self.firmwareConfigurator)
        self.groupUpdateFirmware.setObjectName(u"groupUpdateFirmware")
        self.verticalLayout_18 = QVBoxLayout(self.groupUpdateFirmware)
        self.verticalLayout_18.setObjectName(u"verticalLayout_18")
        self.firmwareUpdateConfig = QGridLayout()
        self.firmwareUpdateConfig.setObjectName(u"firmwareUpdateConfig")
        self.lineSelectedFirmwarePath = QLineEdit(self.groupUpdateFirmware)
        self.lineSelectedFirmwarePath.setObjectName(u"lineSelectedFirmwarePath")
        sizePolicy1.setHeightForWidth(self.lineSelectedFirmwarePath.sizePolicy().hasHeightForWidth())
        self.lineSelectedFirmwarePath.setSizePolicy(sizePolicy1)
        self.lineSelectedFirmwarePath.setReadOnly(True)

        self.firmwareUpdateConfig.addWidget(self.lineSelectedFirmwarePath, 0, 0, 1, 1)

        self.actionSelectLocalFirmware = QPushButton(self.groupUpdateFirmware)
        self.actionSelectLocalFirmware.setObjectName(u"actionSelectLocalFirmware")
        self.actionSelectLocalFirmware.setMaximumSize(QSize(400, 25))
        self.actionSelectLocalFirmware.setAutoDefault(False)

        self.firmwareUpdateConfig.addWidget(self.actionSelectLocalFirmware, 0, 1, 1, 1)


        self.verticalLayout_18.addLayout(self.firmwareUpdateConfig)

        self.checkEnforceFirmwareCompatibility = QCheckBox(self.groupUpdateFirmware)
        self.checkEnforceFirmwareCompatibility.setObjectName(u"checkEnforceFirmwareCompatibility")
        self.checkEnforceFirmwareCompatibility.setChecked(True)

        self.verticalLayout_18.addWidget(self.checkEnforceFirmwareCompatibility)

        self.checkFirmwareUpgradeKeepSettings = QCheckBox(self.groupUpdateFirmware)
        self.checkFirmwareUpgradeKeepSettings.setObjectName(u"checkFirmwareUpgradeKeepSettings")
        self.checkFirmwareUpgradeKeepSettings.setChecked(True)

        self.verticalLayout_18.addWidget(self.checkFirmwareUpgradeKeepSettings)


        self.verticalLayout_16.addWidget(self.groupUpdateFirmware)

        self.groupRestoreFirmware = QGroupBox(self.firmwareConfigurator)
        self.groupRestoreFirmware.setObjectName(u"groupRestoreFirmware")
        self.verticalLayout_19 = QVBoxLayout(self.groupRestoreFirmware)
        self.verticalLayout_19.setObjectName(u"verticalLayout_19")
        self.gridLayout = QGridLayout()
        self.gridLayout.setObjectName(u"gridLayout")
        self.actionResetFirmware = QPushButton(self.groupRestoreFirmware)
        self.actionResetFirmware.setObjectName(u"actionResetFirmware")
        self.actionResetFirmware.setAutoDefault(False)

        self.gridLayout.addWidget(self.actionResetFirmware, 0, 2, 1, 1)

        self.label_34 = QLabel(self.groupRestoreFirmware)
        self.label_34.setObjectName(u"label_34")

        self.gridLayout.addWidget(self.label_34, 0, 1, 1, 1)


        self.verticalLayout_19.addLayout(self.gridLayout)

        self.gridLayout_22 = QGridLayout()
        self.gridLayout_22.setObjectName(u"gridLayout_22")
        self.label_35 = QLabel(self.groupRestoreFirmware)
        self.label_35.setObjectName(u"label_35")

        self.gridLayout_22.addWidget(self.label_35, 0, 0, 1, 1)

        self.actionRollbackFirmware = QPushButton(self.groupRestoreFirmware)
        self.actionRollbackFirmware.setObjectName(u"actionRollbackFirmware")
        self.actionRollbackFirmware.setAutoDefault(False)

        self.gridLayout_22.addWidget(self.actionRollbackFirmware, 0, 1, 1, 1)


        self.verticalLayout_19.addLayout(self.gridLayout_22)


        self.verticalLayout_16.addWidget(self.groupRestoreFirmware)

        self.tabConfigurator.addTab(self.firmwareConfigurator, "")

        self.verticalLayout.addWidget(self.tabConfigurator)

        self.configuratorControls = QWidget(Configurator)
        self.configuratorControls.setObjectName(u"configuratorControls")
        self.gridLayout_20 = QGridLayout(self.configuratorControls)
        self.gridLayout_20.setObjectName(u"gridLayout_20")
        self.gridLayout_20.setContentsMargins(0, 0, 0, 0)
        self.btnConfiguratorCancel = QPushButton(self.configuratorControls)
        self.btnConfiguratorCancel.setObjectName(u"btnConfiguratorCancel")
        self.btnConfiguratorCancel.setAutoDefault(False)

        self.gridLayout_20.addWidget(self.btnConfiguratorCancel, 0, 3, 1, 1)

        self.btnConfiguratorApply = QPushButton(self.configuratorControls)
        self.btnConfiguratorApply.setObjectName(u"btnConfiguratorApply")
        self.btnConfiguratorApply.setAutoDefault(False)

        self.gridLayout_20.addWidget(self.btnConfiguratorApply, 0, 4, 1, 1)


        self.verticalLayout.addWidget(self.configuratorControls)


        self.retranslateUi(Configurator)

        self.tabConfigurator.setCurrentIndex(0)


        QMetaObject.connectSlotsByName(Configurator)
    # setupUi

    def retranslateUi(self, Configurator):
        Configurator.setWindowTitle(QCoreApplication.translate("Configurator", u"Dialog", None))
        self.label_25.setText(QCoreApplication.translate("Configurator", u"Preset:", None))
        self.label_25.setProperty(u"StyleClass", QCoreApplication.translate("Configurator", u"setText", None))
#if QT_CONFIG(tooltip)
        self.checkAutomaticWorkerNames.setToolTip(QCoreApplication.translate("Configurator", u"Automatically append unique worker names.\n"
"Uses last 5 of SN or MAC address.", None))
#endif // QT_CONFIG(tooltip)
        self.checkAutomaticWorkerNames.setText(QCoreApplication.translate("Configurator", u"Set Worker", None))
#if QT_CONFIG(tooltip)
        self.actionIPRSavePreset.setToolTip(QCoreApplication.translate("Configurator", u"Save the current configuration as selected preset.", None))
#endif // QT_CONFIG(tooltip)
        self.actionIPRSavePreset.setText(QCoreApplication.translate("Configurator", u"Save Preset", None))
#if QT_CONFIG(tooltip)
        self.actionIPRClearPreset.setToolTip(QCoreApplication.translate("Configurator", u"Clear the current preset.", None))
#endif // QT_CONFIG(tooltip)
        self.actionIPRClearPreset.setText(QCoreApplication.translate("Configurator", u"Clear Preset", None))
        self.label_19.setText(QCoreApplication.translate("Configurator", u"Pool 1:", None))
        self.label_19.setProperty(u"StyleClass", QCoreApplication.translate("Configurator", u"setText", None))
        self.label_20.setText(QCoreApplication.translate("Configurator", u"User:", None))
        self.label_20.setProperty(u"StyleClass", QCoreApplication.translate("Configurator", u"setText", None))
        self.label_21.setText(QCoreApplication.translate("Configurator", u"Password:", None))
        self.label_21.setProperty(u"StyleClass", QCoreApplication.translate("Configurator", u"setText", None))
        self.label_24.setText(QCoreApplication.translate("Configurator", u"Pool 2:", None))
        self.label_24.setProperty(u"StyleClass", QCoreApplication.translate("Configurator", u"setText", None))
        self.label_26.setText(QCoreApplication.translate("Configurator", u"User:", None))
        self.label_26.setProperty(u"StyleClass", QCoreApplication.translate("Configurator", u"setText", None))
        self.label_27.setText(QCoreApplication.translate("Configurator", u"Password:", None))
        self.label_27.setProperty(u"StyleClass", QCoreApplication.translate("Configurator", u"setText", None))
        self.label_4.setText(QCoreApplication.translate("Configurator", u"Pool 3:", None))
        self.label_4.setProperty(u"StyleClass", QCoreApplication.translate("Configurator", u"setText", None))
        self.label_22.setText(QCoreApplication.translate("Configurator", u"User:", None))
        self.label_22.setProperty(u"StyleClass", QCoreApplication.translate("Configurator", u"setText", None))
        self.label_23.setText(QCoreApplication.translate("Configurator", u"Password:", None))
        self.label_23.setProperty(u"StyleClass", QCoreApplication.translate("Configurator", u"setText", None))
        self.tabConfigurator.setTabText(self.tabConfigurator.indexOf(self.poolConfigurator), QCoreApplication.translate("Configurator", u"Pool", None))
#if QT_CONFIG(tooltip)
        self.tabConfigurator.setTabToolTip(self.tabConfigurator.indexOf(self.poolConfigurator), QCoreApplication.translate("Configurator", u"Miner pool configuration", None))
#endif // QT_CONFIG(tooltip)
#if QT_CONFIG(tooltip)
        self.checkUseNonDefaultPasswd.setToolTip(QCoreApplication.translate("Configurator", u"Use non-default password for current password.", None))
#endif // QT_CONFIG(tooltip)
        self.checkUseNonDefaultPasswd.setText(QCoreApplication.translate("Configurator", u"Non-Default", None))
#if QT_CONFIG(tooltip)
        self.actionIPRStoreAsAlternative.setToolTip(QCoreApplication.translate("Configurator", u"Store new password as alternative for selected types.", None))
#endif // QT_CONFIG(tooltip)
        self.actionIPRStoreAsAlternative.setText(QCoreApplication.translate("Configurator", u"Store as alternative", None))
#if QT_CONFIG(tooltip)
        self.linePasswdNew.setToolTip(QCoreApplication.translate("Configurator", u"Supply new password.", None))
#endif // QT_CONFIG(tooltip)
        self.linePasswdNew.setPlaceholderText("")
#if QT_CONFIG(tooltip)
        self.linePasswdCurrent.setToolTip(QCoreApplication.translate("Configurator", u"Supply current non-default password. Defaults to default miner authentication", None))
#endif // QT_CONFIG(tooltip)
        self.linePasswdCurrent.setPlaceholderText(QCoreApplication.translate("Configurator", u"Miner Default", None))
        self.label_32.setText(QCoreApplication.translate("Configurator", u"New Password", None))
        self.label_32.setProperty(u"StyleClass", QCoreApplication.translate("Configurator", u"setText", None))
        self.label_31.setText(QCoreApplication.translate("Configurator", u"Current Password", None))
        self.label_31.setProperty(u"StyleClass", QCoreApplication.translate("Configurator", u"setText", None))
        self.label_33.setText(QCoreApplication.translate("Configurator", u"Confirm Password", None))
        self.label_33.setProperty(u"StyleClass", QCoreApplication.translate("Configurator", u"setText", None))
#if QT_CONFIG(tooltip)
        self.linePasswdConfirm.setToolTip(QCoreApplication.translate("Configurator", u"Confirm new password.", None))
#endif // QT_CONFIG(tooltip)
        self.linePasswdConfirm.setPlaceholderText("")
        self.tabConfigurator.setTabText(self.tabConfigurator.indexOf(self.passwdConfigurator), QCoreApplication.translate("Configurator", u"Password", None))
#if QT_CONFIG(tooltip)
        self.tabConfigurator.setTabToolTip(self.tabConfigurator.indexOf(self.passwdConfigurator), QCoreApplication.translate("Configurator", u"Miner password configuration", None))
#endif // QT_CONFIG(tooltip)
        self.groupUpdateFirmware.setTitle(QCoreApplication.translate("Configurator", u"Update", None))
        self.lineSelectedFirmwarePath.setPlaceholderText(QCoreApplication.translate("Configurator", u"Selected Firmware Path", None))
#if QT_CONFIG(tooltip)
        self.actionSelectLocalFirmware.setToolTip(QCoreApplication.translate("Configurator", u"Select firmware file from the filesystem", None))
#endif // QT_CONFIG(tooltip)
        self.actionSelectLocalFirmware.setText(QCoreApplication.translate("Configurator", u"Select Firmware", None))
#if QT_CONFIG(tooltip)
        self.checkEnforceFirmwareCompatibility.setToolTip(QCoreApplication.translate("Configurator", u"<html><head/><body><p>Check firmware image to ensure it's compatible with the selected miner(s), preventing update if not. <br/><br/>WARNING: flashing non-compatible firmware can brick or cause physical damage to the miner. Only disable if you know what you are doing!</p></body></html>", None))
#endif // QT_CONFIG(tooltip)
        self.checkEnforceFirmwareCompatibility.setText(QCoreApplication.translate("Configurator", u"Enforce Compatibility", None))
#if QT_CONFIG(tooltip)
        self.checkFirmwareUpgradeKeepSettings.setToolTip(QCoreApplication.translate("Configurator", u"If supported, current miner configuration is kept after update", None))
#endif // QT_CONFIG(tooltip)
        self.checkFirmwareUpgradeKeepSettings.setText(QCoreApplication.translate("Configurator", u"Keep Miner Configuration", None))
        self.groupRestoreFirmware.setTitle(QCoreApplication.translate("Configurator", u"Restoration", None))
#if QT_CONFIG(tooltip)
        self.actionResetFirmware.setToolTip(QCoreApplication.translate("Configurator", u"Reset miner back to factory settings", None))
#endif // QT_CONFIG(tooltip)
        self.actionResetFirmware.setText(QCoreApplication.translate("Configurator", u"Reset Firmware", None))
        self.label_34.setText(QCoreApplication.translate("Configurator", u"Reset/Restore to factory settings", None))
        self.label_34.setProperty(u"StyleClass", QCoreApplication.translate("Configurator", u"setText", None))
        self.label_35.setText(QCoreApplication.translate("Configurator", u"Rollback to stock firmware (Custom)", None))
        self.label_35.setProperty(u"StyleClass", QCoreApplication.translate("Configurator", u"setText", None))
#if QT_CONFIG(tooltip)
        self.actionRollbackFirmware.setToolTip(QCoreApplication.translate("Configurator", u"Rollback installed custom firmware to stock", None))
#endif // QT_CONFIG(tooltip)
        self.actionRollbackFirmware.setText(QCoreApplication.translate("Configurator", u"Rollback Firmware", None))
        self.tabConfigurator.setTabText(self.tabConfigurator.indexOf(self.firmwareConfigurator), QCoreApplication.translate("Configurator", u"Firmware", None))
#if QT_CONFIG(tooltip)
        self.btnConfiguratorCancel.setToolTip(QCoreApplication.translate("Configurator", u"Cancel configuration", None))
#endif // QT_CONFIG(tooltip)
        self.btnConfiguratorCancel.setText(QCoreApplication.translate("Configurator", u"Cancel", None))
#if QT_CONFIG(tooltip)
        self.btnConfiguratorApply.setToolTip(QCoreApplication.translate("Configurator", u"Apply current configuration", None))
#endif // QT_CONFIG(tooltip)
        self.btnConfiguratorApply.setText(QCoreApplication.translate("Configurator", u"Apply", None))
    # retranslateUi

