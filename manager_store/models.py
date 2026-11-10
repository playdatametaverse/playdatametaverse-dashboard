"""Private manager records. Game identities are linked by UUID, never by DB FK."""
import uuid
from types import SimpleNamespace
from django.db import models

class ExternalIds:
    def __init__(self,*args,**kwargs):
        for key in ['user','campaign','cohort','actor','claimed_by']:
            if key not in kwargs:continue
            value=kwargs.pop(key);kwargs[key+'_id']=value.pk if value is not None else None
            if value is not None and key=='cohort':kwargs.setdefault('cohort_code',value.code);kwargs.setdefault('cohort_label',value.name)
            if value is not None and key=='user':kwargs.setdefault('username',value.username)
            if value is not None and key in ['actor','claimed_by']:kwargs.setdefault(key+'_username',value.username)
        super().__init__(*args,**kwargs)
    @property
    def user(self):
        if hasattr(self,'_game_user'):return self._game_user
        from dashboard.models import GameUser
        self._game_user=GameUser.objects.filter(pk=self.user_id).first();return self._game_user
    @property
    def cohort(self):return SimpleNamespace(pk=self.cohort_id,code=self.cohort_code,name=self.cohort_label)

class AccountBatch(ExternalIds,models.Model):
    request_id=models.UUIDField(primary_key=True)
    actor_id=models.UUIDField()
    actor_username=models.CharField(max_length=150)
    cohort_id=models.UUIDField()
    cohort_code=models.CharField(max_length=24)
    cohort_label=models.CharField(max_length=80)
    count=models.PositiveIntegerField()
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:db_table='ops_account_batch'

class EventRewardParticipant(ExternalIds,models.Model):
    participant_uuid=models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
    campaign_id=models.UUIDField()
    user_id=models.UUIDField()
    cohort_id=models.UUIDField()
    cohort_code=models.CharField(max_length=24)
    cohort_label=models.CharField(max_length=80)
    username=models.CharField(max_length=150)
    participant_name=models.CharField(max_length=80,blank=True)
    initial_nickname=models.CharField(max_length=20)
    required_nickname=models.CharField(max_length=20)
    batch_id=models.UUIDField(null=True)
    is_demo=models.BooleanField(default=False)
    enrolled_at=models.DateTimeField(auto_now_add=True)
    claimed_at=models.DateTimeField(null=True,blank=True)
    claimed_by_id=models.UUIDField(null=True,blank=True)
    claimed_by_username=models.CharField(max_length=150,blank=True)
    claimed_nickname=models.CharField(max_length=20,blank=True)
    revision=models.PositiveIntegerField(default=0)
    class Meta:
        db_table='ops_reward_participant'
        constraints=[models.UniqueConstraint(fields=['campaign_id','user_id'],name='ops_reward_once_per_user')]

class EventRewardAudit(ExternalIds,models.Model):
    audit_uuid=models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
    participant=models.ForeignKey(EventRewardParticipant,on_delete=models.PROTECT,related_name='reward_audits')
    actor_id=models.UUIDField()
    actor_username=models.CharField(max_length=150)
    action=models.CharField(max_length=16)
    created_at=models.DateTimeField(auto_now_add=True)
    note=models.CharField(max_length=200,blank=True)
    evidence=models.JSONField(default=dict)
    class Meta:db_table='ops_reward_audit';ordering=['-created_at','-audit_uuid']

class DistributionCredential(models.Model):
    participant=models.OneToOneField(EventRewardParticipant,primary_key=True,on_delete=models.PROTECT,related_name='distribution_credential')
    ciphertext=models.TextField()
    password_fingerprint=models.CharField(max_length=64)
    updated_at=models.DateTimeField(auto_now=True)
    class Meta:db_table='ops_distribution_credential'


class ApiProvisionRequest(models.Model):
    request_id=models.UUIDField(primary_key=True)
    actor_id=models.UUIDField()
    digest=models.CharField(max_length=64)
    ciphertext=models.TextField()
    completed=models.BooleanField(default=False)
    class Meta:db_table='ops_api_provision_request'
