import os
import time
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

client = OpenAI(
    base_url="https://api.groq.com/openai/v1",
    api_key=os.getenv("GROQ_API_KEY"),
)

start = time.perf_counter()
antwort = client.chat.completions.create(
    model="openai/gpt-oss-120b",
    messages=[
        {"role": "user", "content": "Nenne in einem Satz einen Tipp, um CO2 im Alltag zu sparen."}
    ],
)
dauer = time.perf_counter() - start

print(antwort.choices[0].message.content)
print(f"Antwortzeit: {dauer:.2f} s")