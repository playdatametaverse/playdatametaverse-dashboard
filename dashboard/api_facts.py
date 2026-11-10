"""Convert UUID-only progress responses to the existing local presentation contract."""
from types import SimpleNamespace
from uuid import UUID
from django.utils.dateparse import parse_datetime
from . import api_client
from .models import EventRewardParticipant
from .catalog import CAMPAIGN_ID
from .errors import DashboardError


def load(user_ids):
    allowed = api_client.context()['cohorts']
    rows = list(EventRewardParticipant.objects.filter(campaign_id=CAMPAIGN_ID, user_id__in=user_ids))
    groups = {}
    for row in rows:
        if row.cohort_code not in allowed:
            raise DashboardError('조회할 수 없는 기수입니다.', 'forbidden', 403)
        groups.setdefault(row.cohort_code, []).append(row)
    result = {key: (None, {}, {}) for key in user_ids}
    for cohort, roster in groups.items():
        for start in range(0, len(roster), 100):
            batch = roster[start:start+100]
            by_id = {str(row.user_id): row for row in batch}
            reply = api_client.call('progress/', params={'cohort': cohort, 'user_uuid': list(by_id)})
            for item in reply['participants']:
                row = by_id[item['user_uuid']]
                if item['cohort'] != cohort or UUID(item['cohort_uuid']) != row.cohort_id:
                    raise DashboardError('기수 정보가 일치하지 않습니다.', 'api_contract', 503)
                profile = SimpleNamespace(nickname=item['nickname'], setup_complete=item['setup_complete'], cohort_id=row.cohort_id)
                user = SimpleNamespace(pk=row.user_id, username=row.username, is_active=item['is_active'], campus_profile=profile)
                done = {}
                for entry in item['stages'] + item['egg_checks']:
                    if entry['complete'] and entry['completed_at']:
                        done[UUID(entry['event_uuid'])] = SimpleNamespace(completed_at=parse_datetime(entry['completed_at']), event=SimpleNamespace(event_name=entry['name']))
                names = {UUID(entry['event_uuid']): entry['name'] for entry in item['egg_checks']}
                result[row.user_id] = (user, done, names)
    return result
