"""Join private manager names to game progress in memory by account UUID."""
import re,uuid
from collections import defaultdict
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from .models import GameUser,GameProfile,GameEvent,GameProgress,EventRewardParticipant,EventRewardAudit
from .catalog import CAMPAIGN_ID,EGG_IDS,STAGES,uid
from .errors import DashboardError
from .read_cache import BatchReadCache,ReadUnavailable

game_reads=BatchReadCache()

ACHIEVEMENT_IMAGES=dict.fromkeys(EGG_IDS)
def normalize(value):return ''.join(c for c in str(value).casefold() if c not in ' _-')
def get_nickname(user):return user.username if user else '삭제된 계정'
def anonymous_nickname(code,nickname):
    match=re.fullmatch(r'(mlo|skn|aio)-([1-9][0-9]{0,2})',code)
    return bool(match and re.fullmatch(re.escape(match[1].upper()+'_'+match[2]+'기_')+r'[0-9]+',nickname or ''))

def attach_game_users(rows):
    rows=list(rows);users={u.pk:u for u in GameUser.objects.filter(pk__in=[r.user_id for r in rows]).select_related('campus_profile')}
    for row in rows:row._game_user=users.get(row.user_id)
    return rows

def relevant_progress():return GameProgress.objects.filter(event_id__in=[*EGG_IDS,*[uid(code) for code,_ in STAGES]]).select_related('event')
def with_progress(rows):return rows

def load_game_facts(user_ids):
    if settings.MANAGER_API_ENABLED:
        from .api_facts import load
        return load(user_ids)
    users={u.pk:u for u in GameUser.objects.filter(pk__in=user_ids).select_related('campus_profile')}
    progress=defaultdict(dict)
    for p in relevant_progress().filter(user_id__in=user_ids):
        if p.status=='COMPLETED' and p.completed_at:progress[p.user_id][p.event_id]=p
    egg_names=dict(GameEvent.objects.filter(pk__in=EGG_IDS).values_list('pk','event_name'))
    return {key:(users.get(key),progress[key],egg_names) for key in user_ids}

def snapshots(rows,detail=False,fresh=False):
    rows=list(rows)
    try:
        if settings.MANAGER_API_ENABLED:
            from . import api_client
            partition=api_client.cache_partition()
            keys=[(partition,r.user_id) for r in rows]
            def loader(keys):
                data=load_game_facts([key[1] for key in keys])
                return {key:data[key[1]] for key in keys}
            loaded=game_reads.read(keys,loader,ttl=getattr(settings,'GAME_READ_CACHE_SECONDS',5),force=fresh)
            facts={key[1]:value for key,value in loaded.items()}
        else:
            facts=game_reads.read([r.user_id for r in rows],load_game_facts,
                ttl=getattr(settings,'GAME_READ_CACHE_SECONDS',5),force=fresh)
    except ReadUnavailable:
        raise DashboardError('게임 정보를 조회하지 못했습니다. 5초 후 다시 시도해 주세요.','game_unavailable',503)
    result=[]
    for row in rows:
        user,done,egg_names=facts[row.user_id];profile=getattr(user,'campus_profile',None) if user else None
        nickname=profile.nickname if profile else ''
        private=anonymous_nickname(row.cohort_code,nickname)
        identity=bool(row.participant_name.strip() and user and user.is_active and profile and profile.setup_complete and profile.cohort_id==row.cohort_id and private)
        eggs=[{'event_uuid':str(key),'name':done[key].event.event_name,'completed_at':done[key].completed_at.isoformat()} for key in EGG_IDS if key in done]
        main_done=uid('6') in done;reward_available=main_done or bool(eggs);eligible=identity and reward_available
        status='claimed' if row.claimed_at else 'unavailable' if not reward_available else 'nickname_pending' if not identity else 'ready'
        item={'id':str(row.pk),'user_uuid':str(row.user_id),'username':user.username if user else row.username,'name':row.participant_name,
          'cohort':row.cohort_code,'cohort_label':row.cohort_label,'nickname':nickname,'initial_nickname':row.initial_nickname,
          'required_nickname':row.initial_nickname,'identity_confirmed':identity,'name_registered':bool(row.participant_name.strip()),'nickname_private':private,
          'main_completed':main_done,'main_completed_at':done[uid('6')].completed_at.isoformat() if main_done else None,
          'easter_eggs':eggs,'easter_egg_count':len(eggs),'eligible':eligible,'reward_available':reward_available,'status':status,
          'claimed_at':row.claimed_at.isoformat() if row.claimed_at else None,'claimed_by':row.claimed_by_username or None,
          'claimed_nickname':row.claimed_nickname,'revision':row.revision,'is_demo':row.is_demo}
        if detail:
            item['stages']=[{'name':name,'complete':uid(code) in done} for code,name in STAGES]
            item['egg_checks']=[{'name':name,'complete':key in done} for key,name in sorted(egg_names.items(),key=lambda x:x[1])]
            item['history']=[{'action':a.action,'at':a.created_at.isoformat(),'actor':a.actor_username,'note':a.note,'evidence':a.evidence} for a in row.reward_audits.all()[:20]]
        result.append(item)
    return result

