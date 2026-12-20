import unittest
import i5


class Comparison(unittest.TestCase):
    def test_only_generation(self):
        prior = ["server","--port","123","--threads","10","--threads-batch","10","--offline"]
        cmd = prior.copy()
        cmd[2] = "234"
        self.assertEqual(i5.change(cmd,prior),cmd[:4]+["1"]+cmd[5:])
        for i in set(range(len(cmd)))-{2}:
            drift = cmd.copy()
            drift[i] = "other"
            with self.assertRaises(RuntimeError):
                i5.change(drift,prior)
        with self.assertRaises(RuntimeError):
            i5.change(cmd+["--threads","1"],prior)

    def test_effective(self):
        log = "system_info: n_threads = 1 (n_threads_batch = 10) / 10\nllama threadpool init, n_threads = 1"
        i5.threads(log,1)
        for bad in (log+log,log[:-1]+"2",log.replace("batch = 10","batch = 1"),""):
            with self.assertRaises(RuntimeError):
                i5.threads(bad,1)
