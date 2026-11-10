import json,uuid
from django.test import TestCase,Client
from django.utils import timezone
from .models import GameUser,GameProfile,ClassGroup,GameEvent,GameProgress,EventRewardParticipant,EventRewardAudit
from .catalog import CAMPAIGN_ID,uid,EGG_IDS,STAGES
from . import services

class RewardDashboardTests(TestCase):
    databases={"default","game"}
    @classmethod
    def setUpTestData(cls):
        cls.staff=GameUser.objects.create_user(username='operator',password='Test!123456',is_staff=True)
        cls.other=GameUser.objects.create_user(username='viewer',password='Test!123456')
        cls.cohort=ClassGroup.objects.create(code='mlo-1',name='MLO 1기');cls.second=ClassGroup.objects.create(code='mlo-2',name='MLO 2기')
        cls.event=GameEvent.objects.create(event_uuid=CAMPAIGN_ID,event_name='샘플 이벤트',event_type='CAMPAIGN')
        for code,name in STAGES:GameEvent.objects.create(event_uuid=uid(code),event_name=name,event_type='MAIN')
        GameEvent.objects.create(event_uuid=EGG_IDS[0],event_name='수상한 친화력',event_type='EASTER_EGG')
        cls.player=GameUser.objects.create_user(username='mlo_1_01',password='Example!1234')
        GameProfile.objects.create(user=cls.player,cohort=cls.cohort,nickname='MLO_1기_01')
        cls.part=EventRewardParticipant.objects.create(user=cls.player,campaign=cls.event,cohort=cls.cohort,participant_name='김테스트',initial_nickname='MLO_1기_01',required_nickname='MLO_1기_김테스트')
    def setUp(self):self.client.force_login(self.staff)
    def qualify(self):
        GameProgress.objects.update_or_create(user=self.player,event_id=uid('6'),defaults={'status':'COMPLETED','completed_at':timezone.now()})
    def test_staff_dashboard_page_renders(self):
        self.assertContains(self.client.get('/'),'이벤트 보상 관리')
    def test_staff_gate_for_pages_api_and_login(self):
        self.client.logout();self.assertEqual(self.client.get('/').status_code,302);self.assertEqual(self.client.get('/api/participants/').status_code,401)
        self.client.force_login(self.other);self.assertEqual(self.client.get('/').status_code,403);self.assertEqual(self.client.get('/api/participants/').status_code,403)
        self.client.logout();self.client.post('/login/',{'username':'viewer','password':'Test!123456'});self.assertNotIn('_auth_user_id',self.client.session)
        self.assertEqual(self.client.post('/login/',{'username':'operator','password':'Test!123456'}).status_code,302)
    def test_lists_real_profile_and_progress_changes_without_copying_them(self):
        first=self.client.get('/api/participants/').json()['participants'][0];self.assertTrue(first['identity_confirmed']);self.assertFalse(first['main_completed'])
        GameProfile.objects.filter(user=self.player).update(nickname='MLO_1기_02')
        GameProgress.objects.create(user=self.player,event_id=uid('6'),status='COMPLETED',completed_at=timezone.now())
        after=self.client.get('/api/participants/').json()['participants'][0];self.assertTrue(after['identity_confirmed']);self.assertTrue(after['main_completed']);self.assertEqual(after['user_uuid'],str(self.player.pk))
    def test_partial_main_and_other_events_are_not_completion(self):
        GameProgress.objects.create(user=self.player,event_id=uid('1'),status='COMPLETED',completed_at=timezone.now())
        row=services.detail(self.player.pk);self.assertFalse(row['main_completed']);self.assertEqual(row['easter_egg_count'],0);self.assertTrue(row['stages'][0]['complete'])
    def test_egg_completed_only_when_status_and_time_are_confirmed(self):
        progress=GameProgress.objects.create(user=self.player,event_id=EGG_IDS[0],status='IN_PROGRESS')
        self.assertEqual(services.detail(self.player.pk)['easter_egg_count'],0)
        progress.status='COMPLETED';progress.save();self.assertEqual(services.detail(self.player.pk)['easter_egg_count'],0)
        progress.completed_at=timezone.now();progress.save();self.assertEqual(services.detail(self.player.pk)['easter_egg_count'],1)
    def test_uuid_name_and_cohort_search(self):
        for term in [str(self.player.pk),'김테스트','mlo_1_01']:
            self.assertEqual(self.client.get('/api/participants/',{'q':term}).json()['count'],1)
        self.assertEqual(self.client.get('/api/participants/',{'cohort':'mlo-2'}).json()['count'],0)
    def test_check_requires_achievement_and_repeated_check_is_idempotent(self):
        from .errors import DashboardError
        with self.assertRaises(DashboardError):services.change(self.staff,self.player.pk,'claim')
        self.qualify()
        first=services.change(self.staff,self.player.pk,'claim');self.assertTrue(first['claimed_at']);self.assertEqual(EventRewardAudit.objects.count(),1)
        second=services.change(self.staff,self.player.pk,'claim');self.assertEqual(first['claimed_at'],second['claimed_at']);self.assertEqual(EventRewardAudit.objects.count(),1)
    def test_uncheck_and_recheck_keep_history(self):
        self.qualify()
        services.change(self.staff,self.player.pk,'claim');services.change(self.staff,self.player.pk,'revoke');self.assertIsNone(services.detail(self.player.pk)['claimed_at'])
        services.change(self.staff,self.player.pk,'claim');self.assertEqual(EventRewardAudit.objects.count(),3)
    def test_nickname_changes_do_not_lose_uuid_bound_receipt(self):
        self.qualify()
        services.change(self.staff,self.player.pk,'claim');GameProfile.objects.filter(user=self.player).update(nickname='변경한이름')
        row=services.detail(self.player.pk);self.assertTrue(row['claimed_at']);self.assertEqual(row['claimed_nickname'],'MLO_1기_01')
    def test_same_name_accounts_are_not_merged(self):
        self.qualify()
        other=GameUser.objects.create_user(username='mlo_1_02');GameProfile.objects.create(user=other,cohort=self.cohort,nickname='MLO_1기_김테스트')
        EventRewardParticipant.objects.create(user=other,campaign=self.event,cohort=self.cohort,participant_name='김테스트',initial_nickname='02',required_nickname='MLO_1기_김테스트')
        services.change(self.staff,self.player.pk,'claim');self.assertIsNone(services.detail(other.pk)['claimed_at']);self.assertEqual(self.client.get('/api/participants/',{'q':'김테스트'}).json()['count'],2)
    def test_api_checks_permissions_method_and_csrf(self):
        url=f'/api/participants/{self.player.pk}/receipt/'
        self.assertEqual(self.client.get(url).status_code,405)
        self.client.force_login(self.other);self.assertEqual(self.client.post(url,json.dumps({'action':'claim'}),content_type='application/json').status_code,403)
        c=Client(enforce_csrf_checks=True);c.force_login(self.staff);self.assertEqual(c.post(url,json.dumps({'action':'claim'}),content_type='application/json').status_code,403)
    def test_csv_has_no_passwords_and_protects_formula_cells(self):
        from .views import safe_cell
        self.assertEqual(safe_cell('=1+1'),"'=1+1")
        text=self.client.get('/api/export/').content.decode('utf-8-sig');self.assertIn(str(self.player.pk),text);self.assertNotIn('Example!1234',text);self.assertNotIn('password',text)
    def test_bad_uuid_and_unknown_participant_are_handled(self):
        self.assertEqual(self.client.get('/api/participants/'+str(uuid.uuid4())+'/').status_code,404)
        self.assertEqual(self.client.get('/api/participants/',{'status':'invalid'}).status_code,400)

