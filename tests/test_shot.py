#####################################################################
#                                                                   #
# /tests/test_shot.py                                               #
#                                                                   #
# Copyright 2026, JQI                                               #
# Author: Ian Spielman                                              #
#                                                                   #
# This file is part of the program runviewer, in the labscript suite #
# (see http://labscriptsuite.org), and is licensed under the        #
# Simplified BSD License. See the license.txt file in the root of   #
# the project for the full license.                                 #
#                                                                   #
#####################################################################
"""Channel names supplied by runviewer parsers."""
from unittest.mock import patch

import labscript_utils.h5_lock, h5py
import numpy as np
from labscript_utils import device_registry

from fixtures import Shot


def test_parser_can_supply_a_channel_name_from_a_fixed_width_column(tmp_path):
    path = str(tmp_path / 'shot.h5')
    with h5py.File(path, 'w') as file:
        table = file.create_dataset('connection table', data=np.array(
            [('board', 'Board', 'None', 'None'), ('gate', 'DigitalOut', 'board', 'port0')],
            dtype=[(key, 'S32') for key in ('name', 'class', 'parent', 'parent port')],
        ))
        table.attrs['master_pseudoclock'] = 'board'
        file.create_group('devices/board').attrs['stop_time'] = 1.

    class Parser:
        def __init__(self, path, device):
            with h5py.File(path, 'r') as file:
                self.name = file['connection table'][1]['name']

        def get_traces(self, add_trace, clock):
            add_trace(self.name, (np.array([0.]), np.array([1])), 'board', 'port0')
            return {}

    with patch.object(device_registry, 'get_runviewer_parser', return_value=Parser):
        shot = Shot(path)
        assert list(shot.channels) == ['gate']
        assert shot.traces['gate'][1].tolist() == [1]
