"""Create anonymous game identities; keep real names only in the manager store."""
import re,secrets,string,uuid
from django.db import transaction
from .models import GameUser,GameProfile,ClassGroup,GameEvent,EventRewardParticipant,EventRewardAudit,AccountBatch,DistributionCredential
from .catalog import CAMPAIGN_ID
from .errors import DashboardError
from . import services
COURSES={'mlo':('male-1','female-2'),'skn':('male-2','female-1'),'aio':('male-2','female-1')}

def staff(actor):
    if not actor.is_active or not actor.is_staff:raise DashboardError('관리자만 변경할 수 있습니다.','forbidden',403)

def cohort_parts(code):
    if not isinstance(code,str) or not re.fullmatch(r'(mlo|skn|aio)-[1-9][0-9]{0,2}',code):raise DashboardError('과정은 MLO·SKN·AIO, 기수는 1~999로 입력하세요.')
    course,number=code.split('-');return course,number,course.upper()+'_'+number+'기_'

def clean_name(value,prefix=''):
    if not isinstance(value,str):raise DashboardError('이름을 문자로 입력하세요.')
    value=value.strip()
    if value and (not re.fullmatch(r'[\w -]+',value) or len(value)>80):raise DashboardError('이름은 80자 이내의 한글·영문·숫자·공백·_·-로 입력하세요.')
    return value

def validate(actor,data):
    staff(actor);code=data.get('cohort');course,number,prefix=cohort_parts(code);count=data.get('count');names=data.get('names',[])
    if isinstance(count,bool) or not isinstance(count,int) or not 1<=count<=500:raise DashboardError('한 번에 생성할 인원은 1~500명입니다.')
    if not isinstance(names,list) or len(names)>count:raise DashboardError('이름은 생성 인원수 이내로 입력하세요.')
    names=[clean_name(n) for n in names]+['']*(count-len(names))
    try:batch_id=uuid.UUID(str(data.get('request_id')))
    except (ValueError,TypeError):raise DashboardError('생성 요청을 새로 열어 주세요.')
    return code,course,number,prefix,count,names,batch_id


def provision(actor,data,progress=None):
    from django.conf import settings
    if settings.MANAGER_API_ENABLED:
        from .api_accounts import provision as remote_provision
        return remote_provision(actor,data,progress)
    code,course,number,prefix,count,names,batch_id=validate(actor,data)
    created=False
    try:
        with transaction.atomic(using='game'),transaction.atomic():
            if AccountBatch.objects.filter(pk=batch_id).exists():raise DashboardError('이미 처리된 생성 요청입니다. 참가자 목록을 확인하세요.','already_created',409)
            if not GameEvent.objects.filter(pk=CAMPAIGN_ID).exists():raise DashboardError('이벤트 정의가 없습니다.','event_missing',409)
            cohort,_=ClassGroup.objects.get_or_create(code=code,defaults={'name':course.upper()+' '+number+'기','status':'ACTIVE'})
            cohort=ClassGroup.objects.select_for_update().get(pk=cohort.pk)
            if cohort.status!='ACTIVE':raise DashboardError('비활성 기수에는 계정을 만들 수 없습니다.')
            username_prefix=course+'_'+number+'_';pattern=re.compile(re.escape(username_prefix)+r'([0-9]+)$')
            existing=GameUser.objects.filter(username__startswith=username_prefix).values_list('username',flat=True)
            last=max((int(m.group(1)) for value in existing if (m:=pattern.fullmatch(value))),default=0)
            if len(prefix+str(last+count).zfill(2))>20:raise DashboardError('기수 계정 번호가 닉네임 길이를 초과합니다.')
            AccountBatch.objects.create(request_id=batch_id,actor_id=actor.pk,actor_username=actor.username,cohort_id=cohort.pk,cohort_code=code,cohort_label=cohort.name,count=count);created=True
            from .distribution import cipher, fingerprint
            encryptor = cipher()
            result=[];users=[];profiles=[];participants=[];credentials=[];audits=[]
            for offset,name in enumerate(names,1):
                index=last+offset;username=username_prefix+str(index).zfill(2);initial=prefix+str(index).zfill(2)
                password='P'+''.join(secrets.choice(string.ascii_letters+string.digits+'!@#') for _ in range(15))
                # Each account retains a separate password and independently salted hash.
                user=GameUser(username=username,is_staff=False,is_superuser=False,first_name='',last_name='')
                if progress:progress('preparing',offset-1,count,username)
                user.set_password(password);users.append(user)
                if progress:progress('preparing',offset,count,username)
                profiles.append(GameProfile(user=user,nickname=initial,cohort=cohort,avatar=COURSES[course][index%2],setup_complete=True,guide_completed=False))
                part=EventRewardParticipant(campaign_id=CAMPAIGN_ID,user_id=user.pk,cohort_id=cohort.pk,cohort_code=code,cohort_label=cohort.name,username=username,participant_name=name,initial_nickname=initial,required_nickname=initial,batch_id=batch_id)
                participants.append(part)
                credentials.append(DistributionCredential(participant=part,ciphertext=encryptor.encrypt(password.encode()).decode(),password_fingerprint=fingerprint(user)))
                audits.append(EventRewardAudit(participant=part,actor_id=actor.pk,actor_username=actor.username,action='CREATE',evidence={'batch':str(batch_id),'username':username,'name':name}))
                result.append({'username':username,'password':password,'name':name,'cohort':cohort.name,'initial_nickname':initial,'required_nickname':initial,'user_uuid':str(user.pk)})
            # Explicit UUIDs let related rows be inserted together without per-account reads.
            if progress:progress('saving',count,count,'')
            GameUser.objects.bulk_create(users,batch_size=100)
            GameProfile.objects.bulk_create(profiles,batch_size=100)
            EventRewardParticipant.objects.bulk_create(participants,batch_size=100)
            DistributionCredential.objects.bulk_create(credentials,batch_size=100)
            EventRewardAudit.objects.bulk_create(audits,batch_size=100)
        return {'count':count,'cohort':code,'cohort_label':cohort.name,'accounts':result,'request_id':str(batch_id)}
    except Exception:
        # If PostgreSQL rejects commit after SQLite committed, remove only this new local batch.
        if created:
            with transaction.atomic():
                parts=EventRewardParticipant.objects.filter(batch_id=batch_id)
                DistributionCredential.objects.filter(participant__in=parts).delete();EventRewardAudit.objects.filter(participant__in=parts).delete();parts.delete();AccountBatch.objects.filter(pk=batch_id).delete()
        raise