class AccountManagementTests(RewardDashboardTests):
    def create(self,**kwargs):
        data={'cohort':'mlo-2','count':2,'names':['김민수','이서연'],'request_id':str(uuid.uuid4())};data.update(kwargs)
        return self.client.post('/api/accounts/',json.dumps(data),content_type='application/json')
    def test_create_real_login_users_and_profiles_without_faking_completion(self):
        r=self.create();self.assertEqual(r.status_code,201);rows=r.json()['accounts'];self.assertEqual(len(rows),2)
        for row in rows:
            user=GameUser.objects.get(pk=row['user_uuid']);self.assertTrue(user.check_password(row['password']));self.assertFalse(user.is_staff);self.assertFalse(user.is_superuser)
            self.assertTrue(user.campus_profile.setup_complete);self.assertEqual(user.campus_profile.cohort,self.second)
            self.assertFalse(GameProgress.objects.filter(user=user).exists());self.assertEqual(user.campus_profile.nickname,row['initial_nickname'])
        self.assertEqual(rows[0]['required_nickname'],'MLO_2기_01')
    def test_additions_continue_after_existing_number_without_overwriting_password(self):
        before=self.player.password;r=self.create(cohort='mlo-1',count=1,names=['추가 참가자']);self.assertEqual(r.status_code,201)
        self.assertEqual(r.json()['accounts'][0]['username'],'mlo_1_02');self.player.refresh_from_db();self.assertEqual(self.player.password,before)
    def test_cohort_listing_includes_empty_registered_cohorts(self):
        self.assertIn('mlo-2',[r['code'] for r in self.client.get('/api/cohorts/').json()['cohorts']])
    def test_new_cohort_is_registered_and_can_be_used_again(self):
        first=self.create(cohort='skn-40',count=1,names=[]);self.assertEqual(first.status_code,201)
        second=self.create(cohort='skn-40',count=1,names=[]);self.assertEqual(second.json()['accounts'][0]['username'],'skn_40_02')
        self.assertEqual(ClassGroup.objects.filter(code='skn-40').count(),1)
    def test_duplicate_request_cannot_create_more_accounts(self):
        key=str(uuid.uuid4());self.assertEqual(self.create(request_id=key).status_code,201);self.assertEqual(self.create(request_id=key).status_code,409)
        self.assertEqual(GameUser.objects.filter(username__startswith='mlo_2_').count(),2)
    def test_missing_names_can_be_registered_later_without_changing_game_nickname(self):
        r=self.create(count=1,names=[]);row=r.json()['accounts'][0];detail=services.detail(row['user_uuid']);self.assertEqual(detail['name'],'');self.assertFalse(detail['identity_confirmed'])
        renamed=self.client.post('/api/participants/'+row['user_uuid']+'/name/',json.dumps({'name':'박새이름','revision':detail['revision']}),content_type='application/json')
        self.assertEqual(renamed.status_code,200);after=renamed.json()['participant'];self.assertEqual(after['required_nickname'],'MLO_2기_01');self.assertEqual(after['nickname'],row['initial_nickname'])
    def test_rename_preserves_rewards_and_progress_but_rechecks_identity(self):
        self.qualify()
        services.change(self.staff,self.player.pk,'claim');row=services.detail(self.player.pk)
        r=self.client.post(f'/api/participants/{self.player.pk}/name/',json.dumps({'name':'변경이름','revision':row['revision']}),content_type='application/json')
        self.assertTrue(r.json()['participant']['claimed_at']);self.assertEqual(r.json()['participant']['name'],'변경이름')
        self.assertEqual(GameProfile.objects.get(user=self.player).nickname,'MLO_1기_01')
        self.assertEqual(self.client.post(f'/api/participants/{self.player.pk}/name/',json.dumps({'name':'다른이름','revision':row['revision']}),content_type='application/json').status_code,409)
    def test_bad_counts_rosters_cohorts_and_names_leave_no_accounts(self):
        for changes in [{'count':0},{'count':501},{'count':True},{'count':'2'},{'count':1},{'cohort':'../mlo-1'},{'cohort':'mlo-0'},{'cohort':'foo-1'},{'names':['<script>']},{'names':['가'*81]},{'names':'김민수'}]:
            self.assertEqual(self.create(**changes).status_code,400,changes)
        self.assertEqual(GameUser.objects.filter(username__startswith='mlo_2_').count(),0)
    def test_disabled_cohort_rejected(self):
        self.second.status='CLOSED';self.second.save();self.assertEqual(self.create().status_code,400)
    def test_credentials_never_appear_in_normal_list_export_or_audit(self):
        row=self.create(count=1,names=['김민수']).json()['accounts'][0]
        for url in ['/api/participants/','/api/export/','/api/participants/'+row['user_uuid']+'/']:
            self.assertNotIn(row['password'],self.client.get(url).content.decode('utf-8-sig'))
        from .models import AccountBatch
        self.assertEqual(AccountBatch.objects.count(),1);self.assertNotIn(row['password'],str(EventRewardAudit.objects.values_list('evidence',flat=True)))
    def test_creation_and_rename_require_staff_and_csrf(self):
        self.client.force_login(self.other);self.assertEqual(self.create().status_code,403);self.assertEqual(self.client.get('/api/cohorts/').status_code,403)
        c=Client(enforce_csrf_checks=True);c.force_login(self.staff);self.assertEqual(c.post('/api/accounts/',json.dumps({'cohort':'mlo-2','count':1}),content_type='application/json').status_code,403)
    def test_creation_rolls_back_all_users_if_any_profile_fails(self):
        from unittest.mock import patch
        from .accounts import provision
        before=GameUser.objects.count()
        with patch('dashboard.accounts.GameProfile.objects.bulk_create',side_effect=RuntimeError('simulated write failure')):
            with self.assertRaises(RuntimeError):provision(self.staff,{'cohort':'skn-40','count':2,'names':[],'request_id':str(uuid.uuid4())})
        self.assertEqual(GameUser.objects.count(),before);self.assertFalse(ClassGroup.objects.filter(code='skn-40').exists())

