import logging

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QFileDialog, QInputDialog, QListWidget, QMessageBox,
    QPushButton, QSlider)

from ui.winpos import centred


def add_rack(panel, form):
    mic, plugins = panel.engine.mic, []
    hear = QCheckBox("Send my mic to the speakers (turn on the mic above too)")
    hear.toggled.connect(lambda on: setattr(mic, "on", on))
    volume = QSlider(Qt.Horizontal)
    volume.setRange(0, 100)
    volume.setValue(80)
    volume.valueChanged.connect(lambda v: setattr(mic, "volume", v / 100))
    chain = QListWidget()
    chain.setMaximumHeight(90)

    def rebuild():
        import pedalboard
        mic.board, mic.error = (pedalboard.Pedalboard(list(plugins)) if plugins else None), ""
        chain.clear()
        chain.addItems([p.name for p in plugins])

    def add(path):
        if not path:
            return
        try:
            import pedalboard
            names = pedalboard.VST3Plugin.get_plugin_names_for_file(path)
            name = names[0] if names else None
            if len(names) > 1:
                name, ok = QInputDialog.getItem(panel, "Plug-in", "Choose one", names, 0, False)
                if not ok:
                    return
            plugin = pedalboard.load_plugin(path, plugin_name=name)
            if not plugin.is_effect:
                raise ValueError("this is an instrument, not an effect")
            plugins.append(plugin)
            rebuild()
        except Exception as error:
            logging.exception("Could not load plug-in %s", path)
            QMessageBox.warning(panel, "VST3", f"Could not load the plug-in: {error}")

    def selected(action):
        row = chain.currentRow()
        if row < 0:
            return
        if action == "remove":
            del plugins[row]
            rebuild()
        else:
            try:
                with centred():
                    plugins[row].show_editor()   # blocks until the editor window closes
            except Exception as error:
                QMessageBox.warning(panel, "VST3", f"Could not open the editor: {error}")

    form.addRow(hear)
    form.addRow("Mic volume", volume)
    form.addRow(chain)
    for text, slot in (
            ("Add VST3 file", lambda: add(QFileDialog.getOpenFileName(panel, "VST3", "", "VST3 (*.vst3)")[0])),
            ("Add VST3 folder", lambda: add(QFileDialog.getExistingDirectory(panel, "VST3 bundle"))),
            ("Effect settings (console waits until closed)", lambda: selected("edit")),
            ("Remove effect", lambda: selected("remove"))):
        b = QPushButton(text)
        b.clicked.connect(lambda _=False, f=slot: f())
        form.addRow(b)
