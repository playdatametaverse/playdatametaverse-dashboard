"""Durable PC-only batch: names and generated passwords never enter a server roster."""
import hashlib
import json
import secrets
from uuid import UUID, uuid4
from django.db import transaction
from cryptography.fernet import InvalidToken
from manager_store.models import ApiProvisionRequest
from .models import AccountBatch, EventRewardParticipant, DistributionCredential, EventRewardAudit
from . import api_client, services
from .accounts import validate
from .catalog import CAMPAIGN_ID
from .distribution import cipher
from .errors import DashboardError


def payload(row):
    try:
        return json.loads(cipher().decrypt(row.ciphertext.encode()))
    except (InvalidToken, ValueError):
        raise DashboardError('기존 생성 요청의 암호화 키가 일치하지 않습니다. 원래 .env 키를 복원하세요.', 'key_invalid', 503)


def resume_data(actor, key):
    row = ApiProvisionRequest.objects.filter(pk=key, actor_id=actor.pk).first()
    if row is None:
        raise DashboardError('이어할 생성 요청이 없습니다.', 'not_found', 404)
    return payload(row)['data']


def prepare(actor, data):
    code, _, _, _, count, names, key = validate(actor, data)
    if code not in api_client.context()['cohorts']:
        raise DashboardError('이 기수의 계정을 생성할 권한이 없습니다.', 'forbidden', 403)
    normalized = dict(cohort=code, count=count, names=names, request_id=str(key))
    digest = hashlib.sha256(json.dumps(normalized, sort_keys=True).encode()).hexdigest()
    encryptor = cipher()  # Fail before sending any request if the local key is invalid.
    with transaction.atomic():
        row = ApiProvisionRequest.objects.filter(pk=key).first()
        if row:
            if row.actor_id != actor.pk or row.digest != digest:
                raise DashboardError('같은 요청 번호의 내용 또는 관리자가 다릅니다.', 'conflict', 409)
        else:
            if ApiProvisionRequest.objects.filter(actor_id=actor.pk, completed=False).exists():
                raise DashboardError('중단한 생성 작업을 먼저 이어서 완료해 주세요.', 'pending_request', 409)
            state = {'data': normalized, 'passwords': [secrets.token_urlsafe(24) for _ in range(count)],
                     'request_ids': [str(uuid4()) for _ in range(count)]}
            row = ApiProvisionRequest.objects.create(request_id=key, actor_id=actor.pk, digest=digest,
                ciphertext=encryptor.encrypt(json.dumps(state).encode()).decode())
    return row


def provision(actor, data, progress=None):
    row = prepare(actor, data)
    state = payload(row)
    data, passwords = state['data'], state['passwords']
    if 'request_ids' not in state:
        raise DashboardError('이전 UUID v5 방식의 생성 요청입니다. 새 버전에서 새 생성 요청을 사용하세요.', 'legacy_request', 409)
    result = []
    for index, (name, password) in enumerate(zip(data['names'], passwords)):
        request_id = UUID(state['request_ids'][index])
        user_id = request_id
        local = EventRewardParticipant.objects.filter(campaign_id=CAMPAIGN_ID, user_id=user_id).first()
        if local is None:
            if progress:progress('preparing', index, data['count'], '')
            reply = api_client.call('accounts/', data={'request_id': str(request_id), 'cohort': data['cohort'], 'password': password})
            try:
                if UUID(reply['user_uuid']) != user_id or reply['cohort'] != data['cohort']:
                    raise ValueError
                cohort_id = UUID(reply['cohort_uuid'])
                username, nickname = reply['username'], reply['initial_nickname']
                if not services.anonymous_nickname(data['cohort'], nickname):
                    raise ValueError
                fingerprint = reply['password_fingerprint']
                if len(fingerprint) != 64:
                    raise ValueError
            except (KeyError, ValueError, TypeError):
                raise DashboardError('계정 생성 응답을 확인할 수 없습니다. 같은 요청으로 이어서 진행하세요.', 'api_contract', 503)
            with transaction.atomic():
                local, created = EventRewardParticipant.objects.get_or_create(campaign_id=CAMPAIGN_ID, user_id=user_id,
                    defaults=dict(cohort_id=cohort_id, cohort_code=data['cohort'], cohort_label=reply['cohort_label'],
                        username=username, participant_name=name, initial_nickname=nickname, required_nickname=nickname, batch_id=row.pk))
                if created:
                    DistributionCredential.objects.create(participant=local,
                        ciphertext=cipher().encrypt(password.encode()).decode(), password_fingerprint=fingerprint)
                    EventRewardAudit.objects.create(participant=local, actor_id=actor.pk, actor_username=actor.username,
                        action='CREATE', evidence={'batch': str(row.pk), 'username': username, 'name': name})
        result.append(dict(user_uuid=str(local.user_id), username=local.username, password=password,
                           name=local.participant_name, initial_nickname=local.initial_nickname, required_nickname=local.required_nickname))
        if progress:progress('preparing', index + 1, data['count'], local.username)
    with transaction.atomic():
        AccountBatch.objects.get_or_create(pk=row.pk, defaults=dict(actor_id=actor.pk, actor_username=actor.username,
            cohort_id=local.cohort_id, cohort_code=data['cohort'], cohort_label=local.cohort_label, count=data['count']))
        row.completed = True
        row.save(update_fields=['completed'])
    services.game_reads.clear()
    return dict(count=data['count'], cohort=data['cohort'], cohort_label=local.cohort_label, accounts=result, request_id=str(row.pk))


def attach_credentials(rows):
    """Check stored password fingerprints without disclosing passwords or names."""
    from types import SimpleNamespace
    groups = {}
    for row in rows:
        row._game_user = None
        if row.cohort_code not in api_client.context()['cohorts']:
            continue
        try:credential = row.distribution_credential
        except DistributionCredential.DoesNotExist:continue
        groups.setdefault(row.cohort_code, []).append((row, credential))
    for code, items in groups.items():
        for start in range(0, len(items), 100):
            batch = items[start:start + 100]
            reply = api_client.call('accounts/credentials/', data={'cohort': code, 'accounts': [
                {'user_uuid': str(row.user_id), 'fingerprint': credential.password_fingerprint} for row, credential in batch]})
            states = {item['user_uuid']: item['ready'] for item in reply['accounts']}
            for row, _ in batch:
                row._credential_ready = states.get(str(row.user_id), False)
                row._game_user = SimpleNamespace(pk=row.user_id, username=row.username, is_active=row._credential_ready)
    return rows