class NicknameEditingTests(RewardDashboardTests):
    def save_nickname(self,value,**changes):
        row=services.detail(self.player.pk);data={'nickname':value,'previous_nickname':row['nickname'],'revision':row['revision']};data.update(changes)
        return self.client.post(f'/api/participants/{self.player.pk}/nickname/',json.dumps(data),content_type='application/json')
    def test_staff_can_change_actual_nickname_without_losing_receipt(self):
        self.qualify()
        services.change(self.staff,self.player.pk,'claim');r=self.save_nickname('MLO_1기_99');self.assertEqual(r.status_code,200)
        row=r.json()['participant'];self.assertTrue(row['identity_confirmed']);self.assertTrue(row['claimed_at']);self.assertEqual(row['claimed_nickname'],'MLO_1기_01');self.assertEqual(row['name'],'김테스트');self.assertEqual(row['username'],'mlo_1_01')
        self.assertTrue(EventRewardAudit.objects.filter(action='NICKNAME').exists())
    def test_game_change_and_stale_revision_cannot_be_overwritten(self):
        self.assertEqual(self.save_nickname('MLO_1기_99',previous_nickname='이전값아님').status_code,409)
        self.assertEqual(self.save_nickname('MLO_1기_99',revision=999).status_code,409)
    def test_invalid_nickname_and_nonstaff_are_rejected(self):
        for value in ['','a','<script>','가'*21]:self.assertEqual(self.save_nickname(value).status_code,400)
        self.client.force_login(self.other);self.assertEqual(self.save_nickname('새닉네임').status_code,403)

