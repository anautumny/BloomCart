"""Bounded display caching must save queries without sharing mutable results."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
import unittest
from bloomcart.backend.read_cache import ReadCache


class ReadCacheTests(unittest.TestCase):
    def test_simultaneous_clients_share_one_loader_but_get_independent_values(self):
        cache = ReadCache()
        gate = Barrier(6)
        calls = []
        def load():
            calls.append(1)
            return [{"name": "Rose"}]
        def fetch(_):
            gate.wait()
            return cache.remember(("catalog",), load)
        with ThreadPoolExecutor(max_workers=6) as pool:
            values = list(pool.map(fetch, range(6)))
        self.assertEqual(len(calls), 1)
        values[0][0]["name"] = "Changed locally"
        self.assertEqual(cache.get(("catalog",))[0]["name"], "Rose")
        self.assertEqual(values[1][0]["name"], "Rose")

    def test_expiry_capacity_and_owner_invalidation_are_bounded(self):
        now = [0]
        cache = ReadCache(ttl=60, maximum=2, clock=lambda: now[0])
        cache.put(("history", "alice", 1), [1])
        cache.put(("history", "bob", 1), [2])
        cache.invalidate(("history", "alice"))
        self.assertIsNone(cache.get(("history", "alice", 1)))
        self.assertEqual(cache.get(("history", "bob", 1)), [2])
        cache.put(("catalog",), [3])
        cache.put(("admin_orders",), [4])
        self.assertIsNone(cache.get(("history", "bob", 1)))
        now[0] = 60
        self.assertIsNone(cache.get(("catalog",)))

    def test_disabled_cache_always_loads(self):
        cache = ReadCache(ttl=0)
        calls = []
        for _ in range(2):
            cache.remember(("catalog",), lambda: calls.append(1) or [])
        self.assertEqual(len(calls), 2)
