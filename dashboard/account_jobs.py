"""Single-process local dashboard jobs. State contains no names or passwords."""
import hashlib,json,os,threading,time,uuid
from contextvars import copy_context
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from django.conf import settings
from django.db import close_old_connections
from .errors import DashboardError
from .accounts import validate,provision
from .models import AccountBatch,EventRewardParticipant,GameUser
from .distribution import cipher

ROOT=Path(settings.BASE_DIR)/'private'/'account-jobs'
INSTANCE=uuid.uuid4().hex
POOL=ThreadPoolExecutor(max_workers=1,thread_name_prefix='account-generation')
LOCK=threading.RLock()
FUTURES={}

def path(key):return ROOT/str(uuid.UUID(str(key)))/'state.json'
def write(state):
    target=path(state['request_id']);tmp=target.with_name(uuid.uuid4().hex+'.tmp')
    tmp.write_text(json.dumps(state),encoding='utf-8')
    # Windows readers can briefly prevent replacing an open file.
    try:
        for attempt in range(100):
            try:os.replace(tmp,target);return
            except PermissionError:
                if attempt==99:raise
                time.sleep(.01)
    finally:
        if tmp.exists():tmp.unlink()
def read(key):
    try:return json.loads(path(key).read_text(encoding='utf-8'))
    except (ValueError,FileNotFoundError):raise DashboardError('생성 작업을 찾을 수 없습니다.','not_found',404)
def owned(actor,key):
    state=read(key)
    if state['actor_id']!=str(actor.pk):raise DashboardError('다른 관리자의 생성 작업입니다.','forbidden',403)
    return state

def start(actor,data):
    if settings.MANAGER_API_ENABLED:
        from . import api_accounts
        if set(data)=={'request_id'}:data=api_accounts.resume_data(actor,data['request_id'])
        row=api_accounts.prepare(actor,data)
        data=api_accounts.payload(row)['data']
    code,_,_,_,count,_,key=validate(actor,data)
    digest=hashlib.sha256(json.dumps(data,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
    with LOCK:
        ROOT.mkdir(parents=True,exist_ok=True)
        folder=path(key).parent
        if folder.exists():
            state=owned(actor,key)
            if state['digest']!=digest:raise DashboardError('같은 요청 번호에 다른 내용이 들어왔습니다.','conflict',409)
            if settings.MANAGER_API_ENABLED and (state['phase']=='failed' or (state['phase']!='completed' and state['instance']!=INSTANCE)):
                state.update(phase='queued',instance=INSTANCE,updated=time.time())
                state.pop('message',None)
                write(state)
                FUTURES[str(key)]=POOL.submit(copy_context().run,run,str(actor.pk),dict(data),state.copy(),actor)
            return state
        # One worker limits password hashing CPU and avoids concurrent SQLite writers.
        active=[read(p.parent.name) for p in ROOT.glob('*/state.json')]
        if any(s['instance']==INSTANCE and s['phase'] in ('queued','preparing','saving') for s in active):
            raise DashboardError('다른 계정 생성 작업이 진행 중입니다. 완료 후 다시 요청해 주세요.','busy',409)
        folder.mkdir()
        state=dict(request_id=str(key),actor_id=str(actor.pk),cohort=code,total=count,prepared=0,prepared_users=[],current='',phase='queued',instance=INSTANCE,digest=digest,updated=time.time())
        write(state)
        if settings.MANAGER_API_ENABLED:
            FUTURES[str(key)]=POOL.submit(copy_context().run,run,str(actor.pk),dict(data),state.copy(),actor)
        else:FUTURES[str(key)]=POOL.submit(run,str(actor.pk),dict(data),state.copy())
        return state

def run(actor_id,data,state,api_actor=None):
    close_old_connections()
    try:
        actor=api_actor if settings.MANAGER_API_ENABLED else GameUser.objects.get(pk=actor_id)
        def progress(phase,prepared,total,current):
            if phase=='preparing' and prepared>state['prepared']:state['prepared_users'].append(current)
            state.update(phase=phase,prepared=prepared,total=total,current=current,updated=time.time());write(state)
        provision(actor,data,progress=progress)
        state.update(phase='completed',prepared=state['total'],current='')
    except Exception as exc:
        # Commit may have succeeded even if writing the progress file failed.
        if AccountBatch.objects.filter(pk=state['request_id']).exists():state.update(phase='completed',prepared=state['total'])
        else:state.update(phase='failed',message=str(exc) if isinstance(exc,DashboardError) else '계정 생성에 실패했습니다. 참가자 목록을 확인한 뒤 다시 시도해 주세요.')
    finally:
        state['updated']=time.time()
        try:write(state)
        finally:close_old_connections()

def status(actor,key):
    try:state=owned(actor,key)
    except DashboardError as exc:
        if not settings.MANAGER_API_ENABLED or exc.code!='not_found':raise
        from .api_accounts import resume_data
        data=resume_data(actor,key)
        state=dict(request_id=str(key),actor_id=str(actor.pk),cohort=data['cohort'],total=data['count'],prepared=0,
            prepared_users=[],current='',phase='failed',instance=INSTANCE,
            digest=hashlib.sha256(json.dumps(data,sort_keys=True,ensure_ascii=False).encode()).hexdigest(),
            updated=time.time(),message='저장된 생성 요청이 있습니다. 이어하기를 눌러 완료해 주세요.')
        path(key).parent.mkdir(parents=True,exist_ok=True)
        write(state)
    finished=FUTURES.get(str(key))
    if state['phase'] in ('queued','preparing','saving') and (state['instance']!=INSTANCE or (finished is not None and finished.done())):
        if AccountBatch.objects.filter(pk=key).exists():state.update(phase='completed',prepared=state['total'])
        else:state.update(phase='failed',message='서버 재시작으로 생성 작업이 중단됐습니다. 참가자 목록을 확인해 주세요.')
        write(state)
    result={k:state[k] for k in ('request_id','cohort','total','prepared','current','phase')}
    result['recent']=state.get('prepared_users',[])[-5:]
    if 'message' in state:result['message']=state['message']
    result['resumable']=settings.MANAGER_API_ENABLED and state['phase']=='failed'
    if settings.MANAGER_API_ENABLED:
        from .api_client import context
        if state['cohort'] not in context()['cohorts']:raise DashboardError('허용되지 않은 기수입니다.','forbidden',403)
    if state['phase']=='completed':
        batch=AccountBatch.objects.get(pk=key)
        rows=EventRewardParticipant.objects.filter(batch_id=key).select_related('distribution_credential').order_by('username')
        decryptor=cipher()
        accounts=[dict(user_uuid=str(p.user_id),username=p.username,name=p.participant_name,initial_nickname=p.initial_nickname,required_nickname=p.required_nickname,password=decryptor.decrypt(p.distribution_credential.ciphertext.encode()).decode()) for p in rows]
        result['result']=dict(count=batch.count,cohort=batch.cohort_code,cohort_label=batch.cohort_label,accounts=accounts,request_id=str(key))
    return result
