"""Existing game tables are unmanaged. Only ops_* tables belong to this app."""
import uuid
from django.conf import settings
from django.db import models
from django.contrib.auth.models import AbstractUser

class GameUser(AbstractUser):
    id=models.UUIDField(primary_key=True,default=uuid.uuid4)
    class Meta:
        managed=False
        db_table='auth_user'

class ClassGroup(models.Model):
    class_group_uuid=models.UUIDField(primary_key=True,default=uuid.uuid4)
    code=models.CharField(max_length=24,unique=True)
    name=models.CharField(max_length=80)
    status=models.CharField(max_length=16,default='ACTIVE')
    class Meta:managed=False;db_table='eventing_classgroup'

class GameProfile(models.Model):
    user=models.OneToOneField(GameUser,primary_key=True,on_delete=models.DO_NOTHING,related_name='campus_profile')
    nickname=models.CharField(max_length=20)
    avatar=models.CharField(max_length=8,default='male-1')
    cohort=models.ForeignKey(ClassGroup,on_delete=models.DO_NOTHING,db_column='cohort')
    setup_complete=models.BooleanField(default=True)
    guide_completed=models.BooleanField(default=False)
    class Meta:managed=False;db_table='accounts_profile'

class GameEvent(models.Model):
    event_uuid=models.UUIDField(primary_key=True)
    event_name=models.CharField(max_length=120)
    event_type=models.CharField(max_length=16)
    class Meta:managed=False;db_table='event_definition'

class GameProgress(models.Model):
    progress_uuid=models.UUIDField(primary_key=True,default=uuid.uuid4)
    user=models.ForeignKey(GameUser,on_delete=models.DO_NOTHING,related_name='game_progress')
    event=models.ForeignKey(GameEvent,on_delete=models.DO_NOTHING)
    status=models.CharField(max_length=16,default='IN_PROGRESS')
    started_at=models.DateTimeField(auto_now_add=True)
    completed_at=models.DateTimeField(null=True)
    completion_order=models.PositiveBigIntegerField(null=True)
    class Meta:managed=False;db_table='event_progress'

# Manager-only records are a different app routed to private SQLite.
from manager_store.models import EventRewardParticipant,EventRewardAudit,AccountBatch,DistributionCredential
