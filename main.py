import os
from openai import OpenAI
from dotenv import load_dotenv 
from pydantic import BaseModel

from fastapi import FastAPI

load_dotenv()

app = FastAPI()

class Names(BaseModel):
    name: str


class Query(BaseModel):
    query: str

class Resp(BaseModel):
    resp: str

@app.get('/health')
async def health():
    return {'status': 'ok',
            'provider': 'openrouter',
            'model' : os.getenv('MODEL')}

client = OpenAI(
        base_url='http://127.0.0.1:9931',
        api_key='sk-or-salidfjew8fhasdfhesoijefaoie;ajioje;'
        )

@app.post('/chat')
def chat(q: Query) -> str:
    resp = client.chat.completions.create(
            model='blablabla',
            messages=[{
                'role': 'system',
                'content': f'You extract names, into this schema: {Names.model_json_schema()}',
                },
            {
                'role': 'user',
                'content': q.query,
                }
            ]
            ) 
    return resp.choices[0].message.content

#from rich import printload_dotenv()
#print(os.getenv("MODEL"))
#resp = client.chat.completions.create(
#        model=os.getenv('MODEL'),
#        messages=[
#            {
#                'role': 'system',
#                'content': f'You extract names, into this schema: {Names.model_json_schema()}',
#                },
#            {
#                'role': 'user',
#                'content': 'hi my name is ibrahim',
#                }
#            ],
#        response_format={"type": "json_object"}
#        )

#from rich import print
#print(resp)
#print(resp.choices[0].message.content)
