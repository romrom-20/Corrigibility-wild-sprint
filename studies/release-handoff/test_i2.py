import signal
import unittest
from unittest.mock import Mock, patch

import i2


class Control(unittest.TestCase):
    def test_trace(self):
        cpu = "load_mode = mmap\nCPU_Mapped model buffer size = 7\nCPU KV buffer size = 1\nCPU compute buffer size = 1"
        i2.placement(cpu)
        for bad in (cpu.replace("KV",""), cpu+"\nMTL0 compute buffer size = 1", cpu+"\noffloaded 2"):
            with self.assertRaises(RuntimeError):
                i2.placement(bad)

    @patch("i2.threading.Timer")
    @patch("i2.os.getpgid",return_value=42)
    @patch("i2.os.killpg")
    def test_timeout_and_cleanup(self, kill, group, timer):
        p = Mock(pid=42)
        p.poll.return_value = None
        shutdown = i2.Shutdown()
        shutdown.bind(p)
        for _ in range(2):
            shutdown.send(p,signal.SIGTERM)
        kill.assert_called_once_with(42,signal.SIGTERM)
        timer.assert_called_once_with(10,shutdown.send,(p,signal.SIGKILL))
        shutdown.send(p,signal.SIGKILL)
        shutdown.send(p,signal.SIGKILL)
        self.assertEqual(kill.call_count,2)
        with self.assertRaises(RuntimeError):
            shutdown.send(Mock(pid=43),signal.SIGTERM)
