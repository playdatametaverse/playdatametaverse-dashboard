from django.urls import path
from . import views
urlpatterns=[path('',views.index),path('login/',views.sign_in),path('logout/',views.sign_out),path('api/participants/',views.participants),path('api/participants/<uuid:user_uuid>/',views.participant),path('api/participants/<uuid:user_uuid>/receipt/',views.receipt),path('api/export/',views.export)]

urlpatterns += [path("api/cohorts/",views.cohorts),path("api/accounts/",views.create_accounts),path("api/participants/<uuid:user_uuid>/name/",views.participant_name)]

urlpatterns += [path("api/participants/<uuid:user_uuid>/nickname/",views.participant_nickname)]

urlpatterns += [path("api/distribution/",views.distribution_status),path("api/distribution/export/",views.distribution_export),path("api/distribution/import/",views.distribution_import)]

urlpatterns += [path('api/account-jobs/',views.create_account_job),path('api/account-jobs/<uuid:request_id>/',views.account_job)]
urlpatterns += [path('api/account-jobs/pending/',views.pending_account_job)]
