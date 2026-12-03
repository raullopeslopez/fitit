import unittest
from datetime import UTC, date, datetime

from demo_diary import DemoDiary


class DiaryTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.diary = DemoDiary("issuer", ["alpha", "beta"], date(2026, 10, 25))
        await self.diary.seed()
        self.addAsyncCleanup(self.diary.engine.dispose)

    async def test_madrid_cutoff_after_dst_change(self):
        before = datetime(2026, 10, 25, 2, 59, tzinfo=UTC)
        after = datetime(2026, 10, 25, 3, 0, tzinfo=UTC)
        empty = await self.diary.calories("issuer", "alpha", before)
        self.assertEqual((empty.food_date, empty.status, empty.consumed_kcal),
                         (date(2026, 10, 24), "empty", None))
        complete = await self.diary.calories("issuer", "alpha", after)
        incomplete = await self.diary.calories("issuer", "beta", after)
        self.assertEqual((complete.food_date, complete.status, complete.consumed_kcal),
                         (date(2026, 10, 25), "complete", 820.5))
        self.assertEqual((incomplete.status, incomplete.consumed_kcal), ("incomplete", None))

    async def test_identity_requires_matching_issuer_and_subject(self):
        for identity in [("other", "alpha"), ("issuer", "unknown")]:
            with self.assertRaises(ValueError):
                await self.diary.calories(*identity, datetime.now(UTC))
