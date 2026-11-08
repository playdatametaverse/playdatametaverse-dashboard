import uuid
CAMPAIGN_ID=uuid.UUID('f50d87cd-4f59-5750-b06b-dfd532576846')
def uid(code):return uuid.uuid5(uuid.NAMESPACE_URL,'playdata/pepero-2026/v3/'+code)
STAGES=[('1','이상한 수량표 확인'),('3','ROOM 01 증거분석실'),('4','꾸왕이에게 돌아가기'),('5','ROOM 02 빼빼로 만들기'),('6','꾸왕이 최종 전달')]
EGG_IDS=[uuid.UUID(s) for s in ['7b8b6d9b-84c1-53e9-bb0f-32b1c767c610','4804de8c-261b-5eb8-b648-db7ab2b5279d','c7024a2d-9f1a-46c2-b7c5-99fe57afd106','c7024a2d-9f1a-46c2-b7c5-99fe57afd111','c7024a2d-9f1a-46c2-b7c5-99fe57afd108','c7024a2d-9f1a-46c2-b7c5-99fe57afd109','c7024a2d-9f1a-46c2-b7c5-99fe57afd105','c7024a2d-9f1a-46c2-b7c5-99fe57afd107','c7024a2d-9f1a-46c2-b7c5-99fe57afd103','c7024a2d-9f1a-46c2-b7c5-99fe57afd104','c7024a2d-9f1a-46c2-b7c5-99fe57afd110']]