def serialize(row,detail=False):return row if isinstance(row,dict) else snapshots([row],detail)[0]

def query(params):
    qs=EventRewardParticipant.objects.filter(campaign_id=CAMPAIGN_ID)
    if settings.MANAGER_API_ENABLED:
        from .api_client import context
        qs=qs.filter(cohort_code__in=context()['cohorts'])
    cohort=params.get('cohort','').strip()
    if cohort:qs=qs.filter(cohort_code=cohort)
    rows=snapshots(qs.order_by('cohort_code','username'))
    stats={'total':len(rows),'achieved':sum(r['main_completed'] or bool(r['easter_egg_count']) for r in rows),
           'claimed':sum(bool(r['claimed_at']) for r in rows),'ready':sum(r['eligible'] and not r['claimed_at'] for r in rows),
           'nickname_pending':sum(not r['identity_confirmed'] and not r['claimed_at'] for r in rows),
           'progress_pending':sum(r['identity_confirmed'] and not r['main_completed'] and not r['easter_egg_count'] and not r['claimed_at'] for r in rows)}
    term=normalize(params.get('q','').strip()[:100])
    if term:rows=[r for r in rows if any(term in normalize(r[k]) for k in ['username','nickname','name','required_nickname','user_uuid'])]
    filters={'claimed':lambda r:bool(r['claimed_at']),'ready':lambda r:r['eligible'] and not r['claimed_at'],
             'nickname_pending':lambda r:not r['identity_confirmed'] and not r['claimed_at'],
             'progress_pending':lambda r:r['identity_confirmed'] and not r['main_completed'] and not r['easter_egg_count'] and not r['claimed_at'],
             'unavailable':lambda r:not r['reward_available'] and not r['claimed_at'],
             'achieved':lambda r:r['main_completed'] or bool(r['easter_egg_count']),'unclaimed':lambda r:not r['claimed_at']}
    state=params.get('status','')
    if state:
        if state not in filters:raise DashboardError('조회 상태를 확인해 주세요.')
        rows=[r for r in rows if filters[state](r)]
    return rows,stats

def detail(user_uuid,fresh=False):
    try:key=uuid.UUID(str(user_uuid))
    except (ValueError,TypeError,AttributeError):raise DashboardError('계정 UUID를 확인해 주세요.')
    row=EventRewardParticipant.objects.filter(user_id=key,campaign_id=CAMPAIGN_ID).first()
    if row is None:raise DashboardError('등록된 참가자가 없습니다.','not_found',404)
    if settings.MANAGER_API_ENABLED:
        from .api_client import context
        if row.cohort_code not in context()['cohorts']:raise DashboardError('조회할 수 없는 기수입니다.','forbidden',403)
    return snapshots([row],True,fresh=fresh)[0]

@transaction.atomic
def change(actor,user_uuid,action,revision=None,note=''):
    if not actor.is_active or not actor.is_staff:raise DashboardError('관리자만 변경할 수 있습니다.','forbidden',403)
    if action not in ['claim','revoke'] or not isinstance(note,str) or len(note)>200:raise DashboardError('수령 상태를 확인해 주세요.')
    current=detail(user_uuid,fresh=True);row=EventRewardParticipant.objects.filter(user_id=user_uuid,campaign_id=CAMPAIGN_ID).get();wanted=action=='claim'
    if bool(row.claimed_at)==wanted:return current
    if wanted and not current['reward_available']:
        raise DashboardError('수령 불가: 메인 미션 또는 이스터에그를 먼저 달성해야 합니다.','reward_unavailable',409)
    evidence={'user_uuid':str(row.user_id),'nickname':current['nickname'],'main_completed':current['main_completed'],
      'easter_eggs':[e['event_uuid'] for e in current['easter_eggs']],'previous_claimed_at':row.claimed_at.isoformat() if row.claimed_at else None}
    row.claimed_at=timezone.now() if wanted else None;row.claimed_by_id=actor.pk if wanted else None
    row.claimed_by_username=actor.username if wanted else '';row.claimed_nickname=current['nickname'] if wanted else '';row.revision+=1
    row.save(update_fields=['claimed_at','claimed_by_id','claimed_by_username','claimed_nickname','revision'])
    EventRewardAudit.objects.create(participant=row,actor_id=actor.pk,actor_username=actor.username,action=action.upper(),note=note.strip(),evidence=evidence)
    return detail(user_uuid)