class DistributionTests(RewardDashboardTests):
    def create_accounts(self,cohort='mlo-2'):
        return self.client.post('/api/accounts/',json.dumps({'cohort':cohort,'count':1,'names':['배포검증'],'request_id':str(uuid.uuid4())}),content_type='application/json').json()['accounts'][0]
    def download(self,**params):return self.client.post('/api/distribution/export/',json.dumps(params),content_type='application/json')
    def test_new_credentials_are_encrypted_and_hash_is_unchanged(self):
        from .models import DistributionCredential
        account=self.create_accounts();credential=DistributionCredential.objects.get(participant__user_id=account['user_uuid'])
        self.assertNotIn(account['password'],credential.ciphertext);self.assertEqual(len(credential.password_fingerprint),64)
        self.assertTrue(GameUser.objects.get(pk=account['user_uuid']).check_password(account['password']))
    def test_single_cohort_csv_has_exact_three_columns_and_latest_name(self):
        import csv,io
        from .accounts import rename
        a=self.create_accounts();part=services.detail(a['user_uuid']);rename(self.staff,a['user_uuid'],{'name':'배포이름수정','revision':part['revision']})
        r=self.download(cohort='mlo-2');self.assertEqual(r.status_code,200)
        rows=list(csv.reader(io.StringIO(r.content.decode('utf-8-sig'))));self.assertEqual(rows[0],['이름','아이디','비밀번호']);self.assertEqual(rows[1],['배포이름수정',a['username'],a['password']])
        self.assertTrue(EventRewardAudit.objects.filter(action='DISTRIBUTE').exists());self.assertNotIn(a['password'],str(EventRewardAudit.objects.values_list('evidence',flat=True)))
    def test_course_zip_contains_separate_cohort_files(self):
        import io,zipfile
        self.create_accounts('skn-40');self.create_accounts('skn-41');self.create_accounts('aio-5')
        r=self.download(course='skn');self.assertEqual(r.status_code,200)
        with zipfile.ZipFile(io.BytesIO(r.content)) as z:self.assertEqual(set(z.namelist()),{'SKN/skn-40-accounts.csv','SKN/skn-41-accounts.csv'})
    def test_missing_password_does_not_reset_it_or_export_partial_list(self):
        old=GameUser.objects.get(pk=self.player.pk).password
        r=self.download(cohort='mlo-1');self.assertEqual(r.status_code,409);self.assertEqual(GameUser.objects.get(pk=self.player.pk).password,old)
    def test_password_change_invalidates_distribution_copy(self):
        a=self.create_accounts();user=GameUser.objects.get(pk=a['user_uuid']);user.set_password('Different!123');user.save(update_fields=['password'])
        self.assertEqual(self.download(cohort='mlo-2').status_code,409)
        g=self.client.get('/api/distribution/',{'cohort':'mlo-2'}).json()['groups'][0];self.assertEqual(g['changed'],1)
    def test_legacy_csv_import_checks_current_password_and_never_changes_it(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        text='이름,아이디,비밀번호\n김테스트,mlo_1_01,Example!1234\n';old=self.player.password
        r=self.client.post('/api/distribution/import/',{'cohort':'mlo-1','file':SimpleUploadedFile('accounts.csv',text.encode())});self.assertEqual(r.status_code,200)
        self.player.refresh_from_db();self.assertEqual(self.player.password,old);self.assertEqual(self.download(cohort='mlo-1').status_code,200)
    def test_wrong_password_or_duplicate_csv_rolls_back_import(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        from .models import DistributionCredential
        for text in ['username,password\nmlo_1_01,wrong\n','username,password\nmlo_1_01,Example!1234\nmlo_1_01,Example!1234\n']:
            r=self.client.post('/api/distribution/import/',{'file':SimpleUploadedFile('accounts.csv',text.encode())});self.assertEqual(r.status_code,400)
            self.assertEqual(DistributionCredential.objects.count(),0)
    def test_scope_mismatch_and_nonstaff_are_rejected(self):
        self.assertEqual(self.download(course='skn',cohort='mlo-1').status_code,400)
        self.client.force_login(self.other);self.assertEqual(self.download(cohort='mlo-1').status_code,403)
        self.assertEqual(self.client.get('/api/distribution/').status_code,403)
    def test_empty_name_blocks_distribution(self):
        a=self.client.post('/api/accounts/',json.dumps({'cohort':'mlo-2','count':1,'names':[],'request_id':str(uuid.uuid4())}),content_type='application/json');self.assertEqual(a.status_code,201)
        self.assertEqual(self.download(cohort='mlo-2').status_code,409)

class PrivateStorageTests(RewardDashboardTests):
    def test_name_and_reward_edits_never_write_game_database(self):
        self.qualify()
        from django.db import connections
        from django.test.utils import CaptureQueriesContext
        from .accounts import rename
        with CaptureQueriesContext(connections['game']) as queries:
            rename(self.staff,self.player.pk,{'name':'분리보관실명','revision':0})
            services.change(self.staff,self.player.pk,'claim')
        self.assertTrue(all(not q['sql'].lstrip().upper().startswith(('INSERT','UPDATE','DELETE')) for q in queries))
        self.assertTrue(all('분리보관실명' not in q['sql'] for q in queries))
        self.assertEqual(EventRewardParticipant.objects.get(pk=self.part.pk).participant_name,'분리보관실명')
        self.assertEqual(GameProfile.objects.get(user=self.player).nickname,'MLO_1기_01')
    def test_game_tables_have_no_manager_records(self):
        from django.db import connections
        self.assertEqual(EventRewardParticipant.objects.db,'default');self.assertEqual(GameUser.objects.db,'game')
        self.assertFalse(any(t.startswith('ops_') for t in connections['game'].introspection.table_names()))
        self.assertIn('ops_reward_participant',connections['default'].introspection.table_names())
    def test_account_creation_does_not_send_real_name_to_game_sql(self):
        from django.db import connections
        from django.test.utils import CaptureQueriesContext
        from .accounts import provision
        with CaptureQueriesContext(connections['game']) as queries:
            result=provision(self.staff,{'cohort':'mlo-2','count':1,'names':['로컬실명확인'],'request_id':str(uuid.uuid4())})
        self.assertTrue(all('로컬실명확인' not in q['sql'] for q in queries))
        user=GameUser.objects.get(pk=result['accounts'][0]['user_uuid']);self.assertEqual(user.first_name,'');self.assertEqual(user.last_name,'')
        self.assertEqual(user.campus_profile.nickname,'MLO_2기_01')
    def test_real_name_game_nickname_is_rejected(self):
        from .accounts import change_nickname
        from .errors import DashboardError
        with self.assertRaises(DashboardError):change_nickname(self.staff,self.player.pk,{'nickname':'MLO_1기_김테스트','previous_nickname':'MLO_1기_01','revision':0})
        row=change_nickname(self.staff,self.player.pk,{'nickname':'MLO_1기_99','previous_nickname':'MLO_1기_01','revision':0})
        self.assertEqual(row['nickname'],'MLO_1기_99');self.assertEqual(row['name'],'김테스트')

class RewardEligibilityTests(RewardDashboardTests):
    def test_both_incomplete_cannot_be_claimed_even_by_direct_api(self):
        before=EventRewardAudit.objects.count();url=f'/api/participants/{self.player.pk}/receipt/'
        row=services.detail(self.player.pk);self.assertFalse(row['reward_available'])
        r=self.client.post(url,json.dumps({'action':'claim','reward_available':True}),content_type='application/json')
        self.assertEqual(r.status_code,409);self.assertEqual(r.json()['error'],'reward_unavailable')
        self.assertIsNone(services.detail(self.player.pk)['claimed_at']);self.assertEqual(EventRewardAudit.objects.count(),before)
    def test_main_only_and_easter_egg_only_each_unlock_receipt(self):
        for event_id in [uid('6'),EGG_IDS[0]]:
            with self.subTest(event_id=event_id):
                GameProgress.objects.filter(user=self.player).delete()
                GameProgress.objects.create(user=self.player,event_id=event_id,status='COMPLETED',completed_at=timezone.now())
                self.assertTrue(services.detail(self.player.pk)['reward_available'])
                self.assertTrue(services.change(self.staff,self.player.pk,'claim')['claimed_at'])
                services.change(self.staff,self.player.pk,'revoke')
    def test_partial_main_and_unfinished_or_untimed_egg_do_not_unlock(self):
        from .errors import DashboardError
        GameProgress.objects.create(user=self.player,event_id=uid('1'),status='COMPLETED',completed_at=timezone.now())
        progress=GameProgress.objects.create(user=self.player,event_id=EGG_IDS[0],status='IN_PROGRESS')
        for status,at in [('IN_PROGRESS',None),('COMPLETED',None)]:
            progress.status=status;progress.completed_at=at;progress.save()
            self.assertFalse(services.detail(self.player.pk)['reward_available'])
            with self.assertRaises(DashboardError):services.change(self.staff,self.player.pk,'claim')
    def test_removed_achievement_is_rechecked_and_old_receipt_can_be_revoked(self):
        self.qualify();self.assertTrue(services.detail(self.player.pk)['reward_available'])
        GameProgress.objects.filter(user=self.player).delete()
        from .errors import DashboardError
        with self.assertRaises(DashboardError):services.change(self.staff,self.player.pk,'claim')
        self.qualify();services.change(self.staff,self.player.pk,'claim');GameProgress.objects.filter(user=self.player).delete()
        row=services.detail(self.player.pk);self.assertFalse(row['reward_available']);self.assertTrue(row['claimed_at'])
        self.assertIsNone(services.change(self.staff,self.player.pk,'revoke')['claimed_at'])
    def test_regular_reload_fetches_new_game_database_progress(self):
        first=self.client.get('/api/participants/').json();self.assertFalse(first['participants'][0]['reward_available'])
        self.qualify()
        second=self.client.get('/api/participants/').json();self.assertTrue(second['participants'][0]['reward_available']);self.assertEqual(second['stats']['achieved'],1)
        self.assertEqual(self.client.get('/api/participants/',{'status':'unavailable'}).json()['count'],0)
