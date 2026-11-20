import unittest

from notification_status import status


class NotificationStatusTests(unittest.TestCase):
    def test_opening_acknowledges_without_removing_notification_history(self):
        seen, new = status(2, False, False, False, 0)
        self.assertEqual(new['class'], 'unread')
        seen, opened = status(2, False, True, False, seen)
        self.assertEqual(opened['class'], 'quiet')
        self.assertEqual(opened['text'], '2')
        seen, closed = status(2, False, False, False, seen)
        self.assertEqual(closed['class'], 'quiet')
        _, increased = status(3, False, False, False, seen)
        self.assertEqual(increased['class'], 'unread')

    def test_notifications_arriving_while_panel_open_are_already_seen(self):
        seen, opened = status(5, True, True, True, 0)
        self.assertEqual((seen, opened['alt']), (5, 'dnd-inhibited-none'))
        seen, dismissed = status(0, True, False, False, seen)
        self.assertEqual((seen, dismissed['alt']), (0, 'dnd-none'))
        _, new = status(1, True, False, False, seen)
        self.assertEqual(new['alt'], 'dnd-notification')
