import os,argparse
os.environ.setdefault('DJANGO_SETTINGS_MODULE','dashboard.settings')
import django
django.setup()
from django.core.management import call_command
p=argparse.ArgumentParser();p.add_argument('--port',type=int,default=14045);p.add_argument('--bind',default='0.0.0.0');args=p.parse_args()
call_command('runserver',f'{args.bind}:{args.port}',use_reloader=False)
