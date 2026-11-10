from concurrent.futures import ThreadPoolExecutor
from threading import Event
from unittest import TestCase
from unittest.mock import Mock, patch

from django.test import TestCase as DjangoTestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.db import connections

from .read_cache import BatchReadCache, ReadUnavailable
from . import services
from . import tests as legacy_tests


class BatchReadCacheTests(TestCase):
    def setUp(self):
        self.now = 0
        self.cache = BatchReadCache(clock=lambda: self.now)

    def test_list_detail_overlap_and_expiry(self):
        loader = Mock(side_effect=lambda keys: {key: key.upper() for key in keys})
        self.assertEqual(self.cache.read(['a', 'b', 'a'], loader), {'a': 'A', 'b': 'B'})
        self.now = 4.99
        self.cache.read(['a'], loader)
        loader.assert_called_once_with(['a', 'b'])
        self.cache.read(['b', 'c'], loader)
        loader.assert_called_with(['c'])
        self.now = 5
        self.cache.read(['a', 'c'], loader)
        loader.assert_called_with(['a'])

    def test_slow_concurrent_reads_share_one_query(self):
        entered, release = Event(), Event()
        def load(keys):
            entered.set()
            if not release.wait(3):
                raise TimeoutError('test read was not released')
            return {key: 123 for key in keys}
        loader = Mock(side_effect=load)
        with ThreadPoolExecutor(max_workers=2) as pool:
            first = pool.submit(self.cache.read, ['a'], loader)
            try:
                self.assertTrue(entered.wait(3))
                second = pool.submit(self.cache.read, ['a'], loader)
            finally:
                release.set()
            self.assertEqual(first.result(3), {'a': 123})
            self.assertEqual(second.result(3), {'a': 123})
        loader.assert_called_once()

    def test_failures_are_not_retried_repeatedly_or_served_as_old_data(self):
        loader = Mock(side_effect=RuntimeError('offline'))
        for _ in range(3):
            with self.assertRaises(ReadUnavailable):
                self.cache.read(['a'], loader)
        loader.assert_called_once()
        self.now = 5
        loader.side_effect = lambda keys: {key: 'recovered' for key in keys}
        self.assertEqual(self.cache.read(['a'], loader), {'a': 'recovered'})
        self.assertEqual(loader.call_count, 2)

    def test_empty_selection_does_not_load(self):
        loader = Mock()
        self.assertEqual(self.cache.read([], loader), {})
        loader.assert_not_called()


@override_settings(GAME_READ_CACHE_SECONDS=5)
class CachedProgressTests(DjangoTestCase):
    databases={'default','game'}
    setUpTestData=classmethod(legacy_tests.RewardDashboardTests.setUpTestData.__func__)
    qualify=legacy_tests.RewardDashboardTests.qualify

    def setUp(self):
        self.client.force_login(self.staff)
        self.now = 0
        self.cache = BatchReadCache(clock=lambda: self.now)
        self.patcher = patch.object(services, 'game_reads', self.cache)
        self.patcher.start()
        self.addCleanup(self.patcher.stop)

    def test_list_detail_filter_and_csv_share_game_facts(self):
        services.query({})
        with CaptureQueriesContext(connections['game']) as queries:
            services.detail(self.player.pk)
            services.query({'q': '김테스트'})
            services.query({'status': 'unclaimed'})
        self.assertEqual(len(queries), 0)

    def test_new_game_progress_is_read_after_five_seconds(self):
        self.assertFalse(services.detail(self.player.pk)['main_completed'])
        self.qualify()
        self.now = 4.99
        self.assertFalse(services.detail(self.player.pk)['main_completed'])
        self.now = 5
        self.assertTrue(services.detail(self.player.pk)['main_completed'])

    def test_local_name_is_not_cached(self):
        services.detail(self.player.pk)
        from .models import EventRewardParticipant
        EventRewardParticipant.objects.filter(pk=self.part.pk).update(participant_name='새 테스트 이름')
        with CaptureQueriesContext(connections['game']) as queries:
            result = services.detail(self.player.pk)
        self.assertEqual(result['name'], '새 테스트 이름')
        self.assertEqual(len(queries), 0)

    def test_receipt_validation_reads_current_game_state(self):
        self.qualify()
        self.assertTrue(services.detail(self.player.pk)['reward_available'])
        from .models import GameProgress
        from .errors import DashboardError
        GameProgress.objects.filter(user=self.player).delete()
        with self.assertRaises(DashboardError) as error:
            services.change(self.staff, self.player.pk, 'claim')
        self.assertEqual(error.exception.code, 'reward_unavailable')
