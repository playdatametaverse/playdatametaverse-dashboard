"""Encrypted distribution copies; game login continues to use its password hash."""
import csv,hashlib,io,zipfile
from collections import defaultdict
from cryptography.fernet import Fernet,InvalidToken
from django.conf import settings
from django.db import transaction
from .models import EventRewardParticipant,DistributionCredential,EventRewardAudit
from .catalog import CAMPAIGN_ID
from .errors import DashboardError

def cipher():
    try:return Fernet(settings.DASHBOARD_CREDENTIAL_KEY.encode('ascii'))
    except (AttributeError,ValueError,UnicodeError):raise DashboardError('계정 배포용 암호화 키 설정을 확인하세요.','key_missing',503)

def fingerprint(user):return hashlib.sha256(user.password.encode()).hexdigest()

def store(part,password):
    DistributionCredential.objects.update_or_create(participant=part,defaults={'ciphertext':cipher().encrypt(password.encode()).decode(),'password_fingerprint':fingerprint(part.user)})

def scope(params):
    course=params.get('course','');cohort=params.get('cohort','')
    if course not in ('','mlo','skn','aio'):raise DashboardError('배포할 과정을 확인하세요.')
    qs=EventRewardParticipant.objects.filter(campaign_id=CAMPAIGN_ID).select_related('distribution_credential').order_by('cohort_code','username')
    if course:qs=qs.filter(cohort_code__startswith=course+'-')
    if cohort:
        if course and not cohort.startswith(course+'-'):raise DashboardError('과정과 기수를 확인하세요.')
        qs=qs.filter(cohort_code=cohort)
    if settings.MANAGER_API_ENABLED:
        from . import api_client
        from .api_accounts import attach_credentials
        return attach_credentials(list(qs.filter(cohort_code__in=api_client.context()['cohorts'])))
    from .services import attach_game_users
    return attach_game_users(qs)

def status(part):
    if part.user is None:return 'missing'
    try:credential=part.distribution_credential
    except DistributionCredential.DoesNotExist:return 'missing'
    if settings.MANAGER_API_ENABLED:
        if not getattr(part,'_credential_ready',False):return 'changed'
    elif credential.password_fingerprint!=fingerprint(part.user):return 'changed'
    try:cipher().decrypt(credential.ciphertext.encode())
    except InvalidToken:raise DashboardError('배포 정보 암호화 키가 일치하지 않습니다. 배포 서버의 키를 확인하세요.','key_invalid',503)
    return 'ready'

def summary(params):
    groups={}
    for p in scope(params):
        group=groups.setdefault(p.cohort.code,{'code':p.cohort.code,'name':p.cohort.name,'count':0,'ready':0,'unnamed':0,'missing':0,'changed':0})
        group['count']+=1;s=status(p)
        if not p.participant_name.strip():group['unnamed']+=1
        if s!='ready':group[s]+=1
        if s=='ready' and p.participant_name.strip() and p.user and p.user.is_active:group['ready']+=1
    return list(groups.values())

@transaction.atomic
def import_csv(actor,content,params):
    from .accounts import staff
    staff(actor)
    try:reader=csv.DictReader(io.StringIO(content.decode('utf-8-sig')));rows=list(reader)
    except (UnicodeError,csv.Error):raise DashboardError('UTF-8 CSV 파일을 선택하세요.')
    if not rows or len(rows)>5000:raise DashboardError('계정 CSV는 1~5000행으로 등록하세요.')
    participants={p.username:p for p in scope(params) if p.user};checked=[];seen=set()
    for row in rows:
        username=(row.get('아이디') or row.get('username') or '').strip();password=row.get('비밀번호') or row.get('password') or ''
        part=participants.get(username)
        if not part or username in seen or not password or not part.user.check_password(password):raise DashboardError('선택한 과정·기수의 계정 또는 현재 비밀번호와 일치하지 않는 행이 있습니다. 등록하지 않았습니다.')
        seen.add(username);checked.append((part,password))
    for part,password in checked:
        store(part,password)
        EventRewardAudit.objects.create(participant=part,actor=actor,action='CREDENTIAL',evidence={'source':'csv'})
    return len(checked)

def csv_bytes(rows):
    from .views import safe_cell
    out=io.StringIO();writer=csv.writer(out);writer.writerow(['이름','아이디','비밀번호'])
    writer.writerows([[safe_cell(value) for value in row] for row in rows]);return ('\ufeff'+out.getvalue()).encode('utf-8')

@transaction.atomic
def export(actor,params):
    from .accounts import staff
    staff(actor);parts=list(scope(params))
    if not parts:raise DashboardError('배포할 참가자가 없습니다.')
    if any(not p.participant_name.strip() or not p.user or not p.user.is_active or status(p)!='ready' for p in parts):raise DashboardError('이름 미등록·배포 비밀번호 미등록·비밀번호 변경·비활성 계정을 먼저 확인하세요. 누락 없이 준비된 목록만 내려받을 수 있습니다.','not_ready',409)
    groups=defaultdict(list)
    for p in parts:
        password=cipher().decrypt(p.distribution_credential.ciphertext.encode()).decode()
        groups[p.cohort.code].append([p.participant_name,p.user.username,password])
        EventRewardAudit.objects.create(participant=p,actor=actor,action='DISTRIBUTE',evidence={'cohort':p.cohort.code})
    if len(groups)==1:
        code=next(iter(groups));return csv_bytes(groups[code]),code+'-accounts.csv','text/csv; charset=utf-8'
    out=io.BytesIO()
    with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as archive:
        for code,rows in groups.items():archive.writestr(code.split('-')[0].upper()+'/'+code+'-accounts.csv',csv_bytes(rows))
    return out.getvalue(),'metaverse-account-distribution.zip','application/zip'
