from pathlib import Path
import os
BASE_DIR=Path(__file__).resolve().parent.parent
for line in (BASE_DIR/'.env').read_text(encoding='utf-8').splitlines() if (BASE_DIR/'.env').exists() else []:
    if line.strip() and not line.startswith('#'):
        key,value=line.split('=',1);os.environ.setdefault(key,value)
MANAGER_API_ENABLED=os.environ.get('DASHBOARD_CONNECTION_MODE','api')=='api'
MANAGER_API_URL=os.environ.get('MANAGER_API_URL','https://manager-api.bootcampmetaverse.site')
SECRET_KEY=os.environ['DASHBOARD_SECRET_KEY']
DEBUG=os.environ.get('DASHBOARD_DEBUG','1')=='1'
ALLOWED_HOSTS=os.environ.get('DASHBOARD_ALLOWED_HOSTS','localhost,127.0.0.1').split(',')
INSTALLED_APPS=['django.contrib.auth','django.contrib.contenttypes','django.contrib.sessions','django.contrib.staticfiles','dashboard','manager_store']
MIDDLEWARE=['django.middleware.security.SecurityMiddleware','django.contrib.sessions.middleware.SessionMiddleware','django.middleware.common.CommonMiddleware','django.middleware.csrf.CsrfViewMiddleware','django.contrib.auth.middleware.AuthenticationMiddleware','django.middleware.clickjacking.XFrameOptionsMiddleware']
ROOT_URLCONF='dashboard.urls'
AUTH_USER_MODEL='dashboard.GameUser'
DATABASES={'game':{'ENGINE':'django.db.backends.dummy'}} if MANAGER_API_ENABLED else {'game':{'ENGINE':'django.db.backends.postgresql','NAME':os.environ['POSTGRES_DB'],'USER':os.environ['POSTGRES_USER'],'PASSWORD':os.environ.get('POSTGRES_PASSWORD',''),'HOST':os.environ.get('POSTGRES_HOST','127.0.0.1'),'PORT':os.environ.get('POSTGRES_PORT','5432'),'CONN_MAX_AGE':0,'OPTIONS':{'connect_timeout':5}}}
TEMPLATES=[{'BACKEND':'django.template.backends.django.DjangoTemplates','DIRS':[BASE_DIR/'templates'],'APP_DIRS':True,'OPTIONS':{'context_processors':['django.template.context_processors.request','django.contrib.auth.context_processors.auth']}}]
STATIC_URL='/static/';STATICFILES_DIRS=[BASE_DIR/'static'];STATIC_ROOT=BASE_DIR/'private/staticfiles'
DEFAULT_AUTO_FIELD='django.db.models.BigAutoField'
LANGUAGE_CODE='ko-kr';TIME_ZONE='Asia/Seoul';USE_TZ=True
LOGIN_URL='/login/';LOGIN_REDIRECT_URL='/'
GAME_ORIGIN=os.environ.get('GAME_ORIGIN','http://127.0.0.1:14039/')
SESSION_COOKIE_NAME='event_rewards_session';CSRF_COOKIE_NAME='event_rewards_csrf'
SESSION_COOKIE_HTTPONLY=True;SESSION_COOKIE_SAMESITE='Strict';CSRF_COOKIE_SAMESITE='Strict'
SESSION_COOKIE_AGE=8*3600
CSRF_TRUSTED_ORIGINS=os.environ.get('DASHBOARD_TRUSTED_ORIGINS','http://localhost:14045,http://127.0.0.1:14045').split(',')
X_FRAME_OPTIONS='DENY'

DASHBOARD_CREDENTIAL_KEY=os.environ.get("DASHBOARD_CREDENTIAL_KEY", "")

DASHBOARD_SQLITE_PATH=Path(os.environ.get('DASHBOARD_SQLITE_PATH',str(BASE_DIR/'private'/'manager.sqlite3')))
DATABASES['default']={'ENGINE':'django.db.backends.sqlite3','NAME':DASHBOARD_SQLITE_PATH,'OPTIONS':{'timeout':30}}
DATABASE_ROUTERS=['dashboard.router.GameRouter']
MIDDLEWARE.append('dashboard.api_auth.ApiSessionMiddleware')
