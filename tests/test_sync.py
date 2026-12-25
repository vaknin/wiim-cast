import importlib.machinery
import importlib.util
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

loader = importlib.machinery.SourceFileLoader("cast", str(Path(__file__).resolve().parents[1] / "bin/wiim-cast"))
cast = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(cast)


class SyncTest(unittest.TestCase):
    def setUp(self):
        self.feed = cast.Feed()
        self.feed.conn = 1
        self.feed.sent = self.feed.got = 480000
        self.feed.lead = 0
        self.clock = Mock()
        self.clock.monotonic.return_value = 10
        mocks = patch.multiple(cast, FEED=self.feed, time=self.clock, amp=Mock(),
                               run=Mock(return_value='[{"name":"wiim","index":1}]'),
                               get_delay=lambda: 700, amp_status=Mock())
        mocks.start()
        self.addCleanup(mocks.stop)
        self.servo = cast.Servo(Mock())
        self.servo.conn = 1
        self.servo.started = True
        self.servo.reported = 700

    def measure(self, delay):
        cast.amp_status.return_value = dict(status="play", curpos=10000 + cast.CURPOS_LAG - delay)
        for _ in range(5):
            self.servo.poll()

    def test_normal_pause(self):
        self.servo.pause()
        self.feed.sent += 100 * 48
        self.assertTrue(self.feed.keeping_tail())
        self.servo.resume()
        self.clock.sleep.assert_called_once_with(0.11)

    def test_continuing_audio(self):
        self.servo.pause()
        self.feed.sent += 160 * 48
        self.assertFalse(self.feed.keeping_tail())
        self.servo.resume()
        self.clock.sleep.assert_called_once_with(0)

    def test_short_pause_between_polls(self):
        self.measure(700)
        self.servo.pause()
        self.servo.resume()
        self.clock.monotonic.return_value = 11
        self.feed.lead = -1000
        self.measure(610)
        self.assertEqual(self.servo.base, 0)
        self.assertEqual(self.feed.stretch, -90 * 48)

    def test_slow_resume(self):
        for delay in (1094, 1125, 1200):
            with self.subTest(delay=delay):
                self.servo.pause()
                self.feed.sent += 100 * 48

                def slow_command(*args, **kwargs):
                    self.feed.sent += (delay - 700 + 110) * 48

                cast.amp.side_effect = slow_command
                self.servo.resume()
                cast.amp.side_effect = None
                self.clock.monotonic.return_value += 1
                self.feed.got = self.feed.sent
                self.feed.lead = 10000 - self.clock.monotonic() * 1000
                self.measure(delay)
                self.assertEqual(self.servo.base, 0)
                self.assertEqual(self.feed.adjust, 0)
                self.assertEqual(self.feed.stretch, (delay - 700) * 48)
                # Finish this independent recovery before the next incident.
                self.feed.stretch = 0

    def test_position_error_without_queued_audio(self):
        self.measure(1400)
        self.assertEqual(self.servo.base, 700)
        self.assertEqual(self.feed.adjust, 0)
        self.assertEqual(self.feed.stretch, 0)

    def test_stall_backlog_is_cut(self):
        self.measure(700)
        self.feed.reading(1000)
        self.feed.reading(1021)
        self.assertEqual(self.feed.stalls, 0)
        self.feed.reading(9700)
        self.assertEqual(self.feed.stalls, 1)
        self.assertIsNone(self.feed.lead)
        self.feed.read_at = 10000
        self.servo.poll()
        self.assertFalse(self.servo.started)
        self.clock.monotonic.return_value = 20
        self.feed.read_at = 20000
        self.feed.lead = -10000
        self.measure(4776)
        self.assertEqual(self.servo.base, 0)
        self.assertEqual(self.feed.adjust, 4076 * 48)
        self.assertEqual(self.servo.reported, 700)

    def test_nothing_is_measured_during_a_stall(self):
        self.measure(700)
        self.feed.read_at = 10000 - cast.STALL - 1
        self.measure(1060)
        self.assertEqual(self.servo.base, 0)
        self.assertEqual(self.feed.stretch, 0)

    def test_stall_without_added_delay(self):
        self.measure(700)
        self.feed.reading(1000)
        self.feed.reading(1300)
        self.feed.read_at = 10000
        self.servo.poll()
        self.clock.monotonic.return_value = 20
        self.feed.read_at = 20000
        self.feed.lead = -10000
        self.measure(740)
        self.assertTrue(self.servo.started)
        self.assertEqual(self.feed.adjust, 0)
        self.assertEqual(self.feed.stretch, 40 * 48)

    def test_initial_cut(self):
        self.servo.started = False
        self.servo.reported = 2400
        self.measure(2614)
        self.assertEqual(self.feed.adjust, 1914 * 48)
        self.assertEqual(self.servo.reported, 700)

    def test_pause_during_recovery(self):
        self.feed.stretch = 400 * 48
        self.servo.pause()
        self.servo.resume()
        self.clock.monotonic.return_value = 11
        self.feed.lead = -1000
        self.measure(1100)
        self.assertEqual(self.servo.base, 0)
        self.assertEqual(self.feed.stretch, 400 * 48)

    def test_back_to_back_resumes_before_measurement(self):
        for _ in range(2):
            self.servo.pause()
            self.feed.sent += 410 * 48
            self.servo.resume()
        self.clock.monotonic.return_value = 11
        self.feed.got = self.feed.sent
        self.feed.lead = -1000
        self.measure(1100)
        self.assertEqual(self.servo.base, 0)
        self.assertEqual(self.feed.stretch, 400 * 48)

    def test_new_setting_does_not_hide_drift(self):
        cast.get_delay = lambda: 1200
        self.measure(740)
        self.assertEqual(self.servo.base, 0)
        self.assertEqual(self.feed.stretch, 40 * 48)

    def test_start_near_target_finishes_startup(self):
        cast.get_delay = lambda: 2300
        self.servo.started = False
        self.servo.reported = 2400
        self.measure(2350)
        self.assertTrue(self.servo.started)
        self.assertEqual(self.servo.reported, 2300)
        self.assertEqual(self.feed.adjust, 0)
        self.assertEqual(self.feed.stretch, 50 * 48)

    def test_resampler_converges_and_stops(self):
        self.measure(730)
        line = cast.Line()
        sent = 0
        for _ in range(200):
            line.push(bytes(1024 * 4))
            sent += len(line.pull()) // 4
        self.assertEqual(self.feed.stretch, 0)
        held = cast.FADE + cast.SINC_HALF
        self.assertEqual(200 * 1024 - held - sent, 30 * 48)

    def test_repeated_recovery_with_remaining_audio(self):
        self.feed.stretch = 350 * 48
        self.servo.pause()
        self.feed.sent += 610 * 48
        self.servo.resume()
        self.clock.monotonic.return_value = 11
        self.feed.got = self.feed.sent
        self.feed.lead = -1000
        self.measure(1450)
        self.assertEqual(self.servo.base, 0)
        self.assertEqual(self.feed.stretch, 750 * 48)
        self.assertEqual(self.feed.adjust, 0)
