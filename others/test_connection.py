from engine.db import get_client

client = get_client()
result = client.table("inference_rules").select("*").execute()
print(result.data)