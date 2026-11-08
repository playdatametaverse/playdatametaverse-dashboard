"""CLI account creation shares the UI's privacy-preserving provisioning service."""
import csv,uuid
from pathlib import Path
from django.core.management.base import BaseCommand,CommandError
from django.conf import settings
from dashboard.models import GameUser
from dashboard.accounts import provision
class Command(BaseCommand):
    help='Create game accounts with names stored only on the manager PC.'
    def add_arguments(self,p):
        p.add_argument('--cohort',required=True);p.add_argument('--roster',required=True);p.add_argument('--output',required=True);p.add_argument('--operator',default='encore');p.add_argument('--request-id',default=None)
    def handle(self,*args,**options):
        with Path(options['roster']).open(encoding='utf-8-sig',newline='') as f:names=[row['name'].strip() for row in csv.DictReader(f)]
        output=Path(options['output']).resolve()
        if output.exists() or not output.is_relative_to((settings.BASE_DIR/'private').resolve()):raise CommandError('새로운 private/ 경로를 지정하세요. 기존 계정 파일은 덮어쓰지 않습니다.')
        actor=GameUser.objects.filter(username=options['operator'],is_active=True,is_staff=True).first()
        if not actor:raise CommandError('관리자 계정이 필요합니다.')
        result=provision(actor,{'cohort':options['cohort'],'count':len(names),'names':names,'request_id':options['request_id'] or str(uuid.uuid4())})
        output.parent.mkdir(exist_ok=True,parents=True)
        with output.open('w',encoding='utf-8-sig',newline='') as f:
            writer=csv.writer(f);writer.writerow(['이름','아이디','비밀번호']);writer.writerows((r['name'],r['username'],r['password']) for r in result['accounts'])
        self.stdout.write(str(result['count'])+'명 생성 완료. 이름은 PC의 SQLite에만 저장했습니다.')
