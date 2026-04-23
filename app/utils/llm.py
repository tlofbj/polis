import os
from dotenv import load_dotenv
from groq import Groq

load_dotenv()


def ask(prompt: str, *, user: str | None = None, temperature: float = 0) -> str:
	api_key = os.getenv("GROQ_API_KEY")
	if not api_key:
		raise RuntimeError("Missing GROQ_API_KEY environment variable.")

	if user is None:
		messages = [{"role": "system", "content": prompt}]
	else:
		messages = [
			{"role": "system", "content": prompt},
			{"role": "user", "content": user},
		]

	client = Groq(api_key=api_key)
	response = client.chat.completions.create(
		model="llama-3.1-8b-instant",
		messages=messages,
		temperature=temperature,
	)

	return response.choices[0].message.content or ""
