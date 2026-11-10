import csv,io,json
from functools import wraps
from django.http import JsonResponse,HttpResponse
from django.shortcuts import render,redirect
from django.contrib.auth import login,logout
from django.contrib.auth.forms import AuthenticationForm
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_http_methods
from django.conf import settings
from .errors import DashboardError
from .models import EventRewardParticipant
from .catalog import CAMPAIGN_ID
from . import services

def staff_api(method):
    def decorate(fn):
        @wraps(fn)
        @never_cache
        def view(request,*args,**kwargs):
            if request.method!=method:return JsonResponse({'message':'지원하지 않는 요청입니다.'},status=405)
            if settings.MANAGER_API_ENABLED and method!='GET' and fn.__name__ not in ('create_accounts','create_account_job','participant_name','distribution_export'):
                return JsonResponse({'message':'현재 조회 전용 모드입니다.','error':'read_only'},status=403)
            if not request.user.is_authenticated:return JsonResponse({'message':'관리자 로그인이 필요합니다.'},status=401)
            if not request.user.is_active or not request.user.is_staff:return JsonResponse({'message':'관리자만 이용할 수 있습니다.'},status=403)
            try:return fn(request,*args,**kwargs)
            except DashboardError as e:return JsonResponse({'message':str(e),'error':e.code},status=e.status)
        return view
    return decorate

@never_cache
@ensure_csrf_cookie
@require_http_methods(['GET','POST'])
def sign_in(request):
    if settings.MANAGER_API_ENABLED:
        from .api_auth import ApiLoginForm
        from . import api_client
        form=ApiLoginForm(request.POST if request.method=='POST' else None)
        if request.method=='POST' and form.is_valid():
            try:
                result=api_client.call('auth/login/',data=form.cleaned_data)
                request.session.flush()
                request.session['manager_api_token']=result['access_token']
                request.session.set_expiry(result['expires_in'])
                return redirect('/')
            except DashboardError as exc:
                form.add_error(None,str(exc))
        return render(request,'login.html',{'form':form})
    if request.user.is_authenticated and request.user.is_active and request.user.is_staff:return redirect('/')
    form=AuthenticationForm(request,data=request.POST if request.method=='POST' else None)
    if request.method=='POST' and form.is_valid():
        user=form.get_user()
        if user.is_staff and user.is_active:
            login(request,user);request.session.set_expiry(8*3600);return redirect('/')
        form.add_error(None,'이 대시보드는 관리자 계정만 이용할 수 있습니다.')
    return render(request,'login.html',{'form':form})

@require_http_methods(['POST'])
def sign_out(request):
    if settings.MANAGER_API_ENABLED:request.session.flush()
    else:logout(request)
    return redirect('/login/')

@never_cache
@ensure_csrf_cookie
@require_http_methods(['GET'])
def index(request):
    if not request.user.is_authenticated:return redirect('/login/')
    if not request.user.is_staff or not request.user.is_active:return HttpResponse('관리자만 이용할 수 있습니다.',status=403)
    return render(request,'event-rewards.html',{'operator':request.user.username,'game_origin':settings.GAME_ORIGIN,'api_read_only':settings.MANAGER_API_ENABLED})