@transaction.atomic
def rename(actor,user_uuid,data):
    staff(actor);row=EventRewardParticipant.objects.filter(campaign_id=CAMPAIGN_ID,user_id=user_uuid).first()
    if row is None:raise DashboardError('등록된 참가자가 없습니다.','not_found',404)
    from django.conf import settings
    if settings.MANAGER_API_ENABLED:
        from .api_client import context
        if row.cohort_code not in context()['cohorts']:raise DashboardError('허용되지 않은 기수입니다.','forbidden',403)
    name=clean_name(data.get('name'))
    if not name:raise DashboardError('참가자 이름을 입력하세요.')
    if data.get('revision')!=row.revision:raise DashboardError('다른 관리자가 변경했습니다. 상세 보기를 다시 열어 주세요.','conflict',409)
    if row.participant_name!=name:
        previous=row.participant_name;row.participant_name=name;row.revision+=1
        row.save(update_fields=['participant_name','revision'])
        EventRewardAudit.objects.create(participant=row,actor_id=actor.pk,actor_username=actor.username,action='NAME',evidence={'previous_name':previous,'name':name})
    return services.detail(user_uuid)

def change_nickname(actor,user_uuid,data):
    staff(actor)
    with transaction.atomic(using='game'),transaction.atomic():
        row=EventRewardParticipant.objects.filter(campaign_id=CAMPAIGN_ID,user_id=user_uuid).first()
        if row is None:raise DashboardError('등록된 참가자가 없습니다.','not_found',404)
        nickname=data.get('nickname')
        if not isinstance(nickname,str) or not 2<=len(nickname.strip())<=20 or not services.anonymous_nickname(row.cohort_code,nickname.strip()):raise DashboardError('실명을 저장하지 않도록 과정·기수·번호 형식의 가명만 사용할 수 있습니다. 예: '+row.initial_nickname)
        nickname=nickname.strip();profile=GameProfile.objects.select_for_update().filter(user_id=user_uuid).first()
        if profile is None:raise DashboardError('게임 프로필이 없습니다.','not_found',404)
        if data.get('revision')!=row.revision or data.get('previous_nickname')!=profile.nickname:raise DashboardError('닉네임이 변경되었습니다. 상세 보기를 다시 열어 주세요.','conflict',409)
        if profile.nickname!=nickname:
            previous=profile.nickname;profile.nickname=nickname;profile.save(update_fields=['nickname'])
            row.revision+=1;row.save(update_fields=['revision'])
            EventRewardAudit.objects.create(participant=row,actor_id=actor.pk,actor_username=actor.username,action='NICKNAME',evidence={'previous_nickname':previous,'nickname':nickname})
    services.game_reads.clear()
    return services.detail(user_uuid)
