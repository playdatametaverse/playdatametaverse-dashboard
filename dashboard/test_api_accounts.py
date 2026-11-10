import json
import tempfile
from pathlib import Path
from types import SimpleNamespace
from uuid import UUID, uuid4
from unittest.mock import patch
from django.test import TestCase, override_settings
from django.db import connections
from django.test.utils import CaptureQueriesContext
from manager_store.models import ApiProvisionRequest
from . import api_accounts, api_client, account_jobs, distribution
from .models import EventRewardParticipant, AccountBatch
from .errors import DashboardError


@override_settings(MANAGER_API_ENABLED=True)
class ApiAccountTests(TestCase):
    databases={'default','game'}

    def setUp(self):
        self.actor=SimpleNamespace(pk=uuid4(),username='manager',is_active=True,is_staff=True)
        self.data=dict(cohort='mlo-1',count=2,names=['LOCAL-PRIVATE-ONE','LOCAL-PRIVATE-TWO'],request_id=str(uuid4()))
        self.cohort=uuid4();self.remote_rows={};self.sent=[]
        self.context=api_client.current.set({'token':'synthetic-token','cohorts':frozenset({'mlo-1'})})
        self.addCleanup(api_client.current.reset,self.context)

    def remote(self,path,**kwargs):
        self.assertEqual(api_client.context()['token'],'synthetic-token')
        self.sent.append((path,kwargs))
        data=kwargs['data']
        if path=='accounts/credentials/':return {'accounts':[{'user_uuid':item['user_uuid'],'ready':True} for item in data['accounts']]}
        self.assertEqual(path,'accounts/')
        key=data['request_id']
        if key not in self.remote_rows:
            n=len(self.remote_rows)+1
            self.remote_rows[key]=dict(user_uuid=key,username=f'mlo_1_{n:02}',
                initial_nickname=f'MLO_1기_{n:02}',cohort='mlo-1',cohort_uuid=str(self.cohort),cohort_label='MLO 1기',password_fingerprint='a'*64)
        return self.remote_rows[key]

    def test_create_replay_export_without_game_queries_or_name_upload(self):
        with patch.object(api_client,'call',side_effect=self.remote),CaptureQueriesContext(connections['game']) as queries:
            first=api_accounts.provision(self.actor,self.data)
            self.assertEqual(api_accounts.provision(self.actor,self.data),first)
            content,filename,kind=distribution.export(self.actor,{'cohort':'mlo-1'})
        self.assertEqual(len(queries),0)
        self.assertEqual(len(self.remote_rows),2)
        self.assertTrue(all(UUID(item['user_uuid']).version == 4 for item in first['accounts']))
        self.assertEqual(EventRewardParticipant.objects.count(),2)
        self.assertIn('LOCAL-PRIVATE-ONE',content.decode('utf-8-sig'))
        self.assertNotIn('LOCAL-PRIVATE',str(self.sent))
        row=ApiProvisionRequest.objects.get()
        self.assertNotIn(first['accounts'][0]['password'],row.ciphertext)
        self.assertNotIn('LOCAL-PRIVATE',row.ciphertext)
        self.assertTrue(row.completed)

    def test_lost_response_recovers_same_password_and_uuid(self):
        lost=True
        def unreliable(path,**kwargs):
            nonlocal lost
            result=self.remote(path,**kwargs)
            if lost:lost=False;raise DashboardError('offline','api_unavailable',503)
            return result
        with patch.object(api_client,'call',side_effect=unreliable):
            with self.assertRaises(DashboardError):api_accounts.provision(self.actor,self.data)
            self.assertFalse(AccountBatch.objects.exists())
            api_accounts.provision(self.actor,self.data)
        self.assertEqual(len(self.remote_rows),2)
        self.assertEqual(self.sent[0][1]['data'],self.sent[1][1]['data'])

    def test_partial_batch_resumes_and_changed_content_is_rejected(self):
        def fail_second(path,**kwargs):
            if len(self.remote_rows)==1:raise DashboardError('offline','api_unavailable',503)
            return self.remote(path,**kwargs)
        with patch.object(api_client,'call',side_effect=fail_second),self.assertRaises(DashboardError):
            api_accounts.provision(self.actor,self.data)
        self.assertEqual(EventRewardParticipant.objects.count(),1)
        with self.assertRaises(DashboardError):api_accounts.prepare(self.actor,self.data|{'count':3})
        with patch.object(api_client,'call',side_effect=self.remote):api_accounts.provision(self.actor,self.data)
        self.assertEqual(EventRewardParticipant.objects.count(),2)

    def test_scope_owner_and_invalid_key_fail_before_remote_call(self):
        with patch.object(api_client,'call') as remote:
            with self.assertRaises(DashboardError):api_accounts.prepare(self.actor,self.data|{'cohort':'mlo-2'})
            with override_settings(DASHBOARD_CREDENTIAL_KEY='invalid'),self.assertRaises(DashboardError):
                api_accounts.prepare(self.actor,self.data)
            api_accounts.prepare(self.actor,self.data)
            other=SimpleNamespace(pk=uuid4(),username='other',is_active=True,is_staff=True)
            with self.assertRaises(DashboardError):api_accounts.prepare(other,self.data)
            remote.assert_not_called()

    def test_worker_carries_api_context_and_recovers_credentials(self):
        with tempfile.TemporaryDirectory() as folder,patch.object(account_jobs,'ROOT',Path(folder)),patch.object(account_jobs.POOL,'submit') as submit:
            state=account_jobs.start(self.actor,self.data)
            callback,*args=submit.call_args.args
            with patch.object(account_jobs,'close_old_connections'),patch.object(api_client,'call',side_effect=self.remote),CaptureQueriesContext(connections['game']) as queries:
                callback(*args)
                result=account_jobs.status(self.actor,self.data['request_id'])
            self.assertEqual(len(queries),0)
            self.assertEqual(result['phase'],'completed')
            self.assertEqual(len(result['result']['accounts']),2)
            self.assertNotIn('LOCAL-PRIVATE',account_jobs.path(self.data['request_id']).read_text())

    def test_missing_progress_file_recovers_saved_request_and_can_resume(self):
        api_accounts.prepare(self.actor,self.data)
        with tempfile.TemporaryDirectory() as folder,patch.object(account_jobs,'ROOT',Path(folder)),patch.object(account_jobs.POOL,'submit') as submit:
            state=account_jobs.status(self.actor,self.data['request_id'])
            self.assertEqual(state['phase'],'failed')
            self.assertTrue(state['resumable'])
            account_jobs.start(self.actor,{'request_id':self.data['request_id']})
            callback,*args=submit.call_args.args
            with patch.object(account_jobs,'close_old_connections'),patch.object(api_client,'call',side_effect=self.remote):callback(*args)
            self.assertEqual(account_jobs.status(self.actor,self.data['request_id'])['phase'],'completed')
