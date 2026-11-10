from uuid import uuid4
from unittest.mock import patch
from django.test import TestCase, SimpleTestCase, override_settings
from django.db import connections
from django.test.utils import CaptureQueriesContext
from . import api_client, services
from .models import EventRewardParticipant
from .catalog import CAMPAIGN_ID
from .errors import DashboardError


@override_settings(MANAGER_API_ENABLED=True)
class ApiModeTests(TestCase):
    databases = {'default', 'game'}

    def setUp(self):
        self.identity = {'user': {'user_uuid': str(uuid4()), 'username': 'manager'}, 'cohorts': ['mlo-1']}
        self.token = 'synthetic-token-for-local-test'
        self.cohort = uuid4()
        self.participant = uuid4()
        services.game_reads.clear()

    def remote(self, path, **kwargs):
        if path == 'auth/login/':return self.identity | {'access_token': self.token, 'expires_in': 3600}
        if path == 'auth/me/':return self.identity
        if path == 'progress/':
            return {'participants':[{'user_uuid':str(self.participant),'cohort':'mlo-1',
                'cohort_uuid':str(self.cohort),'nickname':'MLO_1기_01','setup_complete':True,
                'is_active':True,'stages':[],'egg_checks':[]}]}
        raise AssertionError(path)

    def login(self):
        return self.client.post('/login/', {'username':'manager','password':'synthetic-password'})

    def test_login_list_logout_never_query_game_database(self):
        with patch.object(api_client,'call',side_effect=self.remote), CaptureQueriesContext(connections['game']) as queries:
            self.assertEqual(self.login().status_code,302)
            self.assertEqual(self.client.session['manager_api_token'],self.token)
            page=self.client.get('/')
            self.assertEqual(page.status_code,200)
            self.assertNotContains(page,self.token)
            self.assertEqual(self.client.get('/api/participants/').json()['count'],0)
            self.assertEqual(self.client.post('/logout/').status_code,302)
            self.assertNotIn('manager_api_token',self.client.session)
        self.assertEqual(len(queries),0)

    def test_local_name_is_joined_without_sending_it_to_api(self):
        EventRewardParticipant.objects.create(campaign_id=CAMPAIGN_ID,user_id=self.participant,
            cohort_id=self.cohort,cohort_code='mlo-1',cohort_label='MLO 1기',username='mlo_1_01',
            participant_name='LOCAL-PRIVATE-NAME',initial_nickname='MLO_1기_01',required_nickname='MLO_1기_01')
        with patch.object(api_client,'call',side_effect=self.remote) as remote, CaptureQueriesContext(connections['game']) as queries:
            self.login()
            response=self.client.get('/api/participants/')
            self.assertEqual(response.status_code,200)
            self.assertEqual(response.json()['participants'][0]['name'],'LOCAL-PRIVATE-NAME')
            self.assertNotIn('LOCAL-PRIVATE-NAME',str(remote.call_args_list))
        self.assertEqual(len(queries),0)

    def test_mutations_and_revoked_session_fail_closed(self):
        with patch.object(api_client,'call',side_effect=self.remote):
            self.login()
            for path in ['/api/distribution/import/',f'/api/participants/{self.participant}/nickname/',f'/api/participants/{self.participant}/receipt/']:
                self.assertEqual(self.client.post(path,{},content_type='application/json').status_code,403)
        with patch.object(api_client,'call',side_effect=DashboardError('expired','authentication_required',401)):
            self.assertEqual(self.client.get('/api/participants/').status_code,401)
            self.assertNotIn('manager_api_token',self.client.session)

    def test_login_failure_is_visible_without_local_auth_fallback(self):
        with patch.object(api_client,'call',side_effect=DashboardError('연결 실패','api_unavailable',503)):
            response=self.login()
            self.assertContains(response,'연결 실패')
            self.assertNotIn('manager_api_token',self.client.session)


class ClientBoundaryTests(SimpleTestCase):
    def test_insecure_or_embedded_credentials_url_is_rejected(self):
        for url in ['http://example.test','https://user:pass@example.test','https://example.test/path','https://example.test:8443']:
            with override_settings(MANAGER_API_URL=url), self.assertRaises(DashboardError):
                api_client.call('auth/me/',token='do-not-send')
