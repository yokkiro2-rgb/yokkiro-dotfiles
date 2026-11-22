"""Verify the telemetry lifecycle on an isolated Broadway display."""
import os
import unittest
from unittest.mock import patch

import system_popup as panel


@unittest.skipUnless(os.environ.get('GDK_BACKEND') == 'broadway',
                     'GUI checks use an isolated GTK Broadway display')
class SystemPopupTests(unittest.TestCase):
    def test_sampling_is_bounded_by_the_visible_lifetime(self):
        with patch.object(panel, 'read_cpu', side_effect=((100, 20), (200, 90), (400, 250))) as cpu, \
                patch.object(panel, 'read_memory', return_value='2/8 GiB') as ram, \
                patch.object(panel, 'read_disk', return_value='100 GiB') as disk, \
                patch.object(panel, 'read_uptime', return_value='1 day') as uptime, \
                patch.object(panel.GLib, 'timeout_add', return_value=10) as first_timer, \
                patch.object(panel.GLib, 'timeout_add_seconds', return_value=20) as interval, \
                patch.object(panel.GLib, 'source_remove') as remove:
            widget = panel.SystemPanel(lambda: None)
            for read in (cpu, ram, disk, uptime):
                read.assert_not_called()
            widget.emit('map')
            first_timer.assert_called_once_with(350, widget.finish_first_cpu)
            interval.assert_called_once_with(20, widget.update)
            self.assertFalse(widget.finish_first_cpu())
            self.assertEqual(widget.values['cpu'].get_text(), '30%')
            for read in (ram, disk, uptime):
                read.assert_called_once()
            self.assertTrue(widget.update())
            self.assertEqual(widget.values['cpu'].get_text(), '20%')
            widget.emit('unmap')
            remove.assert_called_once_with(20)
            self.assertEqual((widget.first_cpu, widget.refresh_source), (0, 0))
            self.assertIsNone(widget.previous_cpu)
