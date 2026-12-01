import os
from openai import OpenAI
from dotenv import load_dotenv 
from pydantic import BaseModel

load_dotenv()


class Names(BaseModel):
    name: str

client = OpenAI(
        base_url=os.getenv('BASE_URL'),
        api_key=os.getenv('OPENROUTER_API_KEY'),
        )

#from rich import printload_dotenv()
#print(os.getenv("MODEL"))
resp = client.chat.completions.create(
        model=os.getenv('MODEL'),
        messages=[
            {
                'role': 'system',
                'content': f'You extract names, into this schema: {Names.model_json_schema()}',
                },
            {
                'role': 'user',
                'content': 'hi my name is ibrahim',
                }
            ],
        response_format={"type": "json_object"}
        )

from rich import print
print(resp)
print(resp.choices[0].message.content)
