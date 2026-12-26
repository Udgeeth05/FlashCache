import unittest

from cache.multi_level_cache import MultiLevelCache


class FakeCache:

    def __init__(self):
        self.data = {}

    def get(self, key):
        return self.data.get(key)

    def put(self, key, value, ttl=300):
        self.data[key] = value

    def delete(self, key):
        self.data.pop(key, None)

    def size(self):
        return len(self.data)

    def memory_bytes(self):
        return 0


class TestMultiLevelCache(unittest.TestCase):

    def setUp(self):
        self.l1 = FakeCache()
        self.l2 = FakeCache()

        self.cache = MultiLevelCache(
            self.l1,
            self.l2,
            l1_ttl=5
        )

    def test_write_through(self):
        self.cache.put("user:1", {"name": "Alex"})

        self.assertIsNotNone(self.l1.get("user:1"))
        self.assertIsNotNone(self.l2.get("user:1"))

    def test_l1_hit(self):
        self.cache.put("user:1", "Alex")

        self.cache.get("user:1")

        self.assertEqual(
            self.cache.get_stats()["l1_hits"],
            1
        )

    def test_l2_promotion(self):
        self.l2.put("user:2", "Sam")

        self.assertEqual(
            self.cache.get("user:2"),
            "Sam"
        )

        self.assertEqual(
            self.l1.get("user:2"),
            "Sam"
        )

        self.assertEqual(
            self.cache.get_stats()["l2_hits"],
            1
        )

    def test_cache_miss(self):
        self.assertIsNone(
            self.cache.get("missing")
        )

        self.assertEqual(
            self.cache.get_stats()["misses"],
            1
        )

    def test_invalidation(self):
        self.cache.put("user:3", "John")
        self.cache.delete("user:3")

        self.assertIsNone(self.l1.get("user:3"))
        self.assertIsNone(self.l2.get("user:3"))

    def test_invalid_ttl(self):
        with self.assertRaises(ValueError):
            self.cache.put("user:4", "Test", ttl=0)


if __name__ == "__main__":
    unittest.main()
    