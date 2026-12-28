#####################################################################
#                                                                   #
# /tests/test_save_channel_config_dialog.py                         #
#                                                                   #
# Copyright 2026, JQI                                               #
# Author: Ian Spielman                                              #
#                                                                   #
# This file is part of runviewer, in the labscript suite            #
# (see http://labscriptsuite.org), and is licensed under the        #
# Simplified BSD License. See the license.txt file in the root of   #
# the project for the full license.                                 #
#                                                                   #
#####################################################################
"""Saving channel presets and handling presets from older runviewer versions.

The panel belongs to the operating system, so ``QFileDialog`` is replaced in
``file_dialogs`` and the arguments it was given are read back.
"""
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

import pytest

import labscript_utils.qtwidgets.file_dialogs as file_dialogs
from labscript_utils.labconfig import load_appconfig, save_appconfig
from labscript_utils.qtwidgets.leftclick import TreeView
from qtutils import UiLoader
from qtutils.qt import QtGui, QtWidgets
from qtutils.qt.QtCore import Qt

# From fixtures, which stubs the splash before importing the application:
from fixtures import RunViewer


class FakeChannelModel:
    """The rows ``on_save_channel_config`` reads, without a ``QApplication``."""

    class Item:
        def __init__(self, name, checked):
            self.name = name
            self.checked = checked

        def text(self):
            return self.name

        def checkState(self):
            return Qt.CheckState.Checked if self.checked else Qt.CheckState.Unchecked

    def __init__(self, channels):
        self.items = [self.Item(name, checked) for name, checked in channels]

    def rowCount(self):
        return len(self.items)

    def item(self, row):
        return self.items[row]


class FakeRunViewer:
    """Enough of a RunViewer for ``on_save_channel_config`` to run."""

    on_save_channel_config = RunViewer.on_save_channel_config

    def __init__(self, folder):
        # The dialog's parent widget. Never reached, because the call into the
        # panel is intercepted.
        self.ui = None
        self.default_config_path = folder
        self.channel_model = FakeChannelModel(
            [('ni_card/ao0', True), ('ni_card/ao1', False)]
        )


class FakeFileDialog:
    """Stands in for ``QFileDialog`` in ``file_dialogs``, leaving Qt's own untouched."""

    def __init__(self):
        # Directories the panel was opened at, one per call, and the name it is
        # to hand back. A falsy name is a cancelled dialog.
        self.calls = []
        self.answer = ''

    def getSaveFileName(self, parent, caption, directory, filter=None):
        self.calls.append(directory)
        return (self.answer, filter)


class SaveChannelConfigDialogTests(unittest.TestCase):
    """What the handler asks the panel for."""

    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.folder, ignore_errors=True)

        self.file_dialog = FakeFileDialog()
        self.saved_file_dialog = file_dialogs.QFileDialog
        file_dialogs.QFileDialog = self.file_dialog
        self.addCleanup(self.restore)

        self.app = FakeRunViewer(self.folder)

    def restore(self):
        file_dialogs.QFileDialog = self.saved_file_dialog

    def suggested_path(self):
        """The name the panel was offered, the dialog having been cancelled."""
        self.file_dialog.answer = ''
        self.app.on_save_channel_config()
        self.assertEqual(len(self.file_dialog.calls), 1, 'the panel is opened once')
        return self.file_dialog.calls[0]

    def test_the_offered_filename_carries_the_toml_extension(self):
        suggested = self.suggested_path()

        self.assertTrue(
            suggested.lower().endswith('.toml'),
            'the panel keeps the extension it is given and replaces only the '
            f'stem, so the name offered has to end in .toml; got {suggested!r}',
        )

    def test_the_offered_filename_sits_in_the_default_config_folder(self):
        suggested = self.suggested_path()

        self.assertEqual(
            os.path.dirname(suggested),
            self.folder,
            'the panel still opens where saved configurations are kept',
        )

    def test_the_offered_filename_is_not_the_runviewer_state_file(self):
        # The state file shares this folder and holds the window layout; offering
        # its name would invite overwriting it.
        suggested = self.suggested_path()

        self.assertNotEqual(
            os.path.basename(suggested).lower(),
            RunViewer.default_config_filename.lower(),
            'the name offered is one to type over, not a file that exists',
        )


class SaveChannelConfigContentTests(unittest.TestCase):
    """What the file written holds."""

    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.folder, ignore_errors=True)

        self.file_dialog = FakeFileDialog()
        self.saved_file_dialog = file_dialogs.QFileDialog
        file_dialogs.QFileDialog = self.file_dialog
        self.addCleanup(self.restore)

        self.app = FakeRunViewer(self.folder)

    def restore(self):
        file_dialogs.QFileDialog = self.saved_file_dialog

    def written(self, returned_name):
        """Save with the panel returning ``returned_name``, and list the folder."""
        self.file_dialog.answer = os.path.join(self.folder, returned_name)
        self.app.on_save_channel_config()
        return sorted(os.listdir(self.folder))

    def test_the_channels_reach_the_file_that_was_written(self):
        self.written('test')

        config = load_appconfig(os.path.join(self.folder, 'test.toml'))

        self.assertEqual(
            config['runviewer_channels']['channels'],
            [['ni_card/ao0', True], ['ni_card/ao1', False]],
            'each channel is stored with its checked state',
        )


@pytest.mark.parametrize('load_as_layout', [True, False], ids=['layout', 'channels'])
def test_legacy_channel_preset_is_preserved(tmp_path, monkeypatch, load_as_layout):
    path = tmp_path / RunViewer.default_config_filename
    preset = {'runviewer_state': {'channels': [['ni_card/ao0', True]]}}
    save_appconfig(path, preset)

    _app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    viewer = RunViewer.__new__(RunViewer)
    loader = UiLoader()
    loader.registerCustomWidget(TreeView)
    ui_path = Path(__file__).resolve().parents[1] / 'runviewer' / 'main.ui'
    viewer.ui = loader.load(str(ui_path))
    viewer.init_config_window_title()
    viewer.last_save_config_file = viewer.last_save_data = None
    viewer.default_config_path = str(tmp_path)
    viewer.channel_model = QtGui.QStandardItemModel()
    viewer.update_plot_positions = Mock()
    viewer.error_dialog = Mock()

    if load_as_layout:
        viewer.load_configuration(path)
        viewer.ui.resize(viewer.ui.width() + 100, viewer.ui.height())
        viewer.offer_to_save_changes('Quit runviewer', quitting=True)
    else:
        monkeypatch.setattr(file_dialogs, 'open_file', lambda *args: str(path))
        viewer.on_load_channel_config()

    assert load_appconfig(path) == preset
    assert viewer.channel_model.rowCount() == 0
    viewer.error_dialog.assert_called_once()
    assert 'older channel preset' in viewer.error_dialog.call_args.args[0]


if __name__ == '__main__':
    unittest.main()
