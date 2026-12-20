"""Offline tests. Run:  python -m unittest discover -s tests
The only network use is one ping to 127.0.0.1 (this PC itself) on Windows."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import pingcheck as p  # noqa: E402


def stats(*rtts):
    s = p.Stats()
    for r in rtts:
        s.add(r)
    return s


GOOD = [10] * 20
GOOD_NET = [25, 26, 24, 25] * 5


class StatsTests(unittest.TestCase):
    def test_numbers(self):
        s = stats(10, None, 20, 30, None)
        self.assertEqual((s.sent, s.received), (5, 3))
        self.assertAlmostEqual(s.loss, 40.0)
        self.assertEqual((s.low, s.high), (10, 30))
        self.assertAlmostEqual(s.avg, 20.0)
        self.assertAlmostEqual(s.jitter, 10.0)

    def test_long_run_keeps_no_list(self):
        s = p.Stats()
        for i in range(100000):
            s.add(None if i % 50 == 0 else 20 + i % 3)
        self.assertEqual(s.sent, 100000)
        self.assertAlmostEqual(s.loss, 2.0)
        self.assertFalse(any(isinstance(v, list) for v in vars(s).values()))

    def test_empty_and_single(self):
        self.assertEqual(stats().loss, 0.0)
        self.assertIsNone(stats().avg)
        self.assertIsNone(stats(5).jitter)
        self.assertIsNone(stats(None, None).avg)

    def test_best_picks_healthier_server(self):
        a, b = stats(30, None, 30), stats(40, 40, 40)
        self.assertIs(p.best(a, b), b)
        self.assertIs(p.best(None, stats(), a), a)
        self.assertIsNone(p.best(None, stats()))


class VerdictTests(unittest.TestCase):
    def level(self, router, net, game=None):
        return p.verdict(router, net, game)[0]

    def test_waits_for_enough_pings(self):
        self.assertEqual(self.level(stats(*GOOD), stats(20, 20)), "wait")

    def test_all_good(self):
        self.assertEqual(self.level(stats(*GOOD), stats(*GOOD_NET)), "good")

    def test_home_problem_needs_bad_internet_pings_too(self):
        router = stats(*([3] * 17 + [None] * 3))           # 15% lost already at the router
        net_bad = stats(*([25] * 16 + [None] * 4))
        level, text = p.verdict(router, net_bad)
        self.assertEqual(level, "bad")
        self.assertIn("inside your home", text)
        jumpy = stats(*([2, 60] * 10))
        self.assertIn("inside your home", p.verdict(jumpy, stats(*([20, 70] * 10)))[1])

    def test_slow_router_with_fine_internet_is_not_blamed(self):
        """Many routers answer pings to themselves slowly; the internet pings cross the same
        Wi-Fi, so if those are fine, the home network is fine."""
        router = stats(*([3] * 17 + [None] * 3))
        level, text = p.verdict(router, stats(*GOOD_NET))
        self.assertEqual(level, "good")
        self.assertIn("not a problem", text)
        self.assertNotIn("inside your home", text)

    def test_internet_problem(self):
        net = stats(*([25] * 16 + [None] * 4))
        level, text = p.verdict(stats(*GOOD), net)
        self.assertEqual(level, "bad")
        self.assertIn("internet line or provider", text)

    def test_router_that_ignores_ping_is_not_blamed(self):
        level, text = p.verdict(stats(*([None] * 20)), stats(*GOOD_NET))
        self.assertEqual(level, "good")
        self.assertIn("does not answer pings", text)

    def test_nothing_answers(self):
        self.assertIn("not connected", p.verdict(None, stats(*([None] * 12)))[1])

    def test_router_ok_internet_dead(self):
        self.assertIn("nothing on the internet", p.verdict(stats(*GOOD), stats(*([None] * 12)))[1])

    def test_game_server(self):
        far = stats(*([150] * 12))
        self.assertIn("far away", p.verdict(stats(*GOOD), stats(*GOOD_NET), far)[1])
        lossy = stats(*([40] * 10 + [None] * 2))
        self.assertIn("game server itself", p.verdict(stats(*GOOD), stats(*GOOD_NET), lossy)[1])
        silent = stats(*([None] * 12))
        self.assertIn("block ping", p.verdict(stats(*GOOD), stats(*GOOD_NET), silent)[1])

    def test_high_ping_everywhere(self):
        self.assertEqual(self.level(stats(*GOOD), stats(*([140] * 12))), "warn")

    def test_report_text(self):
        text = p.report([("Google", stats(20, 22, None))], ("good", "All good"))
        self.assertIn("Google: 21 ms avg, 20 ms-22 ms", text)
        self.assertIn("loss 33%", text)


class Hosts(unittest.TestCase):
    def test_clean_host(self):
        self.assertEqual(p.clean_host(" 1.2.3.4 "), "1.2.3.4")
        self.assertEqual(p.clean_host("1.2.3.4:27015"), "1.2.3.4")
        self.assertEqual(p.clean_host("eu.example.com"), "eu.example.com")
        for bad in ("", "a b", "http://x.com/path", "x..com", "1.2.3.4;del"):
            self.assertIsNone(p.clean_host(bad))

    def test_ip_conversion_round_trip(self):
        for ip in ("1.1.1.1", "192.168.1.1", "10.0.0.254"):
            self.assertEqual(p.from_ipaddr(p.to_ipaddr(ip)), ip)
        self.assertEqual(p.to_ipaddr("1.2.3.4").to_bytes(4, "little"), bytes([1, 2, 3, 4]))


@unittest.skipUnless(sys.platform == "win32", "Windows only")
class WindowsPing(unittest.TestCase):
    def test_ping_this_pc(self):
        pinger = p.Pinger()
        try:
            self.assertIsNotNone(pinger.ping("127.0.0.1"))
        finally:
            pinger.close()

    def test_router_lookup_does_not_crash(self):
        gw = p.router_ip()
        self.assertTrue(gw is None or p.clean_host(gw) == gw)


if __name__ == "__main__":
    unittest.main()
