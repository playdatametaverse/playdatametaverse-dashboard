import tempfile,uuid
from pathlib import Path
from unittest.mock import patch
from dashboard.tests import RewardDashboardTests
from dashboard import account_jobs as jobs
from dashboard.models import GameUser,AccountBatch
from dashboard.errors import DashboardError

class AccountProgressTests(RewardDashboardTests):
    def setUp(self):
        super().setUp();self.tmp=tempfile.TemporaryDirectory();self.rootpatch=patch.object(jobs,'ROOT',Path(self.tmp.name));self.rootpatch.start();self.pool=patch.object(jobs.POOL,'submit');self.submit=self.pool.start();self.addCleanup(self.pool.stop);self.addCleanup(self.rootpatch.stop);self.addCleanup(self.tmp.cleanup)
    def data(self):return dict(cohort='mlo-2',count=2,names=['진행확인','두번째'],request_id=str(uuid.uuid4()))
    def test_submission_returns_queued_without_creating_accounts_and_retry_deduplicates(self):
        data=self.data();before=GameUser.objects.count();s=jobs.start(self.staff,data);self.assertEqual(s['phase'],'queued');self.assertEqual(GameUser.objects.count(),before);jobs.start(self.staff,data);self.assertEqual(self.submit.call_count,1)
        changed={**data,'count':3}
        with self.assertRaises(DashboardError):jobs.start(self.staff,changed)
    def test_worker_progress_then_commit_and_credentials_recover_after_restart(self):
        data=self.data();state=jobs.start(self.staff,data);observed=[];real=jobs.write
        def capture(s):observed.append((s['phase'],s['prepared']));real(s)
        with patch.object(jobs,'close_old_connections'),patch.object(jobs,'write',side_effect=capture):jobs.run(str(self.staff.pk),data,state)
        r=jobs.status(self.staff,data['request_id']);self.assertEqual(r['phase'],'completed');self.assertIn(('preparing',1),observed);self.assertIn(('saving',2),observed)
        self.assertEqual(r['result']['count'],2)
        for row in r['result']['accounts']:self.assertTrue(GameUser.objects.get(pk=row['user_uuid']).check_password(row['password']))
        state=jobs.read(data['request_id']);self.assertNotIn('진행확인',str(state));self.assertNotIn(r['result']['accounts'][0]['password'],str(state));state.update(phase='saving',instance='old-server');jobs.write(state)
        self.assertEqual(jobs.status(self.staff,data['request_id'])['phase'],'completed')
    def test_failed_save_rolls_back_and_reports_failure(self):
        data=self.data();state=jobs.start(self.staff,data);before=GameUser.objects.count()
        with patch.object(jobs,'close_old_connections'),patch('dashboard.accounts.GameProfile.objects.bulk_create',side_effect=RuntimeError('secret internal error')):jobs.run(str(self.staff.pk),data,state)
        self.assertEqual(GameUser.objects.count(),before);r=jobs.status(self.staff,data['request_id']);self.assertEqual(r['phase'],'failed');self.assertNotIn('secret',r['message']);self.assertFalse(AccountBatch.objects.filter(pk=data['request_id']).exists())
    def test_owner_only_and_restart_interruption(self):
        data=self.data();jobs.start(self.staff,data)
        with self.assertRaises(DashboardError):jobs.status(self.other,data['request_id'])
        state=jobs.read(data['request_id']);state['instance']='old';jobs.write(state);self.assertEqual(jobs.status(self.staff,data['request_id'])['phase'],'failed')
    def test_windows_progress_file_replace_retries_reader_contention(self):
        data=self.data();state=jobs.start(self.staff,data);original=jobs.os.replace;calls=[]
        def replace(a,b):
            calls.append(1)
            if len(calls)<3:raise PermissionError('reader busy')
            return original(a,b)
        with patch.object(jobs.os,'replace',side_effect=replace),patch.object(jobs.time,'sleep'):jobs.write(state)
        self.assertEqual(len(calls),3);self.assertEqual(jobs.read(data['request_id'])['phase'],'queued')