@staff_api('GET')
def participants(request):
    qs,stats=services.query(request.GET)
    try:page=max(1,int(request.GET.get('page','1')))
    except (ValueError,TypeError):raise DashboardError('페이지를 확인해 주세요.')
    count=len(qs);page=min(page,max(1,(count+49)//50))
    cohorts=EventRewardParticipant.objects.filter(campaign_id=CAMPAIGN_ID).values('cohort_code','cohort_label').distinct().order_by('cohort_code')
    if settings.MANAGER_API_ENABLED:
        from .api_client import context
        cohorts=cohorts.filter(cohort_code__in=context()['cohorts'])
    return JsonResponse({'participants':[services.serialize(r) for r in services.with_progress(qs[(page-1)*50:page*50])],
      'stats':stats,'page':page,'pages':max(1,(count+49)//50),'count':count,'cohorts':[{'code':r['cohort_code'],'name':r['cohort_label']} for r in cohorts]})

@staff_api('GET')
def participant(request,user_uuid):return JsonResponse({'participant':services.detail(user_uuid)})

@staff_api('POST')
def receipt(request,user_uuid):
    try:
        if request.content_type!='application/json' or len(request.body)>3000:raise ValueError
        data=json.loads(request.body)
        if not isinstance(data,dict):raise ValueError
    except (ValueError,UnicodeError):raise DashboardError('수령 내용을 확인해 주세요.')
    return JsonResponse({'participant':services.change(request.user,user_uuid,data.get('action'),note=data.get('note',''))})

def safe_cell(value):
    value=str(value or '')
    return "'"+value if value.lstrip().startswith(('=','+','-','@')) or value.startswith(('\t','\r')) else value

@staff_api('GET')
def export(request):
    qs,_=services.query(request.GET);stream=io.StringIO();writer=csv.writer(stream)
    writer.writerow(['과정·기수','이름','아이디','현재 닉네임','확인용 닉네임','계정 UUID','닉네임 일치','메인 미션 완료','이스터에그 달성 수','보상 수령 시각','처리 관리자','샘플 계정'])
    for row in services.with_progress(qs):
        r=services.serialize(row);writer.writerow([safe_cell(v) for v in [r['cohort_label'],r['name'],r['username'],r['nickname'],r['required_nickname'],r['user_uuid'],r['identity_confirmed'],r['main_completed'],r['easter_egg_count'],r['claimed_at'],r['claimed_by'],r['is_demo']]])
    response=HttpResponse('\ufeff'+stream.getvalue(),content_type='text/csv; charset=utf-8');response['Content-Disposition']='attachment; filename="event-rewards.csv"';return response

def account_json(request):
    try:
        if request.content_type!='application/json' or len(request.body)>100000:raise ValueError
        data=json.loads(request.body)
        if not isinstance(data,dict):raise ValueError
        return data
    except (ValueError,UnicodeError):raise DashboardError('계정 생성·이름 입력 내용을 확인해 주세요.')

@staff_api('GET')
def cohorts(request):
    if settings.MANAGER_API_ENABLED:
        from .api_client import call
        return JsonResponse(call('cohorts/'))
    from .models import ClassGroup
    return JsonResponse({'cohorts':list(ClassGroup.objects.filter(status='ACTIVE').order_by('code').values('code','name'))})

@staff_api('POST')
def create_accounts(request):
    from .accounts import provision
    from django.db import IntegrityError
    try:result=provision(request.user,account_json(request))
    except IntegrityError:raise DashboardError('다른 생성 요청과 겹쳤습니다. 참가자 목록을 확인한 뒤 다시 시도하세요.','conflict',409)
    return JsonResponse(result,status=201)

@staff_api('POST')
def participant_name(request,user_uuid):
    from .accounts import rename
    return JsonResponse({'participant':rename(request.user,user_uuid,account_json(request))})

@staff_api('POST')
def participant_nickname(request,user_uuid):
    from .accounts import change_nickname
    return JsonResponse({'participant':change_nickname(request.user,user_uuid,account_json(request))})

@staff_api('GET')
def distribution_status(request):
    from .distribution import summary
    return JsonResponse({'groups':summary(request.GET)})

@staff_api('POST')
def distribution_export(request):
    from .distribution import export as export_accounts
    data=account_json(request);content,filename,kind=export_accounts(request.user,data)
    response=HttpResponse(content,content_type=kind);response['Content-Disposition']='attachment; filename="'+filename+'"';return response

@staff_api('POST')
def distribution_import(request):
    from .distribution import import_csv
    upload=request.FILES.get('file')
    if upload is None or upload.size>2000000:raise DashboardError('2MB 이하의 계정 CSV를 선택하세요.')
    count=import_csv(request.user,upload.read(),request.POST)
    return JsonResponse({'count':count})

@staff_api('POST')
def create_account_job(request):
    from .account_jobs import start
    state=start(request.user,account_json(request))
    return JsonResponse({'request_id':state['request_id']},status=202)

@staff_api('GET')
def account_job(request,request_id):
    from .account_jobs import status
    return JsonResponse(status(request.user,request_id))


@staff_api('GET')
def pending_account_job(request):
    if not settings.MANAGER_API_ENABLED:return JsonResponse({'request_id':None})
    from manager_store.models import ApiProvisionRequest
    from . import api_accounts,api_client
    for row in ApiProvisionRequest.objects.filter(actor_id=request.user.pk,completed=False):
        if api_accounts.payload(row)['data']['cohort'] in api_client.context()['cohorts']:
            return JsonResponse({'request_id':str(row.pk)})
    return JsonResponse({'request_id':None})
